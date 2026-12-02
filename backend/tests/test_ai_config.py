"""Choosing the LLM provider and models on the admin page."""

import json

import httpx
import pytest

from app.agents.llm import AIConfig, AnthropicLLM, LLMError, OllamaLLM, OpenAICompatibleLLM, build_llm
from app.agents.schemas import TopicList
from app.models import Setting
from app.services import ai_config
from tests.test_admin import ADMIN, MEERA, RAO

API = "/api/v1/admin/ai"


TOPICS = '{"topics": [{"title": "Pointers", "summary": "Addresses, dereferencing and pointer maths."}]}'


@pytest.fixture(autouse=True)
def no_env_keys(monkeypatch):
    """Keys in the developer's shell must not leak into these tests."""
    from app.core.config import get_settings

    for k in ("openai_api_key", "anthropic_api_key", "gemini_api_key"):
        monkeypatch.setattr(get_settings(), k, "")


@pytest.fixture
def admin(as_user):
    return as_user(*ADMIN)


def body(**over):
    return {"provider": "openai", "base_url": "", "text_model": "gpt-5", "vision_model": "gpt-5",
            "embed_model": "text-embedding-3-small", "api_key": "sk-test-abcd1234", **over}


# ------------------------------------------------------------------ access


@pytest.mark.parametrize("method,path", [("get", ""), ("put", ""), ("post", "/models"), ("post", "/test")])
def test_ai_settings_are_admin_only(as_user, client, method, path):
    kw = {} if method == "get" else {"json": body()}
    assert getattr(client, method)(API + path, **kw).status_code == 401
    assert getattr(as_user(*RAO), method)(API + path, **kw).status_code == 403
    assert getattr(as_user(*MEERA), method)(API + path, **kw).status_code == 403


# ------------------------------------------------------------------ saving


def test_defaults_come_from_the_environment(admin):
    v = admin.get(API).json()
    assert v["configured"] is False
    assert {p["id"] for p in v["providers"]} == {"ollama", "openai_compatible", "openai", "anthropic", "gemini"}
    assert next(p for p in v["providers"] if p["id"] == "anthropic")["hosted"] is True


def test_saving_a_hosted_provider_keeps_the_key_secret(admin, db):
    r = admin.put(API, json=body())
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["provider"] == "openai" and v["text_model"] == "gpt-5" and v["configured"] is True
    assert v["keys"]["openai"] == {"set": True, "source": "saved", "hint": "1234", "unreadable": False}
    assert "sk-test" not in r.text and "sk-test" not in admin.get(API).text
    stored = db.get(Setting, "ai").value
    assert "sk-test" not in json.dumps(stored)  # encrypted at rest

    cfg = ai_config.config_for(db)
    assert cfg.api_key == "sk-test-abcd1234" and cfg.base_url == "https://api.openai.com/v1"
    assert isinstance(build_llm(cfg), OpenAICompatibleLLM)


def test_key_is_kept_when_omitted_and_removed_when_blank(admin, db):
    admin.put(API, json=body())
    assert admin.put(API, json=body(text_model="gpt-5-mini", api_key=None)).status_code == 200
    assert ai_config.config_for(db).api_key == "sk-test-abcd1234"
    r = admin.put(API, json=body(api_key=""))
    assert r.status_code == 400 and "needs an API key" in r.json()["detail"]


def test_self_hosted_needs_a_url_but_no_key(admin, db):
    r = admin.put(API, json=body(provider="openai_compatible", base_url="", api_key=None))
    assert r.status_code == 400 and "URL" in r.json()["detail"]
    r = admin.put(API, json=body(provider="openai_compatible", base_url="http://gpu-box:8000/v1", api_key=None,
                                 text_model="qwen3-32b"))
    assert r.status_code == 200
    cfg = ai_config.config_for(db)
    assert cfg.base_url == "http://gpu-box:8000/v1" and cfg.api_key == ""


def test_anthropic_has_no_embedding_model(admin, db):
    admin.put(API, json=body(provider="anthropic", text_model="claude-opus-5-5", vision_model="",
                             embed_model="anything", api_key="sk-ant-xyz9"))
    cfg = ai_config.config_for(db)
    assert cfg.embed_model == "" and cfg.vision_model == "claude-opus-5-5"
    assert isinstance(build_llm(cfg), AnthropicLLM)


def test_change_is_audited(admin, db):
    from app.models import LogEntry

    admin.put(API, json=body())
    msgs = [m.message for m in db.query(LogEntry).filter(LogEntry.logger == "audit")]
    assert any("AI model set to OpenAI · gpt-5 (API key changed)" in m for m in msgs)
    assert not any("sk-test" in m for m in msgs)


def test_unknown_provider_is_rejected(admin):
    assert admin.put(API, json=body(provider="skynet")).status_code == 422


def test_listing_models_without_a_key_explains(admin):
    r = admin.post(f"{API}/models", json={"provider": "anthropic"})
    assert r.status_code == 400 and "API key" in r.json()["detail"]


def test_listing_models_from_a_self_hosted_server(admin, monkeypatch):
    monkeypatch.setattr(OpenAICompatibleLLM, "list_models", lambda self: ["llama-3.3-70b", "qwen3-32b"])
    r = admin.post(f"{API}/models", json={"provider": "openai_compatible", "base_url": "http://gpu-box:8000/v1"})
    assert r.status_code == 200 and r.json() == {"models": ["llama-3.3-70b", "qwen3-32b"]}


def test_listing_models_reports_provider_errors(admin, monkeypatch):
    def boom(self):
        raise LLMError("Could not list models (401): bad key")

    monkeypatch.setattr(OpenAICompatibleLLM, "list_models", boom)
    r = admin.post(f"{API}/models", json={"provider": "openai", "api_key": "wrong"})
    assert r.status_code == 502 and "401" in r.json()["detail"]


# ------------------------------------------------------------------ OpenAI-compatible provider


def compat(handler, **over) -> OpenAICompatibleLLM:
    cfg = AIConfig(provider="openai", base_url="http://llm.test/v1", llm_model="gpt-5", vision_model="gpt-5",
                   embed_model="text-embedding-3-small", api_key="k", llm_retries=0, **over)
    llm = OpenAICompatibleLLM(cfg)
    llm.http = httpx.Client(base_url=cfg.base_url, headers={"Authorization": "Bearer k"},
                            transport=httpx.MockTransport(handler))
    return llm


def reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                     "usage": {"prompt_tokens": 5, "completion_tokens": 7}})


def test_openai_request_uses_a_json_schema():
    seen = []

    def handler(request):
        seen.append((request.url.path, request.headers["authorization"], json.loads(request.content)))
        return reply(TOPICS)

    compat(handler).structured("sys", "user", TopicList)
    path, auth, sent = seen[0]
    assert path == "/v1/chat/completions" and auth == "Bearer k"
    assert sent["model"] == "gpt-5" and sent["response_format"]["type"] == "json_schema"
    assert sent["response_format"]["json_schema"]["schema"]["title"] == "TopicList"


def test_openai_falls_back_to_json_mode_when_the_schema_is_refused():
    sent = []

    def handler(request):
        b = json.loads(request.content)
        sent.append(b)
        if b["response_format"]["type"] == "json_schema":
            return httpx.Response(400, json={"error": {"message": "temperature not supported"}})
        return reply(TOPICS)

    out = compat(handler).structured("sys", "user", TopicList)
    assert out.topics[0].title == "Pointers"
    assert "temperature" not in sent[1] and sent[1]["response_format"] == {"type": "json_object"}
    assert "JSON schema" in sent[1]["messages"][0]["content"]


def test_openai_embeddings_and_health():
    def handler(request):
        if request.url.path.endswith("/embeddings"):
            data = [{"index": 1, "embedding": [0.2]}, {"index": 0, "embedding": [0.1]}]
            return httpx.Response(200, json={"data": data})
        return httpx.Response(200, json={"data": [{"id": "gpt-5"}, {"id": "text-embedding-3-small"}]})

    llm = compat(handler)
    assert llm.embed(["a", "b"]) == [[0.1], [0.2]]
    h = llm.health()
    assert h["ok"] is True and h["embed_model"]["available"] is True


def test_gemini_model_names_drop_their_prefix():
    llm = compat(lambda r: httpx.Response(200, json={"data": [{"id": "models/gemini-2.5-pro"}]}))
    assert llm.list_models() == ["gemini-2.5-pro"]


# ------------------------------------------------------------------ Anthropic provider


def claude(**over) -> AnthropicLLM:
    return AnthropicLLM(AIConfig(provider="anthropic", base_url="https://api.anthropic.com",
                                 llm_model="claude-opus-5-5", vision_model="claude-opus-5-5", embed_model="",
                                 api_key="sk-ant-test", **over))


def test_claude_gets_system_prompt_effort_and_schema(monkeypatch):
    llm, seen = claude(), {}

    def fake(model, system, messages, *, effort, schema):
        seen.update(model=model, system=system, messages=messages, effort=effort, schema=schema)
        return TOPICS

    monkeypatch.setattr(llm, "_request", fake)
    llm.structured("be precise", "the syllabus", TopicList, think="high")
    assert seen["model"] == "claude-opus-5-5" and seen["system"] == "be precise" and seen["effort"] == "high"
    assert seen["messages"] == [{"role": "user", "content": "the syllabus"}]
    assert seen["schema"]["title"] == "TopicList"


def test_claude_retries_without_format_when_rejected(monkeypatch):
    import anthropic

    llm, calls = claude(), []

    def fake(model, system, messages, *, effort, schema):
        calls.append((effort, schema is not None, system))
        if schema is not None:
            raise anthropic.BadRequestError("unsupported schema", response=httpx.Response(
                400, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")), body=None)
        return TOPICS

    monkeypatch.setattr(llm, "_request", fake)
    assert llm.structured("sys", "u", TopicList).topics[0].title == "Pointers"
    assert calls[1][0] is None and calls[1][1] is False and "JSON schema" in calls[1][2]


def test_claude_has_no_embeddings():
    from app.agents.llm import EmbeddingUnavailable

    with pytest.raises(EmbeddingUnavailable):
        claude().embed(["x"])


def test_ollama_still_builds_from_a_config():
    cfg = AIConfig(provider="ollama", base_url="http://ollama.test", llm_model="m", vision_model="v", embed_model="e")
    llm = build_llm(cfg)
    assert isinstance(llm, OllamaLLM) and llm.s.ollama_url == "http://ollama.test"
