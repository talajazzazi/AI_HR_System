"""
High-level pipeline service.

Ties the database to the AI pipeline. Given a candidate and a job position it
can either run the full pipeline (screening + interview questions) or fetch the
most recent results already stored in the database.

It also resolves a candidate / job position from either a numeric **id** or a
**name**, which is what the WhatsApp integration needs.
"""
import logging

from core.models import (
    Candidate,
    InterviewQuestionSet,
    JobPosition,
    ScreeningResult,
)

logger = logging.getLogger(__name__)


class ResolutionError(ValueError):
    """Raised when a candidate or job position cannot be resolved."""


class PipelineService:
    # ---------------------------------------------------------------
    # Resolution (accepts a numeric id or a name)
    # ---------------------------------------------------------------
    @staticmethod
    def resolve_candidate(reference) -> Candidate:
        ref = str(reference).strip()
        if not ref:
            raise ResolutionError("No candidate was provided.")

        if ref.isdigit():
            try:
                return Candidate.objects.get(pk=int(ref))
            except Candidate.DoesNotExist:
                raise ResolutionError(f"No candidate found with id {ref}.")

        matches = list(Candidate.objects.filter(full_name__iexact=ref))
        if not matches:
            matches = list(Candidate.objects.filter(full_name__icontains=ref))
        if not matches:
            raise ResolutionError(f"No candidate found matching '{ref}'.")
        if len(matches) > 1:
            names = ", ".join(f"{c.full_name} (id {c.id})" for c in matches[:5])
            raise ResolutionError(
                f"Multiple candidates match '{ref}': {names}. "
                "Please send the candidate id instead."
            )
        return matches[0]

    @staticmethod
    def resolve_job(reference) -> JobPosition:
        ref = str(reference).strip()
        if not ref:
            raise ResolutionError("No job position was provided.")

        if ref.isdigit():
            try:
                return JobPosition.objects.get(pk=int(ref))
            except JobPosition.DoesNotExist:
                raise ResolutionError(f"No job position found with id {ref}.")

        matches = list(JobPosition.objects.filter(title__iexact=ref))
        if not matches:
            matches = list(JobPosition.objects.filter(title__icontains=ref))
        if not matches:
            raise ResolutionError(f"No job position found matching '{ref}'.")
        if len(matches) > 1:
            titles = ", ".join(f"{j.title} (id {j.id})" for j in matches[:5])
            raise ResolutionError(
                f"Multiple job positions match '{ref}': {titles}. "
                "Please send the job id instead."
            )
        return matches[0]

    # ---------------------------------------------------------------
    # Run / fetch
    # ---------------------------------------------------------------
    @staticmethod
    def run(candidate: Candidate, job_position: JobPosition):
        """
        Run the full DB-backed pipeline and return the persisted
        ``(ScreeningResult, InterviewQuestionSet)``.

        The flow loads the candidate's resume + the job fields from the DB,
        runs both agents, and writes the two result rows.
        """
        # Imported lazily so crewai isn't imported at Django startup.
        from core.flows.hr_pipeline.flow import HRPipelineFlow

        HRPipelineFlow().kickoff(
            candidate_id=candidate.id,
            job_position_id=job_position.id,
            persist=True,
        )
        return PipelineService.latest(candidate, job_position)

    @staticmethod
    def latest(candidate: Candidate, job_position: JobPosition):
        """Return the most recent ``(ScreeningResult, InterviewQuestionSet)`` or ``(None, None)``."""
        screening = (
            ScreeningResult.objects.filter(candidate=candidate, job_position=job_position)
            .order_by("-generated_at")
            .first()
        )
        questions = (
            InterviewQuestionSet.objects.filter(
                candidate=candidate, job_position=job_position
            )
            .order_by("-generated_at")
            .first()
        )
        return screening, questions