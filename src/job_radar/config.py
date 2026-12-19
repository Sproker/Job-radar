import re
from pathlib import Path
from typing import Literal, TypeVar

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from job_radar.models import Job

ModelT = TypeVar("ModelT", bound=BaseModel)

_CONFIGURABLE_JOB_FIELDS = set(Job.model_fields) - {"source"}
_REQUIRED_JOB_FIELDS = {"source_id", "title", "url"}


class ConfigError(Exception):
    """A configuration file is missing, unreadable or invalid."""


class _StrictModel(BaseModel):
    """Base for all config models: unknown keys are errors, values are immutable."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class FieldSpec(_StrictModel):
    """How to extract one value from an HTML element.

    Steps run in this order: css -> (attr or text) -> regex -> transform.
    A css of "." means the element itself.
    """

    css: str
    attr: str | None = None
    regex: str | None = None
    transform: Literal["url", "int", "date_dmy"] | None = None
    required: bool = False

    @field_validator("regex")
    @classmethod
    def _regex_must_compile(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                re.compile(value)
            except re.error as exc:
                raise ValueError(f"invalid regex {value!r}: {exc}") from exc
        return value


class RequestConfig(_StrictModel):
    """Politeness and resilience settings for one site."""

    delay_seconds: float = Field(default=2.0, ge=0)
    jitter_seconds: float = Field(default=1.0, ge=0)
    timeout_seconds: float = Field(default=20.0, gt=0)
    retries: int = Field(default=3, ge=0)


class ListingConfig(_StrictModel):
    """How to read a site's search results pages."""

    url_template: str
    page_size: int = Field(default=20, gt=0)
    max_pages: int = Field(default=10, gt=0)
    item_css: str
    fields: dict[str, FieldSpec]

    @field_validator("url_template")
    @classmethod
    def _template_has_placeholders(cls, value: str) -> str:
        for placeholder in ("{limit}", "{offset}"):
            if placeholder not in value:
                raise ValueError(f"url_template must contain {placeholder}")
        return value

    @model_validator(mode="after")
    def _fields_match_job_model(self) -> "ListingConfig":
        unknown = set(self.fields) - _CONFIGURABLE_JOB_FIELDS
        if unknown:
            raise ValueError(f"unknown job field(s): {sorted(unknown)}")
        missing = _REQUIRED_JOB_FIELDS - set(self.fields)
        if missing:
            raise ValueError(f"missing required field(s): {sorted(missing)}")
        return self


class DetailConfig(_StrictModel):
    """How to read a single job's details."""

    fields: dict[str, FieldSpec]


class SiteConfig(_StrictModel):
    """Everything specific to one job site."""

    name: str
    base_url: str
    request: RequestConfig = Field(default_factory=RequestConfig)
    listing: ListingConfig
    detail: DetailConfig | None = None


class AppSettings(_StrictModel):
    """Global settings shared by all sites."""

    db_path: Path = Path("data/jobs.sqlite3")
    failures_dir: Path = Path("data/failures")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    user_agent: str = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
    accept_language: str = "et,en;q=0.8"


def _read_yaml(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as file:
            return yaml.safe_load(file) or {}
    except FileNotFoundError as exc:
        raise ConfigError(f"config file not found: {path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from exc


def _validate(model: type[ModelT], data: dict, path: Path) -> ModelT:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(f"invalid config {path}:\n{exc}") from exc


def load_app_settings(config_dir: Path) -> AppSettings:
    """Load app.yaml (optional) and anchor relative paths to the project root."""
    path = config_dir / "app.yaml"
    data = _read_yaml(path) if path.exists() else {}
    settings = _validate(AppSettings, data, path)

    root = config_dir.resolve().parent
    return settings.model_copy(
        update={
            "db_path": root / settings.db_path,
            "failures_dir": root / settings.failures_dir,
        }
    )


def list_sites(config_dir: Path) -> list[str]:
    """Names of all configured sites, one per file in config/sites/."""
    return sorted(path.stem for path in (config_dir / "sites").glob("*.yaml"))


def load_site(config_dir: Path, name: str) -> SiteConfig:
    path = config_dir / "sites" / f"{name}.yaml"
    return _validate(SiteConfig, _read_yaml(path), path)
