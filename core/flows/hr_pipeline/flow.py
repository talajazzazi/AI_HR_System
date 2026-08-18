"""
HR pipeline flow.

Orchestrates the two AI agents in sequence:

    1. Resume Screening Agent   -> produces a screening report.
    2. Interview Question Agent  -> uses that report to generate questions.

The flow runs in one of two modes:

* **Database mode** (used by the API and the WhatsApp bot): the caller passes
  only ``candidate_id`` and ``job_position_id``. The flow loads everything it
  needs from the database — the candidate's latest resume (text is extracted
  from the stored file) and the job's title / description / required skills.
  When ``persist`` is true it also writes a ``ScreeningResult`` and an
  ``InterviewQuestionSet`` back to the database.

* **Raw mode** (used by ``run_pipeline.py`` for a quick no-database demo): the
  caller passes the resume text and job fields directly.

All database access happens in the synchronous ``kickoff`` wrapper — before and
after the async crew steps run — so Django's ORM is never touched from inside
the flow's async event loop.
"""
import json
import logging

from crewai.flow import Flow, listen, start

from core.crews import InterviewQuestionCrew, ResumeScreeningCrew
from core.models import (
    Candidate,
    InterviewQuestionSet,
    JobPosition,
    Resume,
    ScreeningResult,
)
from core.utils import parse_json_output

from .schema import HRPipelineState

logger = logging.getLogger(__name__)

VALID_RECOMMENDATIONS = {"proceed", "hold", "reject"}


class HRPipelineFlow(Flow[HRPipelineState]):

    # ------------------------------------------------------------------
    # Async crew steps — these only touch the state, never the database.
    # ------------------------------------------------------------------
    @start()
    async def screen_resume(self):
        """Step 1: run the Resume Screening Agent."""
        result = await (
            ResumeScreeningCrew()
            .crew()
            .kickoff_async(
                inputs={
                    "candidate_resume": self.state.candidate_resume,
                    "job_title": self.state.job_title,
                    "job_description": self.state.job_description,
                    "required_skills": self.state.required_skills,
                }
            )
        )
        try:
            self.state.screening_output = parse_json_output(result.raw)
        except json.JSONDecodeError as exc:
            logger.error("Screening JSON decode error: %s", exc)
            self.state.screening_output = {"error": "Invalid JSON returned by screening agent"}
        return self.state.screening_output

    @listen(screen_resume)
    async def generate_questions(self):
        """Step 2: run the Interview Question Agent using the screening report."""
        result = await (
            InterviewQuestionCrew()
            .crew()
            .kickoff_async(
                inputs={
                    "candidate_resume": self.state.candidate_resume,
                    "job_title": self.state.job_title,
                    "job_description": self.state.job_description,
                    "screening_report": json.dumps(self.state.screening_output),
                }
            )
        )
        try:
            self.state.interview_output = parse_json_output(result.raw)
        except json.JSONDecodeError as exc:
            logger.error("Interview JSON decode error: %s", exc)
            self.state.interview_output = {"error": "Invalid JSON returned by interview agent"}
        return self.state.interview_output

    @listen(generate_questions)
    def combine_results(self):
        """Step 3: assemble the final combined result."""
        self.state.final_output = {
            "screening_report": self.state.screening_output,
            "interview_questions": self.state.interview_output,
        }
        return self.state.final_output

    # ------------------------------------------------------------------
    # Database helpers — called only from the synchronous kickoff wrapper.
    # ------------------------------------------------------------------
    @staticmethod
    def _load_inputs_from_db(candidate_id, job_position_id):
        """Load the resume text and job fields for the given ids."""
        # Imported lazily to keep this module import-cycle free.
        from core.services.resume_parser import ResumeParser

        candidate = Candidate.objects.get(pk=candidate_id)
        job_position = JobPosition.objects.get(pk=job_position_id)

        resume = (
            Resume.objects.filter(candidate=candidate)
            .order_by("-uploaded_at")
            .first()
        )
        if resume is None:
            raise ValueError(
                f"Candidate '{candidate.full_name}' has no uploaded resume to screen."
            )

        resume_text = ResumeParser.extract_text(resume.file)
        if not resume_text:
            raise ValueError("The uploaded resume appears to be empty or unreadable.")

        return candidate, job_position, resume_text

    def _persist_results(self, candidate, job_position):
        """Write the screening report and interview questions to the database."""
        report = self.state.screening_output or {}

        recommendation = str(report.get("recommendation", "hold")).lower().strip()
        if recommendation not in VALID_RECOMMENDATIONS:
            recommendation = "hold"

        screening = ScreeningResult.objects.create(
            candidate=candidate,
            job_position=job_position,
            score=float(report.get("score", 0) or 0),
            strengths=report.get("strengths", []) or [],
            missing_skills=report.get("missing_skills", []) or [],
            recommendation=recommendation,
            summary=report.get("summary", "") or "",
            raw_report=report,
        )

        questions = self.state.interview_output or {}
        question_set = InterviewQuestionSet.objects.create(
            candidate=candidate,
            job_position=job_position,
            screening_result=screening,
            technical_questions=questions.get("technical_questions", []) or [],
            behavioral_questions=questions.get("behavioral_questions", []) or [],
            follow_up_questions=questions.get("follow_up_questions", []) or [],
        )
        return screening, question_set

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    def kickoff(
        self,
        candidate_id=None,
        job_position_id=None,
        *,
        candidate_resume="",
        job_title="",
        job_description="",
        required_skills="",
        persist=None,
    ):
        """
        Run the pipeline.

        Database mode (values are read from the DB — the user only supplies ids):
            flow.kickoff(candidate_id=1, job_position_id=2)

        Raw mode (no database — used by the demo script):
            flow.kickoff(
                candidate_resume="...",
                job_title="...",
                job_description="...",
                required_skills="...",
            )

        Returns the combined ``final_output`` dict. When ``persist`` is true
        (the default in database mode) a ``ScreeningResult`` and an
        ``InterviewQuestionSet`` row are also created.
        """
        candidate = job_position = None

        if candidate_id is not None and job_position_id is not None:
            # ---- Database mode: pull everything from the DB ----
            candidate, job_position, resume_text = self._load_inputs_from_db(
                candidate_id, job_position_id
            )
            self.state.candidate_id = candidate.id
            self.state.job_position_id = job_position.id
            self.state.candidate_resume = resume_text
            self.state.job_title = job_position.title
            self.state.job_description = job_position.description
            self.state.required_skills = ", ".join(job_position.required_skills or [])
            if persist is None:
                persist = True
        else:
            # ---- Raw mode: use whatever the caller passed in ----
            self.state.candidate_resume = candidate_resume
            self.state.job_title = job_title
            self.state.job_description = job_description
            self.state.required_skills = required_skills
            persist = False

        # Run the async crew steps (no DB access happens inside these).
        super().kickoff()

        if persist and candidate is not None and job_position is not None:
            self._persist_results(candidate, job_position)

        return self.state.final_output