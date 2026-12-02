"""Model access. One interface, several providers: Ollama, any OpenAI-compatible server (self-hosted
vLLM / LM Studio / llama.cpp, or hosted OpenAI and Google Gemini), Anthropic Claude, and a
deterministic fake (tests/CI). Which one runs is chosen on the admin "AI model" page.

Every structured call is validated against a Pydantic model. If the model returns invalid JSON or
the wrong shape, it is shown its error once and asked to correct it; after that we give up and let
the job record the failure instead of storing guesses.
"""

import base64
import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


OCR_PROMPT = (
    "Transcribe all the text on this page exactly as written, in reading order. "
    "Keep headings, numbering and bullet points. Do not summarise, translate or add "
    "commentary. If a word is unreadable write [illegible]. Output only the text."
)


class LLMError(Exception):
    """The model could not produce a usable answer (network, timeout, or invalid output)."""


class EmbeddingUnavailable(LLMError):
    """No embedding model is installed/reachable. Callers fall back to no retrieval."""


@dataclass
class AIConfig:
    """Everything a provider needs. Attribute names match `Settings`, so either can be passed."""

    provider: str
    base_url: str
    llm_model: str
    vision_model: str
    embed_model: str
    api_key: str = ""
    llm_timeout_seconds: int = 600
    llm_num_ctx: int = 16384
    llm_retries: int = 2

    @property
    def ollama_url(self) -> str:
        return self.base_url


def _available(name: str, names: set[str]) -> bool:
    return bool(name) and (name in names or f"{name}:latest" in names)


class LLM(ABC):
    last_usage: dict = {}

    def list_models(self) -> list[str]:
        """Model names the provider offers, for the admin page's pickers."""
        return []

    def _trace(self, schema: str, attempt: int, started: float, outcome: str) -> None:
        """One log line per model call: what it was for, how long it took, tokens in and out."""
        ms = round((time.perf_counter() - started) * 1000)
        info = {"schema": schema, "attempt": attempt + 1, "outcome": outcome, "ms": ms, **self.last_usage}
        log.info("llm call %s %s in %dms", schema, outcome, ms, extra={"llm": info})

    @abstractmethod
    def _chat(self, messages: list[dict], schema: dict | None, think: str, temperature: float) -> str: ...

    @abstractmethod
    def ocr(self, image_png: bytes) -> str:
        """Transcribe a page image (printed or handwritten) to plain text."""

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    def health(self) -> dict: ...

    def structured(self, system: str, user: str, schema: type[T], *, think: str = "low",
                   temperature: float = 0.2) -> T:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        json_schema = schema.model_json_schema()
        last_error = ""
        for attempt in range(2):  # the original try plus one repair
            started = time.perf_counter()
            self.last_usage = {}
            try:
                raw = self._chat(messages, json_schema, think, temperature)
            except LLMError:
                self._trace(schema.__name__, attempt, started, "unreachable")
                raise
            try:
                out = schema.model_validate(json.loads(raw))
                self._trace(schema.__name__, attempt, started, "ok")
                return out
            except (json.JSONDecodeError, ValidationError) as e:
                self._trace(schema.__name__, attempt, started, "invalid")
                last_error = str(e)[:600]
                log.warning("invalid model output (attempt %d): %s", attempt + 1, last_error)
                messages = [
                    *messages,
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": "That JSON was invalid: "
                     f"{last_error}\nReturn only corrected JSON that matches the schema."},
                ]
        raise LLMError(f"The model returned invalid output twice: {last_error}")


class OllamaLLM(LLM):
    def __init__(self, cfg: "AIConfig | None" = None) -> None:
        s = cfg or get_settings()
        self.s = s
        self.http = httpx.Client(
            base_url=s.ollama_url.rstrip("/"),
            timeout=httpx.Timeout(s.llm_timeout_seconds, connect=10),
        )

    def _post(self, path: str, body: dict) -> dict:
        last: Exception | None = None
        for attempt in range(self.s.llm_retries + 1):
            try:
                r = self.http.post(path, json=body)
                if r.status_code >= 500:
                    raise httpx.HTTPStatusError(r.text[:200], request=r.request, response=r)
                if r.status_code >= 400:
                    raise LLMError(f"Ollama rejected the request ({r.status_code}): {r.text[:300]}")
                return r.json()
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                last = e
                log.warning("ollama %s failed (attempt %d): %s", path, attempt + 1, e)
                time.sleep(min(2 ** attempt, 8))
        raise LLMError(f"Could not reach the model server: {last}")

    def _chat(self, messages, schema, think, temperature) -> str:
        body: dict[str, Any] = {
            "model": self.s.llm_model, "messages": messages, "stream": False,
            # gpt-oss only takes a level; other thinking models (gemma, qwen) take a switch, and any
            # level turns thinking on, so routine "low" calls switch it off.
            "think": think if "gpt-oss" in self.s.llm_model else think not in ("low", False),
            "options": {"temperature": temperature, "num_ctx": self.s.llm_num_ctx},
        }
        if schema:
            body["format"] = schema
        res = self._post("/api/chat", body)
        self.last_usage = {"prompt_tokens": res.get("prompt_eval_count"), "output_tokens": res.get("eval_count")}
        return res["message"]["content"]

    def ocr(self, image_png: bytes) -> str:
        body = {
            "model": self.s.vision_model, "stream": False, "think": False,
            "options": {"temperature": 0, "num_ctx": self.s.llm_num_ctx},
            "messages": [{
                "role": "user",
                "content": OCR_PROMPT,
                "images": [base64.b64encode(image_png).decode()],
            }],
        }
        return self._post("/api/chat", body)["message"]["content"].strip()

    def embed(self, texts: list[str]) -> list[list[float]]:
        try:
            r = self.http.post("/api/embed", json={"model": self.s.embed_model, "input": texts})
        except httpx.TransportError as e:
            raise LLMError(f"Could not reach the model server: {e}") from e
        if r.status_code == 404:
            raise EmbeddingUnavailable(f"Embedding model '{self.s.embed_model}' is not installed")
        if r.status_code >= 400:
            raise LLMError(f"Embedding request failed ({r.status_code}): {r.text[:200]}")
        return r.json()["embeddings"]

    def list_models(self) -> list[str]:
        return sorted(m["name"] for m in self.http.get("/api/tags", timeout=10).json()["models"])

    def health(self) -> dict:
        try:
            names = set(self.list_models())
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "provider": "ollama", "url": self.s.ollama_url, "error": str(e)[:200]}

        def has(name: str) -> bool:
            return _available(name, names)

        return {
            "ok": has(self.s.llm_model), "provider": "ollama", "url": self.s.ollama_url,
            "text_model": {"name": self.s.llm_model, "available": has(self.s.llm_model)},
            "vision_model": {"name": self.s.vision_model, "available": has(self.s.vision_model)},
            "embed_model": {"name": self.s.embed_model, "available": has(self.s.embed_model)},
        }


class OpenAICompatibleLLM(LLM):
    """The OpenAI chat-completions API: OpenAI itself, Google Gemini's OpenAI endpoint, and
    self-hosted servers (vLLM, LM Studio, llama.cpp, LocalAI) that speak the same protocol."""

    def __init__(self, cfg: AIConfig) -> None:
        self.s = cfg
        headers = {"Authorization": f"Bearer {cfg.api_key}"} if cfg.api_key else {}
        self.http = httpx.Client(base_url=cfg.base_url.rstrip("/"), headers=headers,
                                 timeout=httpx.Timeout(cfg.llm_timeout_seconds, connect=10))

    def _post(self, path: str, body: dict) -> httpx.Response:
        last: Exception | None = None
        for attempt in range(self.s.llm_retries + 1):
            try:
                r = self.http.post(path, json=body)
                if r.status_code == 429 or r.status_code >= 500:
                    raise httpx.HTTPStatusError(r.text[:200], request=r.request, response=r)
                return r
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                last = e
                log.warning("%s %s failed (attempt %d): %s", self.s.provider, path, attempt + 1, e)
                time.sleep(min(2 ** attempt, 8))
        raise LLMError(f"Could not reach the model provider: {last}")

    def _effort(self, think: str | bool) -> str:
        """Reasoning depth. Self-hosted servers (Ollama, vLLM) take "none", which switches a thinking
        model's hidden reasoning off entirely: most of the output tokens and time on routine calls.
        Hosted APIs differ on "none", so they get "low"."""
        if think in ("low", False):
            return "none" if self.s.provider == "openai_compatible" else "low"
        return "high" if think == "high" else "medium"

    def _complete(self, body: dict) -> str:
        return self._read(self._post("/chat/completions", body))

    def _read(self, r: httpx.Response) -> str:
        if r.status_code >= 400:
            raise LLMError(f"The model provider rejected the request ({r.status_code}): {r.text[:300]}")
        res = r.json()
        usage = res.get("usage") or {}
        self.last_usage = {"prompt_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens")}
        return res["choices"][0]["message"].get("content") or ""

    def _chat(self, messages, schema, think, temperature) -> str:
        body: dict[str, Any] = {"model": self.s.llm_model, "messages": messages, "temperature": temperature,
                                "reasoning_effort": self._effort(think)}
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": (schema.get("title") or "response")[:64], "schema": schema, "strict": False}}
        r = self._post("/chat/completions", body)
        if r.status_code == 400:
            # Some models refuse a custom temperature (reasoning models) or parts of a JSON schema.
            # Retry the plain way: default sampling, JSON mode, and the schema spelled out in the prompt.
            log.info("%s rejected the structured request, retrying in JSON mode: %s", self.s.provider, r.text[:200])
            body.pop("temperature", None)
            body.pop("reasoning_effort", None)  # non-reasoning models reject it
            if schema:
                body["response_format"] = {"type": "json_object"}
                body["messages"] = _with_schema_hint(messages, schema)
            return self._complete(body)
        return self._read(r)

    def ocr(self, image_png: bytes) -> str:
        url = "data:image/png;base64," + base64.b64encode(image_png).decode()
        body = {"model": self.s.vision_model, "messages": [{"role": "user", "content": [
            {"type": "text", "text": OCR_PROMPT}, {"type": "image_url", "image_url": {"url": url}}]}]}
        return self._complete(body).strip()

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.s.embed_model:
            raise EmbeddingUnavailable("No embedding model is configured")
        r = self._post("/embeddings", {"model": self.s.embed_model, "input": texts})
        if r.status_code in (400, 404):
            raise EmbeddingUnavailable(f"Embedding model '{self.s.embed_model}' is not available: {r.text[:200]}")
        if r.status_code >= 400:
            raise LLMError(f"Embedding request failed ({r.status_code}): {r.text[:200]}")
        data = sorted(r.json()["data"], key=lambda d: d.get("index", 0))
        return [d["embedding"] for d in data]

    def list_models(self) -> list[str]:
        r = self.http.get("/models", timeout=15)
        if r.status_code >= 400:
            raise LLMError(f"Could not list models ({r.status_code}): {r.text[:200]}")
        return sorted(m["id"].removeprefix("models/") for m in r.json().get("data", []))

    def health(self) -> dict:
        base = {"provider": self.s.provider, "url": self.s.base_url}
        try:
            names = set(self.list_models())
        except Exception as e:  # noqa: BLE001
            return {"ok": False, **base, "error": str(e)[:200]}
        fields = (("text_model", "llm_model"), ("vision_model", "vision_model"), ("embed_model", "embed_model"))
        status = {k: {"name": getattr(self.s, f), "available": _available(getattr(self.s, f), names)}
                  for k, f in fields}
        if not self.s.embed_model:
            status.pop("embed_model")
        return {"ok": status["text_model"]["available"], **base, **status}


# Claude models that accept the server-side refusal fallback (it re-runs a declined request on a
# fallback model inside the same call).
_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
_EFFORT = {"low": "low", "medium": "medium", "high": "high", True: "medium", False: "low"}


class AnthropicLLM(LLM):
    """Claude through the official Anthropic SDK. Anthropic has no embedding API, so retrieval
    falls back to keyword matching (the same path as Ollama without an embedding model)."""

    def __init__(self, cfg: AIConfig) -> None:
        import anthropic

        self.s = cfg
        self.anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=cfg.api_key or None, timeout=float(cfg.llm_timeout_seconds),
                                          max_retries=cfg.llm_retries)

    def _request(self, model: str, system: str, messages: list[dict], *, effort: str | None,
                 schema: dict | None) -> str:
        """One streamed request (long outputs would otherwise hit HTTP timeouts)."""
        kwargs: dict[str, Any] = {"model": model, "max_tokens": 64000, "messages": messages}
        if system:
            kwargs["system"] = system
        output_config: dict[str, Any] = {}
        if effort:
            output_config["effort"] = effort
        if schema:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        if output_config:
            kwargs["output_config"] = output_config
        if model in _FALLBACK_MODELS:
            stream = self.client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"],
                                                      fallbacks="default", **kwargs)
        else:
            stream = self.client.messages.stream(**kwargs)
        with stream as s:
            msg = s.get_final_message()
        self.last_usage = {"prompt_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens}
        if msg.stop_reason == "refusal":
            raise LLMError("Claude declined this request.")
        return "".join(b.text for b in msg.content if b.type == "text")

    def _call(self, model: str, system: str, messages: list[dict], *, effort: str | None, schema: dict | None) -> str:
        a = self.anthropic
        try:
            try:
                return self._request(model, system, messages, effort=effort, schema=schema)
            except a.BadRequestError as e:
                # An older model may not take `effort`, or the schema may use a feature structured
                # outputs does not support. Retry plainly with the schema spelled out in the prompt.
                log.info("anthropic rejected the request, retrying without effort/format: %s", str(e)[:200])
                if schema:
                    system = f"{system}\n\n{_schema_hint(schema)}".strip()
                return self._request(model, system, messages, effort=None, schema=None)
        except a.AuthenticationError as e:
            raise LLMError("Anthropic rejected the API key.") from e
        except a.NotFoundError as e:
            raise LLMError(f"Anthropic does not know the model '{model}'.") from e
        except a.BadRequestError as e:
            raise LLMError(f"Anthropic rejected the request: {str(e)[:300]}") from e
        except (a.APIConnectionError, a.RateLimitError, a.APIStatusError) as e:
            raise LLMError(f"Could not reach Anthropic: {str(e)[:300]}") from e

    def _chat(self, messages, schema, think, temperature) -> str:
        # Current Claude models take no sampling parameters; depth is set with `effort` instead.
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        rest = [m for m in messages if m["role"] != "system"]
        return self._call(self.s.llm_model, system, rest, effort=_EFFORT.get(think, "low"), schema=schema)

    def ocr(self, image_png: bytes) -> str:
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                 "data": base64.standard_b64encode(image_png).decode()}},
                   {"type": "text", "text": OCR_PROMPT}]
        return self._call(self.s.vision_model, "", [{"role": "user", "content": content}],
                          effort="low", schema=None).strip()

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingUnavailable("Anthropic has no embedding API")

    def list_models(self) -> list[str]:
        return sorted(m.id for m in self.client.models.list())

    def health(self) -> dict:
        base = {"provider": "anthropic", "url": "https://api.anthropic.com"}
        try:
            names = set(self.list_models())
        except Exception as e:  # noqa: BLE001
            return {"ok": False, **base, "error": str(e)[:200]}
        return {
            "ok": self.s.llm_model in names, **base,
            "text_model": {"name": self.s.llm_model, "available": self.s.llm_model in names},
            "vision_model": {"name": self.s.vision_model, "available": self.s.vision_model in names},
        }


def _schema_hint(schema: dict) -> str:
    return ("Reply with a single JSON object, and nothing else, that matches this JSON schema:\n"
            + json.dumps(schema))


def _with_schema_hint(messages: list[dict], schema: dict) -> list[dict]:
    out = [dict(m) for m in messages]
    if out and out[0]["role"] == "system":
        out[0]["content"] = f"{out[0]['content']}\n\n{_schema_hint(schema)}"
    else:
        out.insert(0, {"role": "system", "content": _schema_hint(schema)})
    return out


class FakeLLM(LLM):
    """Deterministic stand-in. `responder(messages, schema_title)` returns a dict (or raw text)."""

    def __init__(self, responder: Callable[[list[dict], str], Any] | None = None, *, embeddings: bool = True):
        from app.agents.fake_responder import default_responder

        self.responder = responder or default_responder
        self.calls: list[dict] = []
        self.ocr_texts: list[str] = []
        self.embeddings = embeddings

    def _chat(self, messages, schema, think, temperature) -> str:
        title = (schema or {}).get("title", "")
        self.calls.append({"schema": title, "messages": messages})
        out = self.responder(messages, title)
        return out if isinstance(out, str) else json.dumps(out)

    def ocr(self, image_png: bytes) -> str:
        self.calls.append({"schema": "ocr", "bytes": len(image_png)})
        return self.ocr_texts.pop(0) if self.ocr_texts else "1. Scanned topic\n- a point"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.embeddings:
            raise EmbeddingUnavailable("no embedding model")
        return [_hash_embed(t) for t in texts]

    def health(self) -> dict:
        return {"ok": True, "provider": "fake"}


def _hash_embed(text: str, dims: int = 64) -> list[float]:
    """Bag-of-words hashing embedding: texts sharing words are close. Good enough for tests."""
    import hashlib
    import math

    v = [0.0] * dims
    for w in text.lower().split():
        h = int(hashlib.md5(w.strip(".,;:()").encode()).hexdigest(), 16)  # noqa: S324 - not security
        v[h % dims] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


_override: LLM | None = None


def set_llm(llm: LLM | None) -> None:
    """Swap the provider (tests)."""
    global _override
    _override = llm


def build_llm(cfg: AIConfig) -> LLM:
    """A provider for `cfg` (used for the live config and to test one before saving it)."""
    if cfg.provider == "fake":
        return FakeLLM()
    if cfg.provider == "ollama":
        return OllamaLLM(cfg)
    if cfg.provider == "anthropic":
        return AnthropicLLM(cfg)
    if cfg.provider in ("openai", "gemini", "openai_compatible"):
        return OpenAICompatibleLLM(cfg)
    raise LLMError(f"Unknown model provider: {cfg.provider}")


def get_llm() -> LLM:
    """The provider chosen on the admin page (falls back to the environment's defaults)."""
    if _override is not None:
        return _override
    if get_settings().llm_provider == "fake":  # tests/CI never reach a real model
        return FakeLLM()
    from app.services.ai_config import effective_config

    return build_llm(effective_config())
