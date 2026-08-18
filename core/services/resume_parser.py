"""
Resume text extraction.

Supports PDF, DOCX and plain-text resumes. The extracted plain text is what we
feed to the AI screening agent.
"""
import logging

logger = logging.getLogger(__name__)


class ResumeParser:
    """Extract plain text from an uploaded resume file."""

    @staticmethod
    def extract_text(file_field) -> str:
        """
        Return the plain-text content of a Django FileField/uploaded file.

        `file_field` is expected to be a Django `FieldFile` (e.g. resume.file).
        """
        name = (getattr(file_field, "name", "") or "").lower()

        try:
            if name.endswith(".pdf"):
                return ResumeParser._extract_pdf(file_field)
            if name.endswith(".docx"):
                return ResumeParser._extract_docx(file_field)
            # Fallback: treat as UTF-8 text.
            file_field.open("rb")
            data = file_field.read()
            file_field.close()
            return data.decode("utf-8", errors="ignore")
        except Exception as exc:  # noqa: BLE001 - surface a readable message
            logger.error("Failed to parse resume '%s': %s", name, exc)
            raise ValueError(f"Could not read resume file: {exc}") from exc

    @staticmethod
    def _extract_pdf(file_field) -> str:
        import pdfplumber

        text_parts = []
        file_field.open("rb")
        with pdfplumber.open(file_field) as pdf:
            for page in pdf.pages:
                text_parts.append(page.extract_text() or "")
        file_field.close()
        return "\n".join(text_parts).strip()

    @staticmethod
    def _extract_docx(file_field) -> str:
        import docx  # python-docx

        file_field.open("rb")
        document = docx.Document(file_field)
        file_field.close()
        return "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
