"""Shared AI contracts: allowed categories, Gemini response schemas, and payload normalizers.

Used by both the live Gemini client and the deterministic mock implementation so the
two always return identically shaped data.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.services.text_safety import sanitize_plain_text

ALLOWED_CATEGORIES: tuple[str, ...] = (
    "bottle",
    "id_card",
    "earphones",
    "charger",
    "calculator",
    "bag",
    "keys",
    "umbrella",
    "phone",
    "wallet",
    "laptop",
    "stationery",
    "clothing",
    "jewellery",
    "other",
)


class _PublicAttrsSchema(BaseModel):
    color: str = ""
    brand: str = ""
    material: str = ""
    size: str = ""
    condition: str = ""
    distinguishing_summary_safe: str = ""


class _PrivateAttrsSchema(BaseModel):
    stickers: str = ""
    scratches_or_damage: str = ""
    engravings_or_names: str = ""
    contents: str = ""
    case_or_cover: str = ""
    lock_screen_or_wallpaper: str = ""
    other_unique_marks: str = ""


class IntakeExtractionSchema(BaseModel):
    category: str = Field(description="One of the 15 allowed item categories.")
    title_suggestion: str = ""
    public_attrs: _PublicAttrsSchema
    private_attrs: _PrivateAttrsSchema
    visual_caption: str = ""


class QuestionsSchema(BaseModel):
    questions: list[str] = Field(min_length=3, max_length=3)


class _PerQuestionGradeSchema(BaseModel):
    score: float
    reason: str


class GradingSchema(BaseModel):
    per_question: list[_PerQuestionGradeSchema]
    total: float
    reasoning: str


def detect_image_mime_type(image_bytes: bytes) -> str:
    """Detect JPEG/PNG/WEBP MIME type from magic header bytes."""
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def normalize_extracted_payload(parsed: dict[str, Any], title: str) -> dict[str, Any]:
    """Ensure extracted JSON has canonical category, public_attrs, and private_attrs keys."""
    category = str(parsed.get("category", "other")).strip().lower()
    if category not in ALLOWED_CATEGORIES:
        category = "other"

    raw_public = parsed.get("public_attrs") or {}
    raw_private = parsed.get("private_attrs") or {}

    public_keys = (
        "color",
        "brand",
        "material",
        "size",
        "condition",
        "distinguishing_summary_safe",
    )
    private_keys = (
        "stickers",
        "scratches_or_damage",
        "engravings_or_names",
        "contents",
        "case_or_cover",
        "lock_screen_or_wallpaper",
        "other_unique_marks",
    )
    public_attrs = {
        k: sanitize_plain_text(str(raw_public.get(k) or ""), max_len=240) for k in public_keys
    }
    private_attrs = {
        k: sanitize_plain_text(str(raw_private.get(k) or ""), max_len=240) for k in private_keys
    }

    return {
        "category": category,
        "title_suggestion": sanitize_plain_text(
            str(parsed.get("title_suggestion") or title), max_len=200
        ),
        "public_attrs": public_attrs,
        "private_attrs": private_attrs,
        "visual_caption": sanitize_plain_text(str(parsed.get("visual_caption") or ""), max_len=500),
    }
