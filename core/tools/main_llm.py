"""
Shared LLM instance used by every CrewAI agent in the project.

CrewAI's `LLM` wrapper is pointed at OpenAI using the model, temperature and
API key that are loaded from environment variables in `config/settings.py`.
"""
from crewai import LLM
from django.conf import settings

basic_llm = LLM(
    model=settings.OPENAI_MODEL,
    temperature=settings.OPENAI_DEFAULT_TEMPERATURE,
    api_key=settings.OPENAI_API_KEY,
)
