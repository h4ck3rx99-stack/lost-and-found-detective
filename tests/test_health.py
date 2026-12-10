"""Tests for the /health endpoint and the honest Gemini status it reports."""

from __future__ import annotations

from typing import Any

import pytest

from app.services.gemini import GeminiService


def test_health_reports_mock_status_without_key(client: Any) -> None:
    """With no API key the service must say it is running in mock mode."""
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["mock_mode"] is True
    assert body["gemini_status"] == "mock"


def test_gemini_status_degrades_after_failed_live_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """A configured key whose calls fail must surface as "degraded", then recover to "live"."""
    service = GeminiService()
    monkeypatch.setattr(GeminiService, "is_mock_mode", staticmethod(lambda: False))
    monkeypatch.setattr("app.services.gemini.time.sleep", lambda _seconds: None)
    assert service.status() == "live"

    def failing_call() -> str:
        raise RuntimeError("429 RESOURCE_EXHAUSTED")

    assert service._run_with_retry(failing_call, lambda: "fallback", "probe") == "fallback"
    assert service.status() == "degraded"

    assert service._run_with_retry(lambda: "ok", lambda: "fallback", "probe") == "ok"
    assert service.status() == "live"
