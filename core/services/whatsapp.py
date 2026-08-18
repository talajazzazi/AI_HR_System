"""
WhatsApp integration logic (transport-agnostic).

Parses an incoming WhatsApp message, runs or retrieves the HR pipeline, and
formats the reply. The Twilio-specific plumbing (the webhook + REST send) lives
in ``core/views/whatsapp_views.py``; the business logic lives here so it stays
testable on its own.

Message format
--------------
    <command> <candidate> ; <job>

* ``<command>`` is optional: run | screen | get | report | help
* ``<candidate>`` and ``<job>`` are separated by ``;`` (or ``|`` or a newline)
  and may each be a numeric **id** or a **name**.

If no command is given the action is inferred:
* two ids            -> retrieve the stored results  ("get")
* anything with a name -> run the pipeline           ("run")

Examples
--------
    run Jane Doe ; Backend Engineer
    screen 1 ; 2
    get 1 ; 2
    3 ; 5
"""
import logging
import re
from dataclasses import dataclass
from typing import List, Optional

from django.conf import settings

from core.services.pipeline_service import PipelineService, ResolutionError

logger = logging.getLogger(__name__)

MAX_WHATSAPP_CHARS = 1500
COMMANDS = {"run", "screen", "get", "report", "help"}
SEPARATORS = re.compile(r"[;|\n]")

HELP_TEXT = (
    "AI-HRMS bot\n\n"
    "Send:\n"
    "- run <candidate> ; <job>  -> screen + generate interview questions\n"
    "- get <candidate> ; <job>  -> fetch the latest stored results\n\n"
    "Candidate and job can be an id or a name.\n"
    "Examples:\n"
    "  run Jane Doe ; Backend Engineer\n"
    "  get 1 ; 2"
)


@dataclass
class ParsedCommand:
    action: Optional[str]        # "run" | "get" | "help" | None (invalid)
    candidate_ref: str = ""
    job_ref: str = ""
    error: str = ""


class WhatsAppService:
    # ---------------- parsing ----------------
    @staticmethod
    def parse(body: str) -> ParsedCommand:
        text = (body or "").strip()
        if not text:
            return ParsedCommand(action="help")

        # Pull an optional leading command word.
        command = None
        first, _, rest = text.partition(" ")
        if first.lower() in COMMANDS:
            command = first.lower()
            text = rest.strip()

        if command == "help":
            return ParsedCommand(action="help")

        if not text:
            return ParsedCommand(
                action=None,
                error="Please provide a candidate and a job, e.g. `run 1 ; 2`.",
            )

        # Split candidate / job.
        parts = [p.strip() for p in SEPARATORS.split(text) if p.strip()]
        if len(parts) < 2:
            # No explicit separator: fall back to two whitespace tokens
            # (this really only works cleanly for ids, e.g. "1 2").
            tokens = text.split()
            if len(tokens) == 2:
                parts = tokens
            else:
                return ParsedCommand(
                    action=None,
                    error=(
                        "Couldn't tell the candidate and job apart. Separate them "
                        "with ';', e.g. `run Jane Doe ; Backend Engineer`."
                    ),
                )

        candidate_ref, job_ref = parts[0], parts[1]

        # Resolve the action.
        action = command
        if action == "screen":
            action = "run"
        elif action == "report":
            action = "get"
        elif action is None:
            both_ids = candidate_ref.isdigit() and job_ref.isdigit()
            action = "get" if both_ids else "run"

        return ParsedCommand(action=action, candidate_ref=candidate_ref, job_ref=job_ref)

    # ---------------- dispatch ----------------
    @staticmethod
    def is_slow(parsed: ParsedCommand) -> bool:
        """A 'run' triggers the LLMs and can exceed Twilio's webhook timeout."""
        return parsed.action == "run"

    @staticmethod
    def handle(parsed: ParsedCommand) -> List[str]:
        """Execute the command and return a list of message chunks to send."""
        if parsed.action == "help":
            return _chunk(HELP_TEXT)
        if parsed.error:
            return _chunk("⚠️ " + parsed.error + "\n\nSend 'help' for usage.")

        try:
            candidate = PipelineService.resolve_candidate(parsed.candidate_ref)
            job = PipelineService.resolve_job(parsed.job_ref)
        except ResolutionError as exc:
            return _chunk("⚠️ " + str(exc))

        try:
            if parsed.action == "get":
                screening, questions = PipelineService.latest(candidate, job)
                if screening is None:
                    return _chunk(
                        f"No stored screening for {candidate.full_name} / {job.title} yet.\n"
                        f"Send `run {candidate.id} ; {job.id}` to generate one."
                    )
            else:  # run
                screening, questions = PipelineService.run(candidate, job)
        except Exception as exc:  # noqa: BLE001
            logger.exception("WhatsApp pipeline failed")
            return _chunk(f"⚠️ Something went wrong: {exc}")

        return WhatsAppService.format_results(candidate, job, screening, questions)

    # ---------------- formatting ----------------
    @staticmethod
    def format_results(candidate, job, screening, questions) -> List[str]:
        messages = [_format_screening(candidate, job, screening)]
        if questions is not None:
            messages.append(_format_questions(candidate, job, questions))

        chunks: List[str] = []
        for msg in messages:
            chunks.extend(_chunk(msg))
        return chunks

    # ---------------- sending (Twilio REST) ----------------
    @staticmethod
    def can_send() -> bool:
        return bool(
            settings.TWILIO_ACCOUNT_SID
            and settings.TWILIO_AUTH_TOKEN
            and settings.TWILIO_WHATSAPP_FROM
        )

    @staticmethod
    def send(to: str, messages: List[str]) -> None:
        """Send one or more messages back to the user via the Twilio REST API."""
        from twilio.rest import Client

        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        for body in messages:
            client.messages.create(
                from_=settings.TWILIO_WHATSAPP_FROM,
                to=to,
                body=body,
            )


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def _format_screening(candidate, job, screening) -> str:
    strengths = ", ".join(screening.strengths) if screening.strengths else "—"
    missing = ", ".join(screening.missing_skills) if screening.missing_skills else "—"
    score = screening.score
    if float(score).is_integer():
        score = int(score)
    return (
        f"*Screening* — {candidate.full_name} / {job.title}\n"
        f"Score: {score}/100\n"
        f"Recommendation: {screening.get_recommendation_display()}\n"
        f"Strengths: {strengths}\n"
        f"Missing skills: {missing}\n"
        f"Summary: {screening.summary or '—'}"
    )


def _format_questions(candidate, job, questions) -> str:
    def block(title, items):
        if not items:
            return f"{title}:\n  —"
        lines = "\n".join(f"  {i}. {q}" for i, q in enumerate(items, 1))
        return f"{title}:\n{lines}"

    return (
        f"*Interview questions* — {candidate.full_name} / {job.title}\n"
        + block("Technical", questions.technical_questions) + "\n"
        + block("Behavioral", questions.behavioral_questions) + "\n"
        + block("Follow-up", questions.follow_up_questions)
    )


def _chunk(text: str, limit: int = MAX_WHATSAPP_CHARS) -> List[str]:
    """Split text into WhatsApp-sized chunks, breaking on line boundaries."""
    if len(text) <= limit:
        return [text]

    chunks: List[str] = []
    current = ""
    for line in text.split("\n"):
        # Hard-split any single line that is longer than the limit.
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if current and len(current) + len(line) + 1 > limit:
            chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return chunks