from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.course import CourseStatus  # noqa: F401  (re-exported for convenience)

Level = Literal["beginner", "intermediate", "advanced", "expert"]
JobStatus = Literal["queued", "running", "succeeded", "failed"]


class JobOut(BaseModel):
    id: str
    type: Literal["analyze", "derive", "generate", "plan"]
    status: JobStatus
    course_id: str | None = None
    upload_id: str | None = None
    progress: dict[str, Any] = {}
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class TopicOut(BaseModel):
    title: str
    summary: str


class UploadOut(BaseModel):
    id: str
    course_id: str
    file_name: str | None = None
    status: Literal["uploaded", "analyzing", "topics_ready", "deriving", "derived", "failed"]
    ocr_used: bool
    indexed: bool
    characters: int
    topics: list[TopicOut] | None = None
    error: str | None = None
    job: JobOut | None = Field(default=None, description="The most recent job for this upload")


class UploadCreated(BaseModel):
    course_id: str
    upload_id: str
    job_id: str


class DeriveRequest(BaseModel):
    topics: list[str] = Field(min_length=1, description="Titles of the topics to expand into sub-topics")
    replace: bool = Field(False, description="Rebuild topics that already exist (discards their content)")


class GenerateRequest(BaseModel):
    subtopic_ids: list[str] | None = Field(None, description="Default: every sub-topic in the course")
    levels: list[Level] | None = Field(None, description="Default: all four levels")
    force: bool = Field(False, description="Regenerate even where content already exists")


class JobQueued(BaseModel):
    job_id: str


class ModelStatus(BaseModel):
    name: str
    available: bool


class AIHealth(BaseModel):
    ok: bool
    provider: str | None = None
    url: str | None = None
    error: str | None = None
    text_model: ModelStatus | None = None
    vision_model: ModelStatus | None = None
    embed_model: ModelStatus | None = None


# ------------------------------------------------------------------ admin: provider and model choice

Provider = Literal["ollama", "openai_compatible", "openai", "anthropic", "gemini"]


class SuggestedModels(BaseModel):
    text: str
    vision: str
    embed: str


class ProviderInfo(BaseModel):
    id: Provider
    label: str
    hosted: bool = Field(description="Content is sent to the provider's servers")
    url: str = Field(description="Fixed API URL for hosted providers; empty when the admin enters one")
    needs_url: bool
    needs_key: bool
    embeddings: bool
    help: str
    suggested: SuggestedModels


class KeyStatus(BaseModel):
    set: bool
    source: Literal["saved", "environment"] | None = None
    hint: str | None = Field(None, description="Last four characters, so admins can tell keys apart")
    unreadable: bool = Field(False, description="A saved key exists but cannot be decrypted (JWT_SECRET changed)")


class AIConfigOut(BaseModel):
    provider: str
    base_url: str
    text_model: str
    vision_model: str
    embed_model: str
    configured: bool = Field(description="False while the environment defaults are in use")
    keys: dict[str, KeyStatus]
    providers: list[ProviderInfo]


class AIConfigIn(BaseModel):
    provider: Provider
    base_url: str = ""
    text_model: str = Field(min_length=1, max_length=200)
    vision_model: str = Field("", max_length=200)
    embed_model: str = Field("", max_length=200)
    api_key: str | None = Field(
        None, max_length=500, description="Omit to keep the saved key, empty string to remove it")


class ModelListIn(BaseModel):
    provider: Provider
    base_url: str = ""
    api_key: str | None = Field(None, max_length=500, description="Omit to use the saved key")


class ModelList(BaseModel):
    models: list[str]
