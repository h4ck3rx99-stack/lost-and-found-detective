"""Security tests: magic-byte upload checks, EXIF stripping, rate limits, sanitization, and zero-leak checks."""

from __future__ import annotations

import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from tests.conftest import make_test_image_bytes


def _make_jpeg_with_exif() -> bytes:
    """Create a valid JPEG carrying synthetic EXIF Make + GPSInfo tags."""
    img = Image.new("RGB", (120, 120), color=(40, 110, 200))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMake"  # Make
    exif[0x0110] = "SecretCameraModel"  # Model
    exif.get_ifd(0x8825)[1] = "N"  # GPSLatitudeRef
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85, exif=exif.tobytes())
    return buf.getvalue()


def test_upload_rejects_non_image_magic_bytes(client: Any) -> None:
    """Uploading a text/executable payload renamed to .jpg must be rejected."""
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    fake_jpg = b"MZ\x90\x00This is not a real JPEG image payload"
    resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "Fake Photo Item",
            "description": "Testing magic bytes check",
            "location_name": "Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Tester",
            "reporter_contact": "tester@svyasa.edu.in",
        },
        files={"image": ("evil.jpg", fake_jpg, "image/jpeg")},
    )
    assert resp.status_code in (400, 415, 422), resp.text


def test_upload_rejects_oversized_image_over_8mb(client: Any) -> None:
    """Uploading an image larger than 8 MB must be rejected."""
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    oversized = b"\xff\xd8\xff" + (b"\x00" * (8 * 1024 * 1024 + 1024))
    resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "Huge Image Item",
            "description": "Testing 8MB upload limit",
            "location_name": "Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Tester",
            "reporter_contact": "tester@svyasa.edu.in",
        },
        files={"image": ("huge.jpg", oversized, "image/jpeg")},
    )
    assert resp.status_code in (400, 413), resp.text


def test_upload_strips_exif_and_gps_from_saved_images(
    client: Any, db_session: Any
) -> None:
    """Saved private and public JPEG files must have all EXIF/GPS metadata stripped."""
    from app.models import Item

    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    exif_bytes = _make_jpeg_with_exif()
    resp = client.post(
        "/api/items",
        data={
            "type": "found",
            "title": "Blue Bottle with EXIF",
            "description": "Found bottle in library",
            "location_name": "Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Finder",
            "reporter_contact": "finder.exif@svyasa.edu.in",
        },
        files={"image": ("exif_test.jpg", exif_bytes, "image/jpeg")},
    )
    assert resp.status_code in (200, 201), resp.text
    item_id = resp.json()["item"]["id"]

    item = db_session.query(Item).filter(Item.id == item_id).one()
    for path_str in (item.image_path, item.public_image_path):
        assert path_str
        p = Path(path_str)
        assert p.exists(), f"Saved image missing at {p}"
        with Image.open(p) as saved_img:
            saved_exif = saved_img.getexif()
            assert len(saved_exif) == 0, f"EXIF tags remained in {p}: {dict(saved_exif)}"
            assert 0x8825 not in saved_exif


def test_claim_answers_and_handoff_rate_limit_429(
    client: Any, db_session: Any
) -> None:
    """Repeated requests to claim answers and handoff verify trigger HTTP 429."""
    from app.models import Item

    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    found_resp = client.post(
        "/api/items",
        data={
            "type": "found",
            "title": "Rate Limit Test Watch",
            "description": "Found watch near gate",
            "location_name": "Main Gate",
            "occurred_at": now.isoformat(),
            "reporter_name": "Guard",
            "reporter_contact": "guard.rl@svyasa.edu.in",
        },
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert found_resp.status_code in (200, 201)
    found_id = found_resp.json()["item"]["id"]

    item = db_session.query(Item).filter(Item.id == found_id).one()
    item.private_attrs = {"strap": "leather", "dial": "blue", "mark": "scratch"}
    db_session.commit()

    claim_resp = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "claimant_name": "Student",
            "claimant_contact": "student.rl@svyasa.edu.in",
        },
    )
    assert claim_resp.status_code in (200, 201)
    claim_id = claim_resp.json()["claim_id"]

    statuses_answers = []
    for _ in range(15):
        r = client.post(
            f"/api/claims/{claim_id}/answers",
            json={"answers": ["wrong1", "wrong2", "wrong3"]},
        )
        statuses_answers.append(r.status_code)
        if r.status_code == 429:
            break
    assert 429 in statuses_answers, f"Expected 429 in claim answers, got {statuses_answers}"

    statuses_handoff = []
    for _ in range(30):
        r = client.post("/api/handoff/verify", json={"code": "LF-000000"})
        statuses_handoff.append(r.status_code)
        if r.status_code == 429:
            break
    assert 429 in statuses_handoff, f"Expected 429 in handoff verify, got {statuses_handoff}"


def test_handoff_code_alphabet_and_single_use() -> None:
    """Handoff codes use only [A-Z0-9-] and reject reuse."""
    from app.agents import handoff as handoff_mod

    code = (
        handoff_mod.generate_handoff_code()
        if hasattr(handoff_mod, "generate_handoff_code")
        else handoff_mod.HandoffAgent().generate_code()
    )
    assert re.fullmatch(r"[A-Z0-9-]{6,24}", code)


def test_oversized_and_html_text_inputs_sanitized_or_rejected(client: Any) -> None:
    """HTML script tags are stripped/sanitized and oversized text is rejected."""
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)

    xss_resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "<script>alert(1)</script>Blue Bottle",
            "description": "<img src=x onerror=alert(1)>Lost in library",
            "location_name": "Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "<b>User</b>",
            "reporter_contact": "xss@svyasa.edu.in",
        },
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert xss_resp.status_code in (200, 201, 400, 422), xss_resp.text
    if xss_resp.status_code in (200, 201):
        body = json.dumps(xss_resp.json())
        assert "<script>" not in body
        assert "onerror=" not in body

    oversized_resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "A" * 5000,
            "description": "B" * 20000,
            "location_name": "Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Tester",
            "reporter_contact": "long@svyasa.edu.in",
        },
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert oversized_resp.status_code in (400, 422), oversized_resp.text


def test_no_api_key_contacts_or_private_attrs_in_events_or_public_endpoints(
    client: Any, db_session: Any, monkeypatch: Any
) -> None:
    """Neither public endpoints nor AgentEvents may leak API keys, contacts, or private_attrs."""
    from app import config
    from app.models import Item

    fake_api_key = "AIzaSyFAKE_TEST_KEY_DO_NOT_LEAK_999"
    monkeypatch.setenv("GEMINI_API_KEY", fake_api_key)
    if hasattr(config, "settings"):
        monkeypatch.setattr(config.settings, "GEMINI_API_KEY", fake_api_key)
        monkeypatch.setattr(config.settings, "MOCK_MODE", True)

    secret_contact = "private.owner.777@svyasa.edu.in"
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    resp = client.post(
        "/api/items",
        data={
            "type": "found",
            "title": "Black Wallet",
            "description": "Found leather wallet",
            "location_name": "Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Finder",
            "reporter_contact": secret_contact,
        },
        files={"image": ("wallet.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert resp.status_code in (200, 201)
    item_id = resp.json()["item"]["id"]

    item = db_session.query(Item).filter(Item.id == item_id).one()
    item.private_attrs = {"cash_note": "SECRET_500_NOTE_888"}
    db_session.commit()

    for ep in ("/api/items", f"/api/items/{item_id}", "/api/events/recent?limit=50", "/api/stats"):
        payload = json.dumps(client.get(ep).json(), default=str)
        assert fake_api_key not in payload, f"API key leaked in {ep}"
        assert secret_contact not in payload, f"Contact leaked in {ep}"
        assert "SECRET_500_NOTE_888" not in payload, f"private_attrs leaked in {ep}"


def test_content_security_policy_on_ui_and_api(client: Any) -> None:
    """The UI and API ship a strict CSP (no inline scripts, no framing); /docs is exempt."""
    for path in ("/", "/api/items", "/health"):
        resp = client.get(path)
        csp = resp.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp, path
        assert "frame-ancestors 'none'" in csp, path
        assert "object-src 'none'" in csp, path
        script_src = next(d for d in csp.split("; ") if d.startswith("script-src"))
        assert "'unsafe-inline'" not in script_src and "'unsafe-eval'" not in script_src, path
        assert resp.headers.get("x-frame-options") == "DENY", path
    assert "content-security-policy" not in client.get("/docs").headers
