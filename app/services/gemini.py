"""Gemini AI service wrapper with deterministic offline MOCK MODE fallback.

Configured models (via `app.config.settings` / environment variables):
- `GEMINI_MODEL` (default: ``gemini-3.8-flash``): Multimodal vision + structured JSON
  attribute extraction, verification question generation, answer grading, and match
  explanation generation.
- `GEMINI_EMBED_MODEL` (default: ``gemini-embedding-001``): Vector embedding generation
  for item text summaries and visual captions.
"""

from __future__ import annotations

import difflib
import hashlib
import html
import json
import logging
import math
import os
import re
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, TypeVar

from pydantic import BaseModel, Field

from app.config import settings

T = TypeVar("T")

EMBEDDING_DIM = 256
EMBEDDING_CACHE_MAX_SIZE = 1024
GEMINI_TIMEOUT_MS = 20_000
MAX_RETRIES = 3

_API_KEY_RE = re.compile(r"AIza[0-9A-Za-z_-]{20,}")
_QUERY_KEY_RE = re.compile(r"([?&](?:key|api_key)=)[^&\s]+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{6,}\d)(?!\w)")
_SCRIPT_STYLE_RE = re.compile(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def redact_sensitive_text(message: str) -> str:
    """Redact API keys, query key params, emails, and phone numbers from logs."""
    cleaned = _API_KEY_RE.sub("[REDACTED_API_KEY]", message)
    cleaned = _QUERY_KEY_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _PHONE_RE.sub("[REDACTED_CONTACT]", cleaned)
    return cleaned


def sanitize_plain_text(value: str, max_len: int = 2000) -> str:
    """Strip HTML/script markup and control characters, then enforce max length."""
    if not value:
        return ""
    text = html.unescape(str(value))
    text = _SCRIPT_STYLE_RE.sub(" ", text)
    text = _HTML_TAG_RE.sub(" ", text)
    text = _CONTROL_CHARS_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[:max_len].rstrip()
    return text


class CloudRunJsonFormatter(logging.Formatter):
    """Format log records as single-line JSON for Google Cloud Logging on Cloud Run."""

    def __init__(self, default_agent: str = "Application") -> None:
        super().__init__()
        self.default_agent = default_agent

    def format(self, record: logging.LogRecord) -> str:
        """Serialize log record with severity, message, agent, and item_id."""
        payload: dict[str, Any] = {
            "severity": record.levelname,
            "message": redact_sensitive_text(record.getMessage()),
            "agent": getattr(record, "agent", self.default_agent),
            "item_id": getattr(record, "item_id", None),
            "logger": record.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        return json.dumps(payload, ensure_ascii=False)


def get_structured_logger(name: str, default_agent: str = "Application") -> logging.Logger:
    """Return a logger emitting redacted structured JSON lines to stdout."""
    structured = logging.getLogger(name)
    has_cloud_handler = any(
        isinstance(getattr(h, "formatter", None), CloudRunJsonFormatter)
        for h in structured.handlers
    )
    if not has_cloud_handler:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(CloudRunJsonFormatter(default_agent=default_agent))
        structured.addHandler(handler)
    if structured.level == logging.NOTSET:
        structured.setLevel(logging.INFO)
    structured.propagate = False
    return structured


logger = get_structured_logger(__name__, default_agent="GeminiService")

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

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "at",
        "by",
        "for",
        "found",
        "from",
        "in",
        "is",
        "it",
        "left",
        "lost",
        "my",
        "near",
        "of",
        "on",
        "or",
        "picked",
        "report",
        "small",
        "the",
        "to",
        "up",
        "was",
        "with",
    }
)

_TOKEN_SYNONYMS: dict[str, str] = {
    "airdopes": "earphones",
    "airpods": "earphones",
    "buds": "earphones",
    "earbud": "earphones",
    "earbuds": "earphones",
    "headphone": "earphones",
    "headphones": "earphones",
    "backpack": "bag",
    "rucksack": "bag",
    "handbag": "bag",
    "satchel": "bag",
    "thermosteel": "bottle",
    "flask": "bottle",
    "tumbler": "bottle",
    "navy": "blue",
    "charcoal": "grey",
    "gray": "grey",
    "silver": "metallic",
    "stainless": "steel",
    "keychain": "carabiner",
}

_CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("earphones", (r"\bearphones?\b", r"\bearbuds?\b", r"\bairpods?\b", r"\bairdopes?\b", r"\bheadphones?\b", r"\btws\b", r"\banc\b")),
    ("id_card", (r"\bid\s*card\b", r"\bstudent\s*id\b", r"\bidentity\s*card\b", r"\blanyards?\b", r"\bsmart\s*card\b", r"\bbadges?\b")),
    ("jewellery", (r"\brings?\b", r"\bwatch(?:es)?\b", r"\bsmartwatch(?:es)?\b", r"\bbracelets?\b", r"\bnecklaces?\b", r"\bearrings?\b", r"\bchains?\b", r"\bpendants?\b")),
    ("calculator", (r"\bcalculators?\b", r"\bcasio\b", r"\bfx-?991\w*", r"\bscientific\b")),
    ("bag", (r"\bbackpacks?\b", r"\bbags?\b", r"\brucksacks?\b", r"\btotes?\b", r"\bsatchels?\b", r"\bduffels?\b", r"\bpouch(?:es)?\b")),
    ("bottle", (r"\bbottles?\b", r"\bflasks?\b", r"\bthermos(?:teel)?\b", r"\bmilton\b", r"\bcello\b", r"\bhydro\b")),
    ("charger", (r"\bchargers?\b", r"\badapters?\b", r"\bpower\s*banks?\b", r"\busb-?c\b", r"\bcables?\b")),
    ("keys", (r"\bkeys?\b", r"\bkeyrings?\b", r"\bfobs?\b")),
    ("umbrella", (r"\bumbrellas?\b", r"\bparasols?\b")),
    ("phone", (r"\bphones?\b", r"\biphones?\b", r"\bsmartphones?\b", r"\bmobiles?\b", r"\bpixel\b", r"\boneplus\b", r"\bsamsung\b")),
    ("wallet", (r"\bwallets?\b", r"\bpurses?\b", r"\bcardholders?\b", r"\bbillfolds?\b")),
    ("laptop", (r"\blaptops?\b", r"\bmacbooks?\b", r"\bthinkpads?\b", r"\bchromebooks?\b")),
    ("stationery", (r"\bpens?\b", r"\bpencils?\b", r"\bnotebooks?\b", r"\bdiar(?:y|ies)\b", r"\bmarkers?\b", r"\bgeometry\b")),
    ("clothing", (r"\bjackets?\b", r"\bhoodies?\b", r"\bsweaters?\b", r"\bcaps?\b", r"\bhats?\b", r"\bscar(?:f|ves)\b", r"\bshirts?\b", r"\bblazers?\b")),
]

_COLORS: tuple[str, ...] = (
    "black",
    "blue",
    "navy",
    "red",
    "green",
    "yellow",
    "grey",
    "gray",
    "silver",
    "white",
    "brown",
    "pink",
    "purple",
    "orange",
    "gold",
)

_BRANDS: tuple[str, ...] = (
    "Milton",
    "Cello",
    "Casio",
    "boAt",
    "Apple",
    "Samsung",
    "OnePlus",
    "Sony",
    "JBL",
    "Wildcraft",
    "American Tourister",
    "Dell",
    "HP",
    "Lenovo",
    "NIAT",
)

_MATERIALS: tuple[str, ...] = (
    "stainless steel",
    "steel",
    "plastic",
    "leather",
    "fabric",
    "canvas",
    "nylon",
    "metal",
    "silicone",
    "glass",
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


class _IntakeExtractionSchema(BaseModel):
    category: str = Field(description="One of the 15 allowed item categories.")
    title_suggestion: str = ""
    public_attrs: _PublicAttrsSchema
    private_attrs: _PrivateAttrsSchema
    visual_caption: str = ""


class _QuestionsSchema(BaseModel):
    questions: list[str] = Field(min_length=3, max_length=3)


class _PerQuestionGradeSchema(BaseModel):
    score: float
    reason: str


class _GradingSchema(BaseModel):
    per_question: list[_PerQuestionGradeSchema]
    total: float
    reasoning: str


def _normalize_vector(vec: list[float]) -> list[float]:
    """L2-normalize a float vector, returning a zero vector if norm is 0."""
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [float(v / norm) for v in vec]


def _tokenize_for_embedding(text: str) -> list[str]:
    """Extract normalized domain tokens, synonyms, and character n-grams."""
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    tokens: list[str] = []
    for tok in raw_tokens:
        if len(tok) <= 1 or tok in _STOPWORDS:
            continue
        canonical = _TOKEN_SYNONYMS.get(tok, tok)
        tokens.append(canonical)
        if canonical != tok:
            tokens.append(tok)
    return tokens


def _mock_embed_text(text: str) -> list[float]:
    """Compute a deterministic 256-dim signed hashing-trick embedding."""
    vec = [0.0] * EMBEDDING_DIM
    tokens = _tokenize_for_embedding(text)
    if not tokens:
        return vec

    weighted_features: list[tuple[str, float]] = []
    for tok in tokens:
        weighted_features.append((f"w:{tok}", 2.0))
        if len(tok) >= 4:
            for idx in range(len(tok) - 3):
                weighted_features.append((f"c:{tok[idx:idx + 4]}", 0.4))

    for i in range(len(tokens) - 1):
        weighted_features.append((f"b:{tokens[i]}_{tokens[i + 1]}", 1.2))

    for feat, weight in weighted_features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign * weight

    return _normalize_vector(vec)


def _infer_category(text: str) -> str:
    """Infer one of the 15 fixed categories using word-bounded regex rules."""
    lower = text.lower()
    for category, patterns in _CATEGORY_RULES:
        for pat in patterns:
            if re.search(pat, lower):
                return category
    return "other"


def _extract_first_match(text: str, candidates: tuple[str, ...]) -> str:
    """Return first matching candidate keyword (preserving candidate casing)."""
    lower = text.lower()
    for candidate in candidates:
        if re.search(rf"\b{re.escape(candidate.lower())}\b", lower):
            return candidate
    return ""


def _extract_clause(text: str, patterns: tuple[str, ...]) -> str:
    """Extract short descriptive snippet around private-attribute indicators."""
    for pat in patterns:
        match = re.search(pat, text, flags=re.IGNORECASE)
        if match:
            return match.group(0).strip(" .,;:")
    return ""


def _mock_extract_attributes(
    image_bytes: bytes | None,
    title: str,
    description: str,
) -> dict[str, Any]:
    """Deterministic keyword-based attribute extraction for MOCK MODE."""
    combined = f"{title}. {description}".strip()
    category = _infer_category(combined)
    color = _extract_first_match(combined, _COLORS)
    if color == "gray":
        color = "grey"
    elif color == "navy":
        color = "blue"

    brand = _extract_first_match(combined, _BRANDS)
    material = _extract_first_match(combined, _MATERIALS)

    size_match = re.search(
        r"\b(\d+(?:\.\d+)?\s*(?:l|ml|oz|gb|inch|cm))\b", combined, re.IGNORECASE
    )
    size = size_match.group(1) if size_match else ""

    condition = ""
    for cond in ("new", "good", "used", "worn", "broken", "cracked", "scratched"):
        if re.search(rf"\b{cond}\b", combined, re.IGNORECASE):
            condition = cond
            break

    stickers = _extract_clause(
        combined,
        (
            r"(?:[a-z0-9]+\s+){0,3}sticker(?:\s+of\s+[a-z0-9\s]{1,25})?",
            r"decal\s+[a-z0-9\s]{1,25}",
        ),
    )
    scratches = _extract_clause(
        combined,
        (
            r"(?:diagonal|small|visible|deep|light)?\s*(?:scratch|scratches|dent|crack|broken)[^.,;]{0,35}",
        ),
    )
    engravings = _extract_clause(
        combined,
        (
            r"(?:name|initials|engraved|written|labeled|labelled)[^.,;]{0,40}",
        ),
    )
    contents = _extract_clause(
        combined,
        (
            r"(?:inside|contains?|with\s+neon|pocket|ear\s*tips)[^.,;]{0,40}",
        ),
    )
    case_or_cover = _extract_clause(
        combined,
        (
            r"(?:[a-z]+\s+){0,2}(?:carabiner|keychain|lanyard|sleeve|case|cover)[^.,;]{0,30}",
        ),
    )
    wallpaper = _extract_clause(
        combined,
        (
            r"(?:lock\s*screen|wallpaper|homescreen)[^.,;]{0,35}",
        ),
    )

    safe_parts = [p for p in (color, brand, material, category.replace("_", " ")) if p]
    safe_summary = " ".join(safe_parts).strip() or title.strip()

    image_note = " Image provided." if image_bytes else ""
    visual_caption = (
        f"{safe_summary} item.{image_note}".strip()
        if safe_summary
        else f"Campus {category.replace('_', ' ')} item.{image_note}".strip()
    )

    return {
        "category": category,
        "title_suggestion": title.strip() or f"{color} {category}".strip().title(),
        "public_attrs": {
            "color": color,
            "brand": brand,
            "material": material,
            "size": size,
            "condition": condition or "used",
            "distinguishing_summary_safe": safe_summary,
        },
        "private_attrs": {
            "stickers": stickers,
            "scratches_or_damage": scratches,
            "engravings_or_names": engravings,
            "contents": contents,
            "case_or_cover": case_or_cover,
            "lock_screen_or_wallpaper": wallpaper,
            "other_unique_marks": "",
        },
        "visual_caption": visual_caption,
    }


def _question_for_attr(key: str, category: str) -> str:
    """Create a non-leaking verification question for a private attribute key."""
    norm_key = key.strip().lower()
    templates: dict[str, str] = {
        "stickers": "Are there any stickers or decals on the item? Describe them.",
        "sticker": "Are there any stickers or decals on the item? Describe them.",
        "case_sticker": "What logo or sticker is placed on the case or cover?",
        "scratches_or_damage": "Describe any scratches, dents, or wear marks and where they are.",
        "scratch": "Describe any scratches or damage on the item.",
        "engravings_or_names": "Is there a name, initials, or engraving on the item? What does it say?",
        "engraving": "What exact name, text, or engraving appears on the item?",
        "contents": "What specific items, accessories, or parts are inside?",
        "pocket_item": "What item is inside the pocket or compartment?",
        "case_or_cover": "Describe any attached keychain, carabiner, sleeve, case, or lanyard.",
        "keychain": "What keychain, carabiner, or clip is attached to the item?",
        "lock_screen_or_wallpaper": "What image or description appears on the lock screen or wallpaper?",
        "serial_suffix": "What are the last characters of the serial number or tag?",
        "ear_tip_color": "What color are the ear tips or inner accessories?",
        "cap_inside": "Describe the inside of the cap or lid.",
        "back_cover": "Is there anything notable or missing on the back cover?",
        "zipper": "Describe any unique detail or condition of the zipper.",
    }
    if norm_key in templates:
        return templates[norm_key]
    readable = norm_key.replace("_", " ")
    return f"Please describe the specific {readable} detail on your {category.replace('_', ' ')}."


_CATEGORY_FALLBACK_QUESTIONS: dict[str, list[str]] = {
    "bottle": [
        "What stickers or decals, if any, are on the bottle?",
        "Describe any dents, scratches, or markings on the bottle or cap.",
        "What color or style is the lid, strap, or inner seal?",
    ],
    "id_card": [
        "What exact name or roll number is printed on the card?",
        "What color and clip style is the attached lanyard or holder?",
        "Are there any stickers or extra cards inside the sleeve?",
    ],
    "earphones": [
        "Describe any scratches, stickers, or marks on the charging case.",
        "What color are the ear tips or inside LED/hinge area?",
        "Are both earbuds inside, or is anything missing/engraved?",
    ],
    "calculator": [
        "Is there a name, roll number, or engraving on the calculator or slide cover?",
        "What stickers or markings are on the back cover?",
        "Are there any missing screws, worn keys, or custom marks?",
    ],
    "bag": [
        "What keychain, carabiner, or tag is attached to the bag?",
        "Name one specific item inside one of the pockets.",
        "Describe any wear, broken zipper pulls, or patches on the bag.",
    ],
}

_DEFAULT_FALLBACK_QUESTIONS: list[str] = [
    "Describe any unique sticker, engraving, or custom mark on the item.",
    "Describe any scratches, dents, or wear in a specific spot.",
    "What accessory, attachment, or item inside helps prove it is yours?",
]


def _question_topic(question: str) -> str:
    """Return a coarse topic key so fallback questions do not repeat the same subject."""
    low = question.lower()
    for topic in ("sticker", "engrav", "scratch", "dent", "cap", "lid", "pocket", "keychain", "wallpaper"):
        if topic in low:
            return topic
    return low


def _mock_generate_questions(private_attrs: dict[str, Any], category: str) -> list[str]:
    """Generate exactly 3 non-leaking questions from populated private attributes."""
    questions: list[str] = []
    seen_topics: set[str] = set()
    for key, value in private_attrs.items():
        if value is not None and str(value).strip():
            q = _question_for_attr(str(key), category)
            topic = _question_topic(q)
            if q not in questions and topic not in seen_topics:
                questions.append(q)
                seen_topics.add(topic)
        if len(questions) == 3:
            return questions

    fallbacks = _CATEGORY_FALLBACK_QUESTIONS.get(category, _DEFAULT_FALLBACK_QUESTIONS)
    for q in fallbacks + _DEFAULT_FALLBACK_QUESTIONS:
        topic = _question_topic(q)
        if q not in questions and topic not in seen_topics:
            questions.append(q)
            seen_topics.add(topic)
        if len(questions) == 3:
            break
    return questions[:3]


def _score_answer_against_truth(answer: str, expected: str) -> tuple[float, str]:
    """Score one answer against an expected private-attribute string."""
    ans_clean = re.sub(r"[^a-z0-9\s]", " ", answer.lower()).strip()
    exp_clean = re.sub(r"[^a-z0-9\s]", " ", expected.lower()).strip()

    non_answers = {
        "idk",
        "dont know",
        "do not know",
        "na",
        "n a",
        "unknown",
        "none",
        "nothing",
        "no idea",
        "nil",
    }
    if not ans_clean or (ans_clean in non_answers and exp_clean not in non_answers):
        return 0.0, "No verifiable detail provided."
    if not exp_clean:
        return 0.5, "No recorded ground truth for comparison; partial credit."

    if exp_clean in ans_clean or ans_clean in exp_clean:
        return 1.0, "Answer matches recorded distinguishing detail."

    ans_tokens = {t for t in ans_clean.split() if len(t) > 1 and t not in _STOPWORDS}
    exp_tokens = {t for t in exp_clean.split() if len(t) > 1 and t not in _STOPWORDS}
    if not exp_tokens:
        exp_tokens = set(exp_clean.split())
    if not ans_tokens:
        ans_tokens = set(ans_clean.split())

    overlap = ans_tokens & exp_tokens
    recall = len(overlap) / max(1, len(exp_tokens))
    seq_ratio = difflib.SequenceMatcher(None, ans_clean, exp_clean).ratio()
    score = round(min(1.0, max(recall, seq_ratio * 0.9)), 3)

    if score >= 0.70:
        reason = "Answer closely matches the recorded private detail."
    elif score >= 0.35:
        reason = "Answer partially matches the recorded private detail."
    else:
        reason = "Answer does not match the recorded private detail."
    return score, reason


def _infer_attr_key_for_question(
    question: str,
    populated_items: list[tuple[str, str]],
    used_keys: set[str],
    index: int,
) -> tuple[str, str] | None:
    """Match a verification question to the most relevant unused private attribute."""
    q_lower = question.lower()
    key_hints: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (("sticker", "decal", "logo"), ("stickers", "sticker", "case_sticker")),
        (("scratch", "dent", "wear", "damage", "crack"), ("scratches_or_damage", "scratch")),
        (("name", "initial", "engrav", "roll"), ("engravings_or_names", "engraving")),
        (("serial", "last characters", "tag"), ("serial_suffix", "other_unique_marks")),
        (("ear tip", "eartip", "inner accessories"), ("ear_tip_color", "contents")),
        (("pocket", "compartment", "inside", "accessories", "parts"), ("contents", "pocket_item", "cap_inside")),
        (("back cover", "missing"), ("back_cover", "case_or_cover")),
        (("zipper",), ("zipper", "case_or_cover")),
        (("keychain", "carabiner", "clip", "lanyard", "sleeve", "case", "cover"), ("case_or_cover", "keychain")),
        (("lock screen", "wallpaper", "homescreen"), ("lock_screen_or_wallpaper",)),
    ]
    by_key = {k.lower(): (k, v) for k, v in populated_items}
    for words, candidate_keys in key_hints:
        if any(w in q_lower for w in words):
            for ck in candidate_keys:
                if ck in by_key and by_key[ck][0] not in used_keys:
                    return by_key[ck]

    for key, val in populated_items:
        readable = key.replace("_", " ").lower()
        if readable in q_lower and key not in used_keys:
            return key, val

    if index < len(populated_items) and populated_items[index][0] not in used_keys:
        return populated_items[index]

    for key, val in populated_items:
        if key not in used_keys:
            return key, val
    return None


def _mock_grade_answers(
    questions: list[str],
    answers: list[str],
    private_attrs: dict[str, Any],
) -> dict[str, Any]:
    """Deterministically grade 3 verification answers against private_attrs."""
    populated_items = [
        (str(k), str(v).strip())
        for k, v in private_attrs.items()
        if v is not None and str(v).strip()
    ]
    used_keys: set[str] = set()
    per_question: list[dict[str, Any]] = []

    for idx, answer in enumerate(answers):
        if not populated_items:
            ans_clean = re.sub(r"[^a-z0-9\s]", " ", answer.lower()).strip()
            non_answers = {"idk", "dont know", "do not know", "na", "n a", "unknown", "none", "nothing", "no idea", "nil"}
            score = 0.75 if (len(ans_clean) >= 4 and ans_clean not in non_answers) else 0.0
            reason = (
                "Descriptive answer provided with no conflicting attributes."
                if score > 0
                else "No verifiable detail provided."
            )
        else:
            target = _infer_attr_key_for_question(
                questions[idx] if idx < len(questions) else "",
                populated_items,
                used_keys,
                idx,
            )
            if target is not None:
                matched_key, expected_val = target
                used_keys.add(matched_key)
                score, reason = _score_answer_against_truth(answer, expected_val)
            else:
                best_score, best_reason = 0.0, "Answer does not match recorded details."
                for _k, candidate in populated_items:
                    s, r = _score_answer_against_truth(answer, candidate)
                    if s > best_score:
                        best_score, best_reason = s, r
                score, reason = best_score, best_reason

        per_question.append({"score": round(float(score), 3), "reason": reason})

    total = round(
        sum(item["score"] for item in per_question) / max(1, len(per_question)), 3
    )
    if total >= settings.VERIFY_THRESHOLD:
        reasoning = f"Verification passed with mean score {total:.2f} across {len(per_question)} checks."
    else:
        reasoning = f"Verification failed with mean score {total:.2f}; key distinguishing details did not match."

    return {
        "per_question": per_question,
        "total": total,
        "reasoning": reasoning,
    }


def _mock_explain_match(
    lost_summary: str,
    found_summary: str,
    scores: dict[str, float],
) -> str:
    """Build a concise 1-sentence explanation citing the strongest scoring factors."""
    factor_labels = [
        ("visual similarity", float(scores.get("image_score", 0.0))),
        ("description match", float(scores.get("text_score", 0.0))),
        ("campus proximity", float(scores.get("location_score", 0.0))),
        ("time proximity", float(scores.get("time_score", 0.0))),
    ]
    top_factors = sorted(factor_labels, key=lambda pair: pair[1], reverse=True)[:2]
    total = float(scores.get("total_score", 0.0))
    return (
        f"Potential match ({total:.0%}) between '{lost_summary}' and '{found_summary}' "
        f"driven by strong {top_factors[0][0]} ({top_factors[0][1]:.0%}) and "
        f"{top_factors[1][0]} ({top_factors[1][1]:.0%})."
    )


def _detect_image_mime_type(image_bytes: bytes) -> str:
    """Detect JPEG/PNG/WEBP MIME type from magic header bytes."""
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _normalize_extracted_payload(parsed: dict[str, Any], title: str) -> dict[str, Any]:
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
        k: sanitize_plain_text(str(raw_public.get(k) or ""), max_len=240)
        for k in public_keys
    }
    private_attrs = {
        k: sanitize_plain_text(str(raw_private.get(k) or ""), max_len=240)
        for k in private_keys
    }

    return {
        "category": category,
        "title_suggestion": sanitize_plain_text(
            str(parsed.get("title_suggestion") or title), max_len=200
        ),
        "public_attrs": public_attrs,
        "private_attrs": private_attrs,
        "visual_caption": sanitize_plain_text(
            str(parsed.get("visual_caption") or ""), max_len=500
        ),
    }


class GeminiService:
    """Wrapper around `google-genai` with client reuse, embedding cache, and fallback."""

    def __init__(self) -> None:
        self._client: Any | None = None
        self._client_key: str = ""
        self._lock = threading.Lock()
        self._embed_cache: OrderedDict[tuple[bool, str, str], list[float]] = OrderedDict()
        self._last_call_ok: bool | None = None

    def status(self) -> str:
        """Report the effective AI mode: "mock", "live", or "degraded".

        "degraded" means a key is configured but the most recent live call
        exhausted its retries (e.g. quota) and the deterministic fallback served it.
        """
        if self.is_mock_mode():
            return "mock"
        return "degraded" if self._last_call_ok is False else "live"

    def clear_embedding_cache(self) -> None:
        """Clear the in-memory embedding cache (useful for isolated tests)."""
        with self._lock:
            self._embed_cache.clear()

    @property
    def is_mock(self) -> bool:
        """Property alias for `is_mock_mode()`."""
        return self.is_mock_mode()

    @staticmethod
    def is_mock_mode() -> bool:
        """Return True if mock mode is forced or no API key is configured."""
        env_mock = os.environ.get("MOCK_MODE", "").strip().lower()
        if env_mock in {"1", "true", "yes"}:
            return True
        api_key = (os.environ.get("GEMINI_API_KEY", "") or settings.GEMINI_API_KEY).strip()
        if env_mock in {"0", "false", "no"}:
            return not bool(api_key)
        if settings.MOCK_MODE:
            return True
        return not bool(api_key)

    def _get_client(self) -> Any:
        """Lazily construct and reuse one `google.genai.Client` instance."""
        api_key = (os.environ.get("GEMINI_API_KEY", "") or settings.GEMINI_API_KEY).strip()
        with self._lock:
            if self._client is None or self._client_key != api_key:
                from google import genai
                from google.genai import types

                self._client = genai.Client(
                    api_key=api_key,
                    http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
                )
                self._client_key = api_key
            return self._client

    def _run_with_retry(self, fn: Callable[[], T], fallback: Callable[[], T], op_name: str) -> T:
        """Execute a Gemini API call with 3 retries + exponential backoff, falling back safely."""
        if self.is_mock_mode():
            return fallback()

        last_exc: Exception | None = None
        for attempt in range(MAX_RETRIES):
            try:
                result = fn()
                self._last_call_ok = True
                return result
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    "Gemini %s attempt %d/%d failed: %s",
                    op_name,
                    attempt + 1,
                    MAX_RETRIES,
                    redact_sensitive_text(str(exc)),
                )
                exc_text = str(exc)
                if "RESOURCE_EXHAUSTED" in exc_text and (
                    "PerDay" in exc_text or "exceeded your current quota" in exc_text
                ):
                    break
                if attempt < MAX_RETRIES - 1:
                    time.sleep(0.5 * (2**attempt))

        self._last_call_ok = False
        logger.warning(
            "Gemini %s exhausted retries (%s); falling back to mock implementation.",
            op_name,
            redact_sensitive_text(str(last_exc)),
        )
        return fallback()

    def extract_attributes(
        self,
        image_bytes: bytes | None,
        title: str,
        description: str,
    ) -> dict[str, Any]:
        """Extract category, public-safe attributes, private attributes, and visual caption."""

        def _live_call() -> dict[str, Any]:
            from google.genai import types

            client = self._get_client()
            prompt = (
                "You are a campus lost-and-found intake officer. Analyze the item title, "
                "description, and optional photo. Classify `category` strictly from: "
                f"{', '.join(ALLOWED_CATEGORIES)}. Put generic browsing attributes in "
                "`public_attrs` (NEVER leak stickers, engravings, names, passwords, serials, "
                "or unique identifying marks in `public_attrs` or `title_suggestion`). Put ALL "
                "ownership-proving marks/contents/stickers/engravings into `private_attrs`. "
                "Write a detailed, objective `visual_caption` describing appearance.\n\n"
                f"Title: {title}\nDescription: {description}"
            )
            contents: Any = prompt
            if image_bytes:
                contents = [
                    prompt,
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type=_detect_image_mime_type(image_bytes),
                    ),
                ]

            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_IntakeExtractionSchema,
                    temperature=0.1,
                ),
            )
            if not response.text:
                raise ValueError("Empty JSON response from Gemini extract_attributes.")
            parsed = json.loads(response.text)
            return _normalize_extracted_payload(parsed, title)

        return self._run_with_retry(
            _live_call,
            lambda: _mock_extract_attributes(image_bytes, title, description),
            "extract_attributes",
        )

    def _cache_get(self, key: tuple[bool, str, str]) -> list[float] | None:
        """Fetch cached embedding copy and refresh LRU order."""
        with self._lock:
            hit = self._embed_cache.get(key)
            if hit is None:
                return None
            self._embed_cache.move_to_end(key)
            return list(hit)

    def _cache_put(self, key: tuple[bool, str, str], vector: list[float]) -> None:
        """Insert embedding vector into bounded LRU cache."""
        with self._lock:
            self._embed_cache[key] = list(vector)
            self._embed_cache.move_to_end(key)
            while len(self._embed_cache) > EMBEDDING_CACHE_MAX_SIZE:
                self._embed_cache.popitem(last=False)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Return L2-normalized embeddings for a batch, using cache & single API call."""
        if not texts:
            return []

        mock_mode = self.is_mock_mode()
        model_name = settings.GEMINI_EMBED_MODEL
        normalized_inputs = [
            sanitize_plain_text(t, max_len=4000) or "campus lost and found item"
            for t in texts
        ]

        results: dict[str, list[float]] = {}
        uncached: list[str] = []
        seen_uncached: set[str] = set()

        for clean in normalized_inputs:
            cache_key = (mock_mode, model_name, clean)
            cached = self._cache_get(cache_key)
            if cached is not None:
                results[clean] = cached
            elif clean not in seen_uncached:
                seen_uncached.add(clean)
                uncached.append(clean)

        if uncached:
            def _live_batch() -> list[list[float]]:
                client = self._get_client()
                response = client.models.embed_content(
                    model=model_name,
                    contents=uncached,
                )
                embeddings = getattr(response, "embeddings", None) or []
                if len(embeddings) != len(uncached):
                    raise ValueError(
                        f"Expected {len(uncached)} embeddings from Gemini, got {len(embeddings)}."
                    )
                return [
                    _normalize_vector([float(v) for v in emb.values])
                    for emb in embeddings
                ]

            def _mock_batch() -> list[list[float]]:
                return [_mock_embed_text(item) for item in uncached]

            computed = self._run_with_retry(_live_batch, _mock_batch, "embed_texts")
            for clean, vec in zip(uncached, computed, strict=True):
                results[clean] = vec
                self._cache_put((mock_mode, model_name, clean), vec)

        return [list(results[clean]) for clean in normalized_inputs]

    def embed_text(self, text: str) -> list[float]:
        """Return an L2-normalized embedding vector for text (cached)."""
        return self.embed_texts([text])[0]

    def generate_questions(
        self,
        private_attrs: dict[str, Any],
        category: str,
    ) -> list[str]:
        """Generate exactly 3 ownership verification questions without leaking answers."""

        def _live_call() -> list[str]:
            from google.genai import types

            client = self._get_client()
            prompt = (
                "Generate exactly 3 short verification questions to test whether a claimant "
                f"truly owns this {category} item based on the recorded private attributes. "
                "NEVER reveal, hint at, or leak any answer values in the questions.\n\n"
                f"Private attributes JSON: {json.dumps(private_attrs, ensure_ascii=False)}"
            )
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_QuestionsSchema,
                    temperature=0.2,
                ),
            )
            if not response.text:
                raise ValueError("Empty JSON response from Gemini generate_questions.")
            parsed = json.loads(response.text)
            questions = [str(q).strip() for q in parsed.get("questions", []) if str(q).strip()]
            if len(questions) != 3:
                return _mock_generate_questions(private_attrs, category)
            return questions

        return self._run_with_retry(
            _live_call,
            lambda: _mock_generate_questions(private_attrs, category),
            "generate_questions",
        )

    def grade_answers(
        self,
        questions: list[str],
        answers: list[str],
        private_attrs: dict[str, Any],
    ) -> dict[str, Any]:
        """Grade 3 claimant answers strictly and fairly against private attributes."""

        def _live_call() -> dict[str, Any]:
            from google.genai import types

            client = self._get_client()
            qa_pairs = [
                {"question": q, "answer": a}
                for q, a in zip(questions, answers, strict=False)
            ]
            prompt = (
                "You are a strict, fair campus security officer grading ownership verification. "
                "Score each answer from 0.0 to 1.0 against the ground-truth private attributes "
                "with a brief reason, then set `total` to the arithmetic mean.\n\n"
                f"Private attributes: {json.dumps(private_attrs, ensure_ascii=False)}\n"
                f"Q&A: {json.dumps(qa_pairs, ensure_ascii=False)}"
            )
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_GradingSchema,
                    temperature=0.0,
                ),
            )
            if not response.text:
                raise ValueError("Empty JSON response from Gemini grade_answers.")
            parsed = json.loads(response.text)
            per_q = parsed.get("per_question", [])
            if not per_q:
                return _mock_grade_answers(questions, answers, private_attrs)
            normalized_per_q = [
                {
                    "score": round(max(0.0, min(1.0, float(entry.get("score", 0.0)))), 3),
                    "reason": str(entry.get("reason") or "").strip(),
                }
                for entry in per_q
            ]
            mean_score = round(
                sum(entry["score"] for entry in normalized_per_q) / len(normalized_per_q),
                3,
            )
            return {
                "per_question": normalized_per_q,
                "total": mean_score,
                "reasoning": str(parsed.get("reasoning") or "").strip(),
            }

        return self._run_with_retry(
            _live_call,
            lambda: _mock_grade_answers(questions, answers, private_attrs),
            "grade_answers",
        )

    def explain_match(
        self,
        lost_summary: str,
        found_summary: str,
        scores: dict[str, float],
    ) -> str:
        """Generate a concise 1-sentence explanation citing strongest match factors."""

        def _live_call() -> str:
            from google.genai import types

            client = self._get_client()
            prompt = (
                "Write exactly one concise sentence explaining why these lost and found campus "
                "items likely match, citing the strongest scoring factors.\n\n"
                f"Lost item: {lost_summary}\n"
                f"Found item: {found_summary}\n"
                f"Scores: {json.dumps(scores)}"
            )
            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.2),
            )
            text = (response.text or "").strip()
            return text or _mock_explain_match(lost_summary, found_summary, scores)

        return self._run_with_retry(
            _live_call,
            lambda: _mock_explain_match(lost_summary, found_summary, scores),
            "explain_match",
        )


gemini_service = GeminiService()
