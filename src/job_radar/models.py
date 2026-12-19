from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Job(BaseModel):
    """A job as listed on a search results page."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str
    source_id: str
    title: str
    url: str
    company: str | None = None
    location: str | None = None
    work_mode: str | None = None
    published_raw: str | None = None
    expires_at: date | None = None
    salary_min: int | None = None
    salary_max: int | None = None


class JobDetail(BaseModel):
    """Data taken from a single job listing."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str
    source_id: str
    description: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
