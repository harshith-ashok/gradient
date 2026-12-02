"""Which LLM provider and models the app uses, as chosen by an admin.

Stored in the `settings` table under "ai". Until an admin saves a choice, the environment's defaults
(LLM_PROVIDER, OLLAMA_URL, LLM_MODEL, ...) apply. API keys are encrypted at rest with a key derived
from JWT_SECRET and are never sent back to the browser; changing JWT_SECRET makes saved keys
unreadable, and the page then asks for them again.
"""

import base64
import hashlib
import logging

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.llm import AIConfig, LLMError, build_llm
from app.core.config import get_settings
from app.core.db import session_factory
from app.models import Setting, User
from app.services.ops import audit

log = logging.getLogger(__name__)
KEY = "ai"

# Everything the admin page needs to draw the form. `hosted` providers receive syllabus text and
# student content on their own servers; the page says so before they can be picked.
PROVIDERS: dict[str, dict] = {
    "ollama": {
        "label": "Ollama", "hosted": False, "url": "", "needs_url": True, "needs_key": False,
        "embeddings": True, "help": "Runs models on your own server.",
        "suggested": {"text": "gpt-oss:20b", "vision": "gemma4:e4b", "embed": "nomic-embed-text"},
    },
    "openai_compatible": {
        "label": "OpenAI-compatible server", "hosted": False, "url": "", "needs_url": True, "needs_key": False,
        "embeddings": True,
        "help": "A self-hosted vLLM, LM Studio, llama.cpp or LocalAI server. The URL usually ends in /v1.",
        "suggested": {"text": "", "vision": "", "embed": ""},
    },
    "openai": {
        "label": "OpenAI", "hosted": True, "url": "https://api.openai.com/v1", "needs_url": False, "needs_key": True,
        "embeddings": True, "help": "Hosted by OpenAI. Needs an API key from platform.openai.com.",
        "suggested": {"text": "gpt-5", "vision": "gpt-5", "embed": "text-embedding-3-small"},
    },
    "anthropic": {
        "label": "Anthropic (Claude)", "hosted": True, "url": "https://api.anthropic.com", "needs_url": False,
        "needs_key": True, "embeddings": False,
        "help": "Hosted by Anthropic. Needs an API key from platform.claude.com. Anthropic has no embedding "
                "model, so syllabus look-ups use keyword matching.",
        "suggested": {"text": "claude-opus-5-5", "vision": "claude-opus-5-5", "embed": ""},
    },
    "gemini": {
        "label": "Google Gemini", "hosted": True, "url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "needs_url": False, "needs_key": True, "embeddings": True,
        "help": "Hosted by Google. Needs an API key from aistudio.google.com.",
        "suggested": {"text": "gemini-2.5-pro", "vision": "gemini-2.5-flash", "embed": "text-embedding-004"},
    },
}


class AIConfigError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ------------------------------------------------------------------ key storage


def _fernet() -> Fernet:
    digest = hashlib.sha256(("ai-keys:" + get_settings().jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _encrypt(key: str) -> str:
    return _fernet().encrypt(key.encode()).decode()


def _decrypt(token: str) -> str | None:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def _env_key(provider: str) -> str:
    s = get_settings()
    return {"openai": s.openai_api_key, "anthropic": s.anthropic_api_key, "gemini": s.gemini_api_key}.get(provider, "")


# ------------------------------------------------------------------ reading


def _stored(db: Session) -> dict:
    row = db.get(Setting, KEY)
    return dict(row.value) if row and isinstance(row.value, dict) else {}


def _defaults() -> dict:
    s = get_settings()
    return {"provider": s.llm_provider, "base_url": s.ollama_url if s.llm_provider == "ollama" else "",
            "text_model": s.llm_model, "vision_model": s.vision_model, "embed_model": s.embed_model}


def _api_key(stored: dict, provider: str) -> tuple[str, str | None]:
    """(key, where it came from): a saved key wins over the environment."""
    token = (stored.get("keys") or {}).get(provider)
    if token:
        key = _decrypt(token)
        if key:
            return key, "saved"
    env = _env_key(provider)
    return (env, "environment") if env else ("", None)


def _config(provider: str, base_url: str, text: str, vision: str, embed: str, api_key: str) -> AIConfig:
    s = get_settings()
    meta = PROVIDERS.get(provider, {})
    return AIConfig(
        provider=provider, base_url=(base_url or meta.get("url") or "").rstrip("/"),
        llm_model=text, vision_model=vision or text, embed_model=embed if meta.get("embeddings", True) else "",
        api_key=api_key, llm_timeout_seconds=s.llm_timeout_seconds, llm_num_ctx=s.llm_num_ctx,
        llm_retries=s.llm_retries,
    )


def config_for(db: Session) -> AIConfig:
    stored = _stored(db)
    c = {**_defaults(), **{k: v for k, v in stored.items() if k != "keys"}}
    key, _ = _api_key(stored, c["provider"])
    return _config(c["provider"], c["base_url"], c["text_model"], c["vision_model"], c["embed_model"], key)


def effective_config() -> AIConfig:
    """The live config, read fresh for every model call so a change applies to the next job."""
    try:
        with session_factory()() as db:
            return config_for(db)
    except SQLAlchemyError:
        log.exception("could not read the AI settings, using the environment defaults")
        c = _defaults()
        return _config(c["provider"], c["base_url"], c["text_model"], c["vision_model"], c["embed_model"],
                       _env_key(c["provider"]))


def view(db: Session) -> dict:
    stored = _stored(db)
    c = {**_defaults(), **{k: v for k, v in stored.items() if k != "keys"}}
    keys = {}
    for p, meta in PROVIDERS.items():
        if not meta["needs_key"] and p != "openai_compatible":
            continue
        key, source = _api_key(stored, p)
        unreadable = bool((stored.get("keys") or {}).get(p)) and source != "saved"
        keys[p] = {"set": bool(key), "source": source, "hint": key[-4:] if key else None, "unreadable": unreadable}
    return {
        "provider": c["provider"], "base_url": c["base_url"], "text_model": c["text_model"],
        "vision_model": c["vision_model"], "embed_model": c["embed_model"],
        "configured": bool(stored), "keys": keys,
        "providers": [{"id": p, **meta} for p, meta in PROVIDERS.items()],
    }


# ------------------------------------------------------------------ writing


def _validate(provider: str, base_url: str, text_model: str) -> None:
    if provider not in PROVIDERS:
        raise AIConfigError(f"Unknown provider: {provider}")
    if PROVIDERS[provider]["needs_url"] and not base_url.strip().startswith(("http://", "https://")):
        raise AIConfigError("Enter the server URL, starting with http:// or https://.")
    if not text_model.strip():
        raise AIConfigError("Choose a text model.")


def update(db: Session, actor: User, *, provider: str, base_url: str, text_model: str, vision_model: str,
           embed_model: str, api_key: str | None) -> dict:
    """Save the choice. `api_key`: None keeps the saved key, "" removes it, anything else replaces it."""
    _validate(provider, base_url, text_model)
    stored = _stored(db)
    keys = dict(stored.get("keys") or {})
    if api_key is not None:
        if api_key.strip():
            keys[provider] = _encrypt(api_key.strip())
        else:
            keys.pop(provider, None)
    meta = PROVIDERS[provider]
    if meta["needs_key"] and not _api_key({"keys": keys}, provider)[0]:
        raise AIConfigError(f"{meta['label']} needs an API key.")
    value = {
        "provider": provider, "base_url": base_url.strip() if meta["needs_url"] else "",
        "text_model": text_model.strip(), "vision_model": vision_model.strip(),
        "embed_model": embed_model.strip() if meta["embeddings"] else "", "keys": keys,
    }
    row = db.get(Setting, KEY)
    if row is None:
        db.add(Setting(key=KEY, value=value))
    else:
        row.value = value
    db.commit()
    audit(db, actor, f"AI model set to {meta['label']} · {value['text_model']}"
                     + (" (API key changed)" if api_key is not None else ""))
    return view(db)


# ------------------------------------------------------------------ trying a provider before saving


def _candidate(db: Session, provider: str, base_url: str, api_key: str | None, text_model: str = "",
               vision_model: str = "", embed_model: str = "") -> AIConfig:
    if provider not in PROVIDERS:
        raise AIConfigError(f"Unknown provider: {provider}")
    key = api_key.strip() if api_key else _api_key(_stored(db), provider)[0]
    if PROVIDERS[provider]["needs_key"] and not key:
        raise AIConfigError(f"{PROVIDERS[provider]['label']} needs an API key.")
    if PROVIDERS[provider]["needs_url"] and not base_url.strip():
        raise AIConfigError("Enter the server URL first.")
    return _config(provider, base_url, text_model, vision_model, embed_model, key)


def list_models(db: Session, provider: str, base_url: str, api_key: str | None) -> list[str]:
    try:
        return build_llm(_candidate(db, provider, base_url, api_key)).list_models()
    except AIConfigError:
        raise
    except LLMError as e:
        raise AIConfigError(str(e), 502) from e
    except Exception as e:  # noqa: BLE001 - network, auth, unexpected payloads
        raise AIConfigError(f"Could not list models: {str(e)[:200]}", 502) from e


def test(db: Session, provider: str, base_url: str, api_key: str | None, text_model: str, vision_model: str,
         embed_model: str) -> dict:
    """Health of a candidate config (reachable, and are the chosen models offered)."""
    _validate(provider, base_url, text_model)
    return build_llm(_candidate(db, provider, base_url, api_key, text_model, vision_model, embed_model)).health()
