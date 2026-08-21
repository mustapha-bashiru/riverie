"""Shared helpers for Gemini structured-output schemas and responses."""

import json
import re
import time
from typing import Any, Dict, Type, TypeVar

import google.generativeai as genai
from pydantic import BaseModel
from pydantic import ValidationError


ModelT = TypeVar("ModelT", bound=BaseModel)


def is_gemini_limit_error(error: Exception) -> bool:
    """Return whether an exception indicates Gemini quota/rate limiting."""
    error_name = type(error).__name__.lower()
    message = str(error).lower()
    limit_markers = (
        "429",
        "resourceexhausted",
        "resource exhausted",
        "quota exceeded",
        "quota limit",
        "rate limit",
        "ratelimit",
        "too many requests",
    )
    return any(marker in error_name or marker in message for marker in limit_markers)


def dereference_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve local Pydantic ``$ref`` entries using the root ``$defs`` map."""
    definitions = schema.get("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, list):
            return [resolve(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            ref_key = node["$ref"].split("/")[-1]
            if ref_key in definitions:
                resolved = resolve(definitions[ref_key])
                overrides = {
                    key: resolve(value)
                    for key, value in node.items()
                    if key != "$ref"
                }
                return {**resolved, **overrides}
        return {key: resolve(value) for key, value in node.items()}

    return resolve(schema)


def clean_schema_dict(node: Any) -> Any:
    """Remove JSON Schema features unsupported by Gemini response schemas."""
    if isinstance(node, list):
        return [clean_schema_dict(item) for item in node]
    if not isinstance(node, dict):
        return node

    cleaned = {key: clean_schema_dict(value) for key, value in node.items()}
    for choice_key in ("anyOf", "oneOf"):
        if choice_key not in cleaned:
            continue
        choices = cleaned.pop(choice_key)
        non_null_choices = [
            choice for choice in choices
            if isinstance(choice, dict) and choice.get("type") != "null"
        ]
        if non_null_choices:
            for key, value in non_null_choices[0].items():
                cleaned.setdefault(key, value)
        cleaned["nullable"] = True

    for unsupported_key in (
        "title",
        "default",
        "$defs",
        "$ref",
        "additionalProperties",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
    ):
        cleaned.pop(unsupported_key, None)

    if isinstance(cleaned.get("required"), list):
        properties = cleaned.get("properties")
        if isinstance(properties, dict):
            required = [field for field in cleaned["required"] if field in properties]
            if required:
                cleaned["required"] = required
            else:
                cleaned.pop("required")
        else:
            cleaned.pop("required")
    return cleaned


def get_clean_schema(model_class: Type[BaseModel]) -> Dict[str, Any]:
    """Build a dereferenced Gemini-compatible schema for a Pydantic model."""
    return clean_schema_dict(dereference_schema(model_class.model_json_schema()))


def clean_json_response(text: str) -> str:
    """Strip an optional Markdown JSON fence from a model response."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def generate_structured_content(
    model: Any,
    prompt: str,
    response_model: Type[ModelT],
    *,
    system_prompt: str = "",
    temperature: float = 0,
    max_attempts: int = 3,
    timeout: float = 120.0,
) -> ModelT:
    """Generate, parse, and validate a Gemini structured response with retries."""
    current_prompt = prompt
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = model.generate_content(
                current_prompt,
                generation_config=genai.GenerationConfig(
                    response_mime_type="application/json",
                    response_schema=get_clean_schema(response_model),
                    temperature=temperature,
                ),
                request_options={"timeout": timeout},
            )
            response_text = clean_json_response(response.text or "")
            if not response_text:
                raise ValueError("Gemini returned an empty response")
            return response_model.model_validate(json.loads(response_text))
        except Exception as error:
            if is_gemini_limit_error(error):
                from groq_client import call_groq_node

                return call_groq_node(
                    system_prompt,
                    prompt,
                    response_model,
                    temperature=temperature,
                )
            if not isinstance(error, (json.JSONDecodeError, ValidationError, ValueError)):
                raise
            last_error = error
            if attempt == max_attempts:
                break
            current_prompt = (
                f"{prompt}\n\n"
                "Your previous response was empty or did not match the required schema. "
                "Return one complete JSON object with every required field populated."
            )
            time.sleep(attempt)

    raise RuntimeError(
        f"Gemini failed to return a valid {response_model.__name__} "
        f"after {max_attempts} attempts: {last_error}"
    ) from last_error