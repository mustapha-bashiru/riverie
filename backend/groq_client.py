import json
import os
import re
from pathlib import Path
from typing import Optional, Type, TypeVar
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, ValidationError

# Generic TypeVar so call_groq_node returns the exact Pydantic model passed to it
T = TypeVar("T", bound=BaseModel)

# Load environment variables relative to this file
load_dotenv(Path(__file__).parent / ".env")

_client: Optional[Groq] = None


def _get_client() -> Groq:
    """Lazy initializer for Groq client."""
    global _client
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set in environment or .env file.")

    if _client is None:
        _client = Groq(api_key=api_key)
    return _client


def _clean_json_string(raw_response: str) -> str:
    """Strips markdown code block wrappers if present in response string."""
    text = raw_response.strip()
    # Safely matches ```json ... ``` or ``` ... ```
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text


def call_groq_node(
    system_prompt: str,
    user_input: str,
    response_model: Type[T],
    model: str | None = None,
    temperature: float = 0.0,
    max_retries: int = 2,
) -> T:
    """
    Calls Groq API enforcing structured JSON matching response_model schema.
    Handles regex cleaning, Pydantic validation, and automated retries on failure.
    """
    client = _get_client()
    model = model or os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
    schema_json = json.dumps(response_model.model_json_schema(), indent=2)

    full_system_prompt = (
        f"{system_prompt}\n\n"
        f"CRITICAL: You MUST reply ONLY with a valid JSON object matching this schema:\n"
        f"```json\n{schema_json}\n```\n"
        f"Do not include any intro, markdown text, or explanations outside the JSON."
    )

    messages = [
        {"role": "system", "content": full_system_prompt},
        {"role": "user", "content": user_input},
    ]

    for attempt in range(max_retries + 1):
        chat_completion = client.chat.completions.create(
            messages=messages,
            model=model,
            temperature=temperature,
            response_format={"type": "json_object"},
        )

        raw_content = chat_completion.choices[0].message.content or ""

        try:
            cleaned_json = _clean_json_string(raw_content)
            data = json.loads(cleaned_json)
            return response_model.model_validate(data)

        except (ValidationError, json.JSONDecodeError) as e:
            if attempt == max_retries:
                raise RuntimeError(
                    f"Failed to parse model output into {response_model.__name__} "
                    f"after {max_retries + 1} attempts. Last error: {e}"
                ) from e

            # Retry loop: feed error details back to model to self-correct
            messages.append({"role": "assistant", "content": raw_content})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Your output failed validation with error: {e}.\n"
                        f"Please output valid JSON matching the schema strictly."
                    ),
                }
            )