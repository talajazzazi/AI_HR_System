# Import all models here so Django's app registry can discover them
# even though they live in separate files inside this package.
from .department import Department
from .job_position import JobPosition
from .candidate import Candidate
from .resume import Resume
from .screening_result import ScreeningResult
from .interview_question_set import InterviewQuestionSet

__all__ = [
    "Department",
    "JobPosition",
    "Candidate",
    "Resume",
    "ScreeningResult",
    "InterviewQuestionSet",
]
