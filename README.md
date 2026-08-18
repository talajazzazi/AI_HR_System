# AI HR Management System (AI-HRMS)

An educational Django + Django REST Framework project that lets recruiters
manage job positions and candidates, and screens candidates using **two AI
agents** built with CrewAI (backed by OpenAI):

- **Agent 1 — Resume Screening Agent:** reads a resume, compares it to a job
  description, extracts skills, produces a structured screening report with a
  match score and a proceed / hold / reject recommendation.
- **Agent 2 — Interview Question Generator:** uses the resume, the job
  description and Agent 1's screening report to generate technical, behavioral
  and follow-up interview questions.

> **Design note.** The reference course project orchestrates AI agents with
> **CrewAI** (crews + flows) using **OpenAI** as the underlying LLM. This
> project keeps that exact structure and simply renames/rewrites everything for
> the HR domain, so `OpenAI Agents` here means *CrewAI agents powered by OpenAI*.

## Architecture

```
ai_hrms/
├── manage.py
├── run_pipeline.py            # Demo: run both agents end-to-end (no DB needed)
├── requirements.txt
├── example.env
├── config/                    # Django project (settings, urls, wsgi, asgi)
└── core/                      # Main app
    ├── models/                # One file per model (clean architecture)
    ├── serializers/           # DRF serializers
    ├── views/                 # Class-based views (CRUD + AI actions)
    ├── services/              # Business logic (screening, interview, parsing)
    ├── crews/                 # The two AI agents (CrewAI)
    │   ├── resume_screening_crew/       (Agent 1)
    │   └── interview_question_crew/      (Agent 2)
    ├── flows/hr_pipeline/     # CrewAI Flow chaining Agent 1 -> Agent 2
    ├── tools/                 # Shared LLM instance
    ├── prompts/               # Prompt templates
    └── urls.py
```

Business logic lives in **service classes**, so views stay thin and the agents
can be reused by both the API and the demo flow.

## Setup

1. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate        # Windows: venv\Scripts\activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   ```bash
   cp example.env .env
   # then edit .env with your database + OpenAI credentials
   ```

4. **Create the PostgreSQL database** (matching `DATABASE_NAME` in `.env`)
   ```bash
   createdb ai_hrms
   ```

5. **Run migrations and create an admin user**
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   python manage.py createsuperuser
   ```

6. **Run the server**
   ```bash
   python manage.py runserver
   ```
   Admin: http://127.0.0.1:8000/admin/ · API root: http://127.0.0.1:8000/api/

## API Endpoints

| Action | Method | URL |
| --- | --- | --- |
| Create Job Position | POST | `/api/job-positions/` |
| Create Candidate | POST | `/api/candidates/` |
| Upload Resume | POST | `/api/resumes/` (multipart) |
| Run Resume Screening (Agent 1) | POST | `/api/screening/run/` |
| Generate Interview Questions (Agent 2) | POST | `/api/interview-questions/generate/` |
| View Screening Result | GET | `/api/screening-results/{id}/` |
| View Interview Questions | GET | `/api/interview-question-sets/{id}/` |

### Example flow (curl)

```bash
# 1. Create a department + job position
curl -X POST http://127.0.0.1:8000/api/departments/ \
  -H "Content-Type: application/json" \
  -d '{"name": "Engineering"}'

curl -X POST http://127.0.0.1:8000/api/job-positions/ \
  -H "Content-Type: application/json" \
  -d '{"department": 1, "title": "Backend Engineer",
       "description": "Build Django REST APIs on PostgreSQL.",
       "required_skills": ["Python", "Django", "PostgreSQL"]}'

# 2. Create a candidate and upload a resume
curl -X POST http://127.0.0.1:8000/api/candidates/ \
  -H "Content-Type: application/json" \
  -d '{"full_name": "Jane Doe", "email": "jane@example.com"}'

curl -X POST http://127.0.0.1:8000/api/resumes/ \
  -F "candidate=1" -F "file=@/path/to/jane_resume.pdf"

# 3. Run the AI agents
curl -X POST http://127.0.0.1:8000/api/screening/run/ \
  -H "Content-Type: application/json" \
  -d '{"candidate_id": 1, "job_position_id": 1}'

curl -X POST http://127.0.0.1:8000/api/interview-questions/generate/ \
  -H "Content-Type: application/json" \
  -d '{"candidate_id": 1, "job_position_id": 1}'
```

## Try the agents without a database

```bash
python run_pipeline.py
```

This runs the `HRPipelineFlow` (Agent 1 → Agent 2) on a built-in sample resume
and prints both the screening report and the generated questions.
