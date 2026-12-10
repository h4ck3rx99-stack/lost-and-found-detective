# Handoff Notes

## Agent 0 — Foundation & Contract

### Files Created / Updated
- `app/__init__.py`, `app/services/__init__.py`, `app/agents/__init__.py`, `app/routes/__init__.py`, `tests/__init__.py`
- `app/config.py`: `Settings` (`BaseSettings`) with `GEMINI_API_KEY`, `GEMINI_MODEL` (`gemini-3.8-flash`), `GEMINI_EMBED_MODEL` (`gemini-embedding-001`), `DATABASE_URL` (`sqlite:///data/app.db`), `MEDIA_DIR` (`data/media`), matching/verification thresholds, and automatic `MOCK_MODE` resolution (auto-`True` when `GEMINI_API_KEY` is blank, or overridable via `MOCK_MODE=true`).
- `app/db.py`: SQLAlchemy 2.x `engine`, `SessionLocal`, `Base`, `get_db()`, and `init_db()` (auto-creates `data/`, `MEDIA_DIR/private`, `MEDIA_DIR/public`, and all tables).
- `app/models.py`: SQLAlchemy 2.x `Mapped[...]` models for `Item`, `Match` (unique on `lost_item_id`, `found_item_id`), `Claim`, `Notification`, and `AgentEvent` with indexes on `Item.type`, `Item.status`, `Item.category`, `Item.reporter_contact`, etc.
- `app/schemas.py`: Pydantic v2 schemas (`ItemPublic`, `MatchOut`, `ItemReportResponse`, `ClaimCreateIn/Out`, `ClaimAnswersIn/Out`, `HandoffOut`, `NotificationOut`, `HandoffVerifyIn/Out`, `AgentEventOut`, `StatsOut`, `LocationOut`, `HealthOut`, `ErrorOut`, `OkOut`).
- `app/main.py`: FastAPI entrypoint with CORS, lifespan calling `init_db()`, static mounts for `/static` and `/media/public`, `GET /health`, `GET /` serving `static/index.html`, and all 7 routers mounted.
- `app/routes/{locations,items,claims,notifications,handoff,events,stats}.py`: endpoint signatures returning `501 Not Implemented` placeholders ready for Agents A and B.
- `docs/CONTRACT.md`: complete API & inter-agent interface contract.
- `requirements.txt`, `.gitignore`, `.env.example`, `static/index.html`.

### Decisions for Agents A–D
1. **Image Paths & Public URLs**: `Item.image_path` stores the private file path (`data/media/private/<uuid>.jpg`), while `Item.public_image_path` stores the public filename or path (`<uuid>.jpg` or `data/media/public/<uuid>.jpg`). `ItemPublic` derives `public_image_url = "/media/public/<filename>"` via a model validator and **never** includes `private_attrs`, `image_path`, `reporter_contact`, or embeddings.
2. **Gemini Model Defaults**: Verified against live `google-genai` v1.15.0 and Gemini API model list: `gemini-3.8-flash` and `gemini-embedding-001`.
3. **Config Caching in Tests**: `app.config.get_settings()` uses `@lru_cache(maxsize=1)`. If tests mutate environment variables at runtime, call `get_settings.cache_clear()` or monkeypatch `app.config.settings` attributes directly.
4. **Endpoints in `claims.py`**: Added `GET /api/claims/{claim_id}/image` alongside `POST /api/claims` and `POST /api/claims/{claim_id}/answers` per the privacy rule in `AGENTS.md`.
