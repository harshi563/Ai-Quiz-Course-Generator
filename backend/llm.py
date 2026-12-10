import json
import os
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from backend.models import Course, Quiz

load_dotenv(override=True)


class AIServiceError(Exception):
    """Custom error raised when the AI config is missing or the AI reply is invalid."""


def _get_gemini_client_and_model() -> tuple[genai.Client, str]:
    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv("GEMINI_MODEL")

    if not api_key:
        raise AIServiceError("GEMINI_API_KEY is missing in .env.")
    if not model_name:
        raise AIServiceError("GEMINI_MODEL is missing in .env.")

    return genai.Client(api_key=api_key), model_name


def _generate_structured_json(prompt: str, schema: type[BaseModel]) -> BaseModel:
    client, model_name = _get_gemini_client_and_model()

    last_exc: Exception | None = None
    response = None

    # Retry up to 3 times if Gemini returns a temporary 503 overload
    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
            break
        except Exception as exc:
            last_exc = exc
            if "503" in str(exc) or "UNAVAILABLE" in str(exc):
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
            raise AIServiceError(f"Failed to contact Gemini API: {exc}") from exc

    if response is None:
        raise AIServiceError(f"Failed to contact Gemini API: {last_exc}")

    raw_text = response.text
    if not raw_text:
        raise AIServiceError("Gemini returned an empty response.")

    try:
        parsed_json = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise AIServiceError(f"AI did not return valid JSON: {exc}") from exc

    try:
        return schema.model_validate(parsed_json)
    except ValidationError as exc:
        raise AIServiceError(f"AI JSON did not match expected structure: {exc}") from exc


def generate_quiz(
    topic: str, num_questions: int = 5, difficulty: str = "Beginner"
) -> Quiz:
    prompt = f"""
    Create a clear multiple-choice quiz about: "{topic}" at the "{difficulty}" level.

    Rules:
    - Set "topic" to "{topic}".
    - Set "difficulty" to "{difficulty}".
    - Set "estimated_minutes" to a realistic integer (e.g. 5 to 20).
    - Generate exactly {num_questions} questions, each with exactly 4 options.
    - "correct_answer" must match one of the 4 options word-for-word.
    - "explanation" should briefly explain why the correct answer is right.
    """
    return _generate_structured_json(prompt=prompt, schema=Quiz)


def generate_course(
    topic: str, num_modules: int = 4, difficulty: str = "Beginner"
) -> Course:
    prompt = f"""
    Create a well-structured course about: "{topic}" at the "{difficulty}" level.

    Rules:
    - Set "topic" to "{topic}".
    - Set "difficulty" to "{difficulty}".
    - Set "estimated_minutes" to a realistic integer (e.g. 20 to 60).
    - Write a clear course "title" and a concise 2-sentence "description".
    - Create exactly {num_modules} modules, numbered 1 to {num_modules}.
    - Each module must have 2 to 3 lessons with "title", 1-sentence "summary", and helpful 3-5 sentence "content".
    """
    return _generate_structured_json(prompt=prompt, schema=Course)


def generate_quiz_from_course(course: dict, num_questions: int = 5) -> Quiz:
    lesson_lines = []
    for mod in course.get("modules", []):
        lesson_lines.append(f"Module {mod.get('module_number')}: {mod.get('title')}")
        for lesson in mod.get("lessons", []):
            lesson_lines.append(
                f"  - {lesson.get('title')}: {lesson.get('summary', '')}"
            )

    outline = "\n".join(lesson_lines)
    topic = course.get("topic", course.get("title", "Course"))
    difficulty = course.get("difficulty", "Beginner")

    prompt = f"""
    Create a multiple-choice quiz based specifically on this course:
    Title: "{course.get('title', topic)}"
    Difficulty: "{difficulty}"
    Course Outline:
    {outline}

    Rules:
    - Set "topic" to "{topic}".
    - Set "title" to "{course.get('title', topic)} — Practice Quiz".
    - Set "difficulty" to "{difficulty}".
    - Set "estimated_minutes" to a realistic integer (e.g. 5 to 15).
    - Generate exactly {num_questions} questions covering the lessons above, each with exactly 4 options.
    - "correct_answer" must match one of the 4 options word-for-word.
    - "explanation" should briefly explain why the correct answer is right.
    """
    return _generate_structured_json(prompt=prompt, schema=Quiz)