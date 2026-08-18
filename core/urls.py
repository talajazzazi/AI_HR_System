"""
API routes for the core app.

Every resource/action route is wired with plain `path()` + `.as_view()` — no DRF
router is used, because routers are for ViewSets and this project is built
entirely on custom APIView classes.
"""
from django.urls import path

from core.views import (
    CandidateCreateAPIView,
    DepartmentCreateAPIView,
    GenerateInterviewQuestionsView,
    InterviewQuestionSetDetailAPIView,
    JobPositionCreateAPIView,
    ResumeUploadAPIView,
    RunResumeScreeningView,
    ScreeningResultDetailAPIView,
    # TwilioWhatsAppWebhookView,
)

urlpatterns = [
    # --- Resource endpoints (student task: HRMS-101..105) ---
    path("departments/", DepartmentCreateAPIView.as_view(), name="create-department"),
    path("job-positions/", JobPositionCreateAPIView.as_view(), name="create-job-position"),
    path("candidates/", CandidateCreateAPIView.as_view(), name="create-candidate"),
    path("resumes/", ResumeUploadAPIView.as_view(), name="upload-resume"),
    path(
        "screening-results/<int:pk>/",
        ScreeningResultDetailAPIView.as_view(),
        name="view-screening-result",
    ),
    path(
        "interview-question-sets/<int:pk>/",
        InterviewQuestionSetDetailAPIView.as_view(),
        name="view-interview-questions",
    ),

    # --- AI action endpoints (trigger the two agents) ---
    path("screening/run/", RunResumeScreeningView.as_view(), name="run-screening"),
    path(
        "interview-questions/generate/",
        GenerateInterviewQuestionsView.as_view(),
        name="generate-interview-questions",
    ),

    # --- WhatsApp (Twilio) webhook ---
    # path(
    #     "whatsapp/webhook/",
    #     TwilioWhatsAppWebhookView.as_view(),
    #     name="whatsapp-webhook",
    # ),
]