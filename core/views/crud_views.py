"""
Reference solution for the AI-HRMS student task (epic HRMS-100).

Every endpoint here is a **custom APIView** with hand-written get/post methods —
no ViewSets, no generic views, no router. This is intentional: it shows exactly
what DRF's shortcuts do for you under the hood.

Ticket map:
    HRMS-101  ->  JobPositionCreateAPIView
    HRMS-102  ->  CandidateCreateAPIView
    HRMS-103  ->  ResumeUploadAPIView
    HRMS-104  ->  ScreeningResultDetailAPIView
    HRMS-105  ->  InterviewQuestionSetDetailAPIView

DepartmentCreateAPIView is a small supporting endpoint (a job position needs a
department), implemented in the same APIView style for consistency.
"""
from django.db import IntegrityError
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import (
    InterviewQuestionSet,
    ScreeningResult, department,
)
from core.serializers import (
    CandidateSerializer,
    DepartmentSerializer,
    InterviewQuestionSetSerializer,
    JobPositionSerializer,
    ResumeSerializer,
    ScreeningResultSerializer,
)


# ---------------------------------------------------------------------------
# Supporting endpoint: Create Department
# (Not a graded ticket, but a job position requires a department to exist.)
# ---------------------------------------------------------------------------
class DepartmentCreateAPIView(APIView):
    """POST /api/departments/ — create a department."""

    def post(self, request):
        serializer = DepartmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# HRMS-101 — Create Job Position
# ---------------------------------------------------------------------------
class JobPositionCreateAPIView(APIView):
    """
    POST /api/job-positions/

    Validates the payload with JobPositionSerializer (which also checks that
    `required_skills` is a list), saves the job position, and returns it.
    """

    def post(self, request):
        # 1. Validate the incoming data. A bad `required_skills` (non-list) or a
        #    missing/unknown `department` raises a 400 automatically here.
        serializer = JobPositionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # 2. Persist the new job position.
        serializer.save()

        # 3. Return the created record with 201.
        return Response(serializer.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# HRMS-102 — Create Candidate
# ---------------------------------------------------------------------------
class CandidateCreateAPIView(APIView):
    """
    POST /api/candidates/

    The `email` field is unique. A duplicate email is rejected with a clean
    400 response instead of bubbling up as a 500 error.
    """

    def post(self, request):
        # 1. Validate the payload. Because `email` is unique on the model, the
        #    serializer's unique validator catches duplicates here and returns 400.
        serializer = CandidateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # 2. Save — the try/except is a safety net for any race that slips past
        #    validation (e.g. two identical requests arriving at once).
        try:
            serializer.save()
        except IntegrityError:
            return Response(
                {"detail": "A candidate with this email already exists."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(serializer.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# HRMS-103 — Upload Resume
# ---------------------------------------------------------------------------
class ResumeUploadAPIView(APIView):
    """
    POST /api/resumes/  (multipart/form-data)

    Form fields:
        candidate : id of an existing candidate
        file      : .pdf, .docx or .txt file

    `parser_classes` is required so DRF can read the uploaded file from a
    multipart request.
    """

    # Tell DRF how to parse file uploads. Without this, request.FILES is empty.
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        # 1. Validate the candidate reference and the file type. The serializer
        #    rejects unsupported extensions and unknown candidate ids with 400.
        serializer = ResumeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # 2. Save the file under MEDIA_ROOT/resumes/.
        serializer.save()

        # 3. Return the stored resume record.
        return Response(serializer.data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# HRMS-104 — View Screening Result
# ---------------------------------------------------------------------------
class ScreeningResultDetailAPIView(APIView):
    """
    GET /api/screening-results/<int:pk>/

    Returns a single screening result, or 404 if it does not exist.
    """

    def get(self, request, pk):
        # 1. Fetch the object, translating a missing row into a 404.
        try:
            screening = ScreeningResult.objects.get(pk=pk)
        except ScreeningResult.DoesNotExist:
            return Response(
                {"detail": "Screening result not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # 2. Serialize and return with 200.
        serializer = ScreeningResultSerializer(screening)
        return Response(serializer.data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# HRMS-105 — View Interview Questions
# ---------------------------------------------------------------------------
class InterviewQuestionSetDetailAPIView(APIView):
    """
    GET /api/interview-question-sets/<int:pk>/

    Returns a single interview question set, or 404 if it does not exist.
    """

    def get(self, request, pk):
        # 1. Fetch the object or return 404.
        try:
            question_set = InterviewQuestionSet.objects.get(pk=pk)
        except InterviewQuestionSet.DoesNotExist:
            return Response(
                {"detail": "Interview question set not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        # 2. Serialize and return with 200.
        serializer = InterviewQuestionSetSerializer(question_set)
        return Response(serializer.data, status=status.HTTP_200_OK)