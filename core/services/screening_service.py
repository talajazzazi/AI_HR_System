"""
Screening service — business logic for Agent 1 (Resume Screening).

Responsibilities:
    * Load the candidate's latest resume and extract its text.
    * Run the Resume Screening Crew.
    * Normalise the agent output and persist it as a ScreeningResult row.
"""
import json
import logging

from core.crews import ResumeScreeningCrew
from core.models import Resume, ScreeningResult
from core.utils import parse_json_output

from .resume_parser import ResumeParser

logger = logging.getLogger(__name__)

VALID_RECOMMENDATIONS = {"proceed", "hold", "reject"}


class ScreeningService:
    """Coordinates resume screening for a candidate against a job position."""

    @staticmethod
    def run(candidate, job_position) -> ScreeningResult:
        # 1. Get the most recent resume for the candidate.
        resume = (
            Resume.objects.filter(candidate=candidate).order_by("-uploaded_at").first()
        )
        if resume is None:
            raise ValueError("Candidate has no uploaded resume to screen.")

        # 2. Extract plain text from the resume file.
        resume_text = ResumeParser.extract_text(resume.file)
        if not resume_text:
            raise ValueError("The uploaded resume appears to be empty or unreadable.")

        # 3. Run the AI screening agent.
        crew_result = (
            ResumeScreeningCrew()
            .crew()
            .kickoff(
                inputs={
                    "candidate_resume": resume_text,
                    "job_title": job_position.title,
                    "job_description": job_position.description,
                    "required_skills": ", ".join(job_position.required_skills or []),
                }
            )
        )

        # 4. Parse and validate the agent's JSON output.
        try:
            report = parse_json_output(crew_result.raw)
        except json.JSONDecodeError as exc:
            logger.error("Screening agent returned invalid JSON: %s", exc)
            raise ValueError("The screening agent returned an invalid response.") from exc

        recommendation = str(report.get("recommendation", "hold")).lower().strip()
        if recommendation not in VALID_RECOMMENDATIONS:
            recommendation = "hold"

        # 5. Persist the structured result.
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
        return screening
