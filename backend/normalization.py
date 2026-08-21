"""Node 1: deterministic input normalization and entity discovery."""
import re
from pydantic import BaseModel, Field

class NormalizedInput(BaseModel):
    original_text: str
    normalized_text: str
    urls: list[str] = Field(default_factory=list)
    emails: list[str] = Field(default_factory=list)
    domain_names: list[str] = Field(default_factory=list)
    normalization_notes: list[str] = Field(default_factory=list)

def normalize_input(text: str) -> NormalizedInput:
    normalized = re.sub(r"\s+", " ", text.strip())
    urls = list(dict.fromkeys(re.findall(r"https?://[^\s<>\"']+", text, re.I)))
    emails = list(dict.fromkeys(re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", text, re.I)))
    domains = list(dict.fromkeys(re.findall(r"(?<![@\w])(?:[a-z0-9-]+\.)+[a-z]{2,}(?![\w])", text, re.I)))
    return NormalizedInput(original_text=text, normalized_text=normalized, urls=urls, emails=emails, domain_names=domains,
                            normalization_notes=["Whitespace normalized; entities extracted deterministically."])