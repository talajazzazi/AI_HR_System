"""
Standalone demo of the HR pipeline flow.

Runs both AI agents end-to-end on a sample resume WITHOUT touching the
database, so you can try the agents before wiring up PostgreSQL.

Usage:
    python run_pipeline.py
"""
import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from core.flows.hr_pipeline.flow import HRPipelineFlow  # noqa: E402

SAMPLE_RESUME = """
Jane Doe
Backend Engineer

Experience:
- 4 years building REST APIs with Python and Django.
- Designed PostgreSQL schemas and optimised queries.
- Worked with Docker and CI/CD pipelines.

Skills: Python, Django, PostgreSQL, Docker, Git, REST APIs.
Soft skills: clear communicator, mentors junior developers.
"""

#
# def main():
#     flow = HRPipelineFlow()
#     result = flow.kickoff(
#         candidate_resume=SAMPLE_RESUME,
#         job_title="Senior Backend Engineer",
#         job_description=(
#             "We need a backend engineer to build and scale Django REST APIs "
#             "backed by PostgreSQL, with strong testing and cloud deployment skills."
#         ),
#         required_skills="Python, Django, PostgreSQL, AWS, Testing",
#     )
#
#     print("\n" + "=" * 60)
#     print("SCREENING REPORT")
#     print("=" * 60)
#     print(result.get("screening_report"))
#
#     print("\n" + "=" * 60)
#     print("INTERVIEW QUESTIONS")
#     print("=" * 60)
#     print(result.get("interview_questions"))
#     print("=" * 60)


def main():
    flow = HRPipelineFlow()
    result = flow.kickoff(
        candidate_id=1,
        job_position_id=1
    )

    print("\n" + "=" * 60)
    print("SCREENING REPORT")
    print("=" * 60)
    print(result.get("screening_report"))

    print("\n" + "=" * 60)
    print("INTERVIEW QUESTIONS")
    print("=" * 60)
    print(result.get("interview_questions"))
    print("=" * 60)


if __name__ == "__main__":
    main()
