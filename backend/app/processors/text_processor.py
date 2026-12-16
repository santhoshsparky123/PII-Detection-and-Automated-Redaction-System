"""Plain text input validation and statistics."""

from dataclasses import dataclass
from app.config import get_settings


class DocumentValidationError(ValueError):
    """Raised when an uploaded document or text input fails validation."""


@dataclass
class TextExtractionResult:
    text: str
    char_count: int
    word_count: int


def process_text_input(text: str) -> TextExtractionResult:
    settings = get_settings()
    if text is None or not text.strip():
        raise DocumentValidationError("Input text cannot be empty.")
    if len(text) > settings.MAX_TEXT_LENGTH:
        raise DocumentValidationError(
            f"Input text exceeds maximum allowed length of {settings.MAX_TEXT_LENGTH:,} characters."
        )
    words = len(text.split())
    return TextExtractionResult(text=text, char_count=len(text), word_count=words)
