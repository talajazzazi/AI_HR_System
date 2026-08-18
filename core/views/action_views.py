"""
AI action endpoints.

These trigger the two agents via the service layer and return the freshly
created result. Business logic lives in `core/services/`, keeping the views
thin and focused on request/response handling and error mapping.
"""
import logging

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import Candidate, JobPosition
from core.serializers import (
    InterviewQuestionSetSerializer,
    RunActionSerializer,
    ScreeningResultSerializer,
)
from core.services import InterviewService, ScreeningService

logger = logging.getLogger(__name__)


class RunResumeScreeningView(APIView):
    """
    POST /api/screening/run/

    Body: {"candidate_id": <int>, "job_position_id": <int>}
    Runs Agent 1 and returns the created ScreeningResult.
    """

    def post(self, request, *args, **kwargs):
        serializer = RunActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        candidate = get_object_or_404(Candidate, pk=serializer.validated_data["candidate_id"])
        job_position = get_object_or_404(
            JobPosition, pk=serializer.validated_data["job_position_id"]
        )

        try:
            result = ScreeningService.run(candidate, job_position)
        except ValueError as exc:
            # Expected, user-facing errors (missing resume, bad AI output, etc.)
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001 - unexpected server error
            logger.exception("Unexpected error during screening")
            return Response(
                {"detail": "An unexpected error occurred while screening the resume."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            ScreeningResultSerializer(result).data, status=status.HTTP_201_CREATED
        )


class GenerateInterviewQuestionsView(APIView):
    """
    POST /api/interview-questions/generate/

    Body: {"candidate_id": <int>, "job_position_id": <int>}
    Runs Agent 2 and returns the created InterviewQuestionSet.
    """

    def post(self, request, *args, **kwargs):
        serializer = RunActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        candidate = get_object_or_404(Candidate, pk=serializer.validated_data["candidate_id"])
        job_position = get_object_or_404(
            JobPosition, pk=serializer.validated_data["job_position_id"]
        )

        try:
            result = InterviewService.run(candidate, job_position)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected error during interview question generation")
            return Response(
                {"detail": "An unexpected error occurred while generating questions."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            InterviewQuestionSetSerializer(result).data, status=status.HTTP_201_CREATED
        )
