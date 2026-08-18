"""
Interview service — business logic for Agent 2 (Interview Question Generator).

Responsibilities:
    * Load the candidate's resume text and their latest screening result.
    * Run the Interview Question Crew, feeding it the screening report.
    * Persist the generated questions as an InterviewQuestionSet row.
"""
import json
import logging

from core.crews import InterviewQuestionCrew
from core.models import InterviewQuestionSet, Resume, ScreeningResult
from core.utils import parse_json_output

from .resume_parser import ResumeParser

logger = logging.getLogger(__name__)


class InterviewService:
    """Generates interview questions for a screened candidate."""

    @staticmethod
    def run(candidate, job_position) -> InterviewQuestionSet:
        # 1. Get the latest resume and screening result.
        resume = (
            Resume.objects.filter(candidate=candidate).order_by("-uploaded_at").first()
        )
        if resume is None:
            raise ValueError("Candidate has no uploaded resume.")

        screening = (
            ScreeningResult.objects.filter(candidate=candidate, job_position=job_position)
            .order_by("-generated_at")
            .first()
        )
        if screening is None:
            raise ValueError(
                "No screening result found. Run resume screening before generating questions."
            )

        resume_text = ResumeParser.extract_text(resume.file)

        # 2. Run the AI interview-question agent with the screening report.
        crew_result = (
            InterviewQuestionCrew()
            .crew()
            .kickoff(
                inputs={
                    "candidate_resume": resume_text,
                    "job_title": job_position.title,
                    "job_description": job_position.description,
                    "screening_report": json.dumps(screening.raw_report or {}),
                }
            )
        )

        # 3. Parse the agent output.
        try:
            questions = parse_json_output(crew_result.raw)
        except json.JSONDecodeError as exc:
            logger.error("Interview agent returned invalid JSON: %s", exc)
            raise ValueError("The interview agent returned an invalid response.") from exc

        # 4. Persist the generated question set.
        question_set = InterviewQuestionSet.objects.create(
            candidate=candidate,
            job_position=job_position,
            screening_result=screening,
            technical_questions=questions.get("technical_questions", []) or [],
            behavioral_questions=questions.get("behavioral_questions", []) or [],
            follow_up_questions=questions.get("follow_up_questions", []) or [],
        )
        return question_set
