from .crud_views import (DepartmentCreateAPIView, JobPositionCreateAPIView,
                         CandidateCreateAPIView, ScreeningResultDetailAPIView, ResumeUploadAPIView,
                         InterviewQuestionSetDetailAPIView)

from .action_views import (
    GenerateInterviewQuestionsView,
    RunResumeScreeningView,
)

# from .whatsapp_views import TwilioWhatsAppWebhookView

__all__ = [
    "DepartmentCreateAPIView",
    "JobPositionCreateAPIView",
    "CandidateCreateAPIView",
    "ScreeningResultDetailAPIView",
    "ResumeUploadAPIView",
    "InterviewQuestionSetDetailAPIView",
    "GenerateInterviewQuestionsView",
    "RunResumeScreeningView",
    # "TwilioWhatsAppWebhookView",
]