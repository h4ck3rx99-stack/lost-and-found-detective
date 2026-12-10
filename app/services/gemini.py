"""Gemini AI service wrapper with deterministic offline MOCK MODE fallback.

Configured models (via `app.config.settings` / environment variables):
- `GEMINI_MODEL` (default: ``gemini-3.8-flash``): Multimodal vision + structured JSON
  attribute extraction, verification question generation, answer grading, and match
  explanation generation.
- `GEMINI_EMBED_MODEL` (default: ``gemini-embedding-001``): Vector embedding generation
  for item text summaries and visual captions.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any, TypeVar

from app.config import settings
from app.services.ai_schemas import (
    ALLOWED_CATEGORIES,
    GradingSchema,
    IntakeExtractionSchema,
    QuestionsSchema,
    detect_image_mime_type,
    normalize_extracted_payload,
)
from app.services.mock_ai import (
    mock_embed_text,
    mock_explain_match,
    mock_extract_attributes,
    mock_generate_questions,
    mock_grade_answers,
    normalize_vector,
)
from app.services.structured_logging import get_structured_logger
from app.services.text_safety import redact_sensitive_text, sanitize_plain_text

T = TypeVar("T")

EMBEDDING_CACHE_MAX_SIZE = 1024
GEMINI_TIMEOUT_MS = 20_000
MAX_RETRIES = 3

logger = get_structured_logger(__name__, default_agent="GeminiService")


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
            except Exception as exc:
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
                        mime_type=detect_image_mime_type(image_bytes),
                    ),
                ]

            response = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=IntakeExtractionSchema,
                    temperature=0.1,
                ),
            )
            if not response.text:
                raise ValueError("Empty JSON response from Gemini extract_attributes.")
            parsed = json.loads(response.text)
            return normalize_extracted_payload(parsed, title)

        return self._run_with_retry(
            _live_call,
            lambda: mock_extract_attributes(image_bytes, title, description),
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
            sanitize_plain_text(t, max_len=4000) or "campus lost and found item" for t in texts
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
                return [normalize_vector([float(v) for v in emb.values]) for emb in embeddings]

            def _mock_batch() -> list[list[float]]:
                return [mock_embed_text(item) for item in uncached]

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
                    response_schema=QuestionsSchema,
                    temperature=0.2,
                ),
            )
            if not response.text:
                raise ValueError("Empty JSON response from Gemini generate_questions.")
            parsed = json.loads(response.text)
            questions = [str(q).strip() for q in parsed.get("questions", []) if str(q).strip()]
            if len(questions) != 3:
                return mock_generate_questions(private_attrs, category)
            return questions

        return self._run_with_retry(
            _live_call,
            lambda: mock_generate_questions(private_attrs, category),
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
                {"question": q, "answer": a} for q, a in zip(questions, answers, strict=False)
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
                    response_schema=GradingSchema,
                    temperature=0.0,
                ),
            )
            if not response.text:
                raise ValueError("Empty JSON response from Gemini grade_answers.")
            parsed = json.loads(response.text)
            per_q = parsed.get("per_question", [])
            if not per_q:
                return mock_grade_answers(questions, answers, private_attrs)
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
            lambda: mock_grade_answers(questions, answers, private_attrs),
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
            return text or mock_explain_match(lost_summary, found_summary, scores)

        return self._run_with_retry(
            _live_call,
            lambda: mock_explain_match(lost_summary, found_summary, scores),
            "explain_match",
        )


gemini_service = GeminiService()
