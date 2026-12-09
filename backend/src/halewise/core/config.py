# SPDX-License-Identifier: AGPL-3.0-only

"""Application settings from ``halewise.toml`` and ``HALEWISE_*`` environment variables.

Precedence (highest first): explicit keyword arguments, environment variables, the TOML file, defaults.
The TOML file is ``$HALEWISE_CONFIG`` if set, else ``./halewise.toml``; see ``halewise.example.toml``.

Infrastructure choices live here (``[adapters]``); user choices (LLM endpoints, budgets, units) live in the
``settings`` module and are edited in the UI.
"""

import json
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Annotated, Any, Final, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

type Profile = Literal["demo", "dev", "prod", "cloud"]
"""Runtime profile.

* ``demo``: fakes plus seed data (no external services, deterministic).
* ``dev``: real adapters where available, fakes as fallback.
* ``prod``: real adapters only; a secret key is required.
* ``cloud``: like ``demo``; for CI and sandbox runs.
"""

FAKE_PROFILES: Final[frozenset[str]] = frozenset({"demo", "cloud"})
"""Profiles that prefer fake adapters."""

ALL_MODULES: Final[tuple[str, ...]] = (
    "settings",
    "llm",
    "jobs",
    "exercises",
    "foods",
    "training",
    "nutrition",
    "body",
    "activities",
    "goals",
    "integrations",
    "insights",
    "coach",
)
"""All modules in layer order (docs/architecture/index.md)."""

CONFIG_ENV_VAR: Final = "HALEWISE_CONFIG"
DEFAULT_CONFIG_FILE: Final = Path("halewise.toml")
DEFAULT_TIMEZONE: Final = "Europe/Berlin"
DEFAULT_DATABASE_URL: Final = "postgresql+asyncpg://postgres@127.0.0.1:55433/halewise"
"""Local dev server started by ``scripts/dev-db.sh`` (port 55433)."""

DEFAULT_CSP: Final = (
    "default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; "
    "script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; "
    "media-src 'self' blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:"
)
"""Content-Security-Policy (``img-src https:`` allows product photos from Open Food Facts)."""

_config_file_override: ContextVar[Path | None] = ContextVar("halewise_config_file", default=None)


class ModulesSettings(BaseModel):
    """``[modules]``: which modules run, plus optional infrastructure options per module."""

    model_config = ConfigDict(extra="allow")

    enabled: list[str] = Field(default_factory=lambda: list(ALL_MODULES))
    """Enabled modules; the app loads only their ``ModuleSpec``."""

    def options(self, name: str) -> dict[str, Any]:
        """Return the raw option table ``[modules.<name>]`` (empty if absent)."""
        value = (self.model_extra or {}).get(name)
        return dict(value) if isinstance(value, Mapping) else {}


class Settings(BaseSettings):
    """All infrastructure settings of a Halewise process."""

    model_config = SettingsConfigDict(
        env_prefix="HALEWISE_",
        env_nested_delimiter="__",
        extra="forbid",
        validate_default=True,
    )

    profile: Profile = "dev"
    """Runtime profile (``HALEWISE_PROFILE``)."""
    database_url: str = DEFAULT_DATABASE_URL
    """SQLAlchemy URL with the asyncpg driver (``HALEWISE_DATABASE_URL``)."""
    data_dir: Path = Path("data")
    """Directory for local files (``/data`` in Docker)."""
    secret_key: SecretStr | None = None
    """Fernet key for stored secrets (``HALEWISE_SECRET_KEY``); required in ``prod``."""
    allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "[::1]"]
    )
    """Host names accepted by the TrustedHost check (comma-separated or JSON list in the environment)."""
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["debug", "info", "warning", "error"] = "info"
    log_format: Literal["console", "json"] = "console"
    frontend_dist: Path | None = None
    """Built frontend to serve; ``None`` looks for ``frontend/dist``."""
    db_auto_create: bool = True
    """Prepare the schema at startup (Alembic in ``prod``, else ``create_all``)."""
    db_migrations: bool | None = None
    access_token: SecretStr | None = None
    """Optional shared access token for the whole app (``HALEWISE_ACCESS_TOKEN``)."""
    content_security_policy: str = DEFAULT_CSP
    timezone: str = DEFAULT_TIMEZONE
    """IANA time zone of the user: where a training or diary day starts and ends."""
    modules: ModulesSettings = Field(default_factory=ModulesSettings)
    adapters: dict[str, str | list[str]] = Field(default_factory=dict)
    """``[adapters]``: adapter name (or preference list) per port, e.g. ``"llm.ChatModel" = "fake"``."""

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: object) -> object:
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                return json.loads(text)
            return [host.strip() for host in text.split(",") if host.strip()]
        return value

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown time zone {value!r}") from exc
        return value

    @model_validator(mode="after")
    def _check_consistency(self) -> "Settings":
        unknown = sorted(set(self.modules.enabled) - set(ALL_MODULES))
        if unknown:
            raise ValueError(f"unknown modules in [modules].enabled: {', '.join(unknown)}")
        if self.profile == "prod" and (self.secret_key is None or not self.secret_key.get_secret_value()):
            raise ValueError("profile 'prod' requires HALEWISE_SECRET_KEY")
        return self

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Use init kwargs, environment and the TOML file (in this order); no dotenv."""
        toml = TomlConfigSettingsSource(settings_cls, toml_file=config_file_path())
        return (init_settings, env_settings, toml, file_secret_settings)

    @property
    def zone(self) -> ZoneInfo:
        """The user's time zone."""
        return ZoneInfo(self.timezone)

    @property
    def uses_fakes(self) -> bool:
        """Whether this profile prefers fake adapters (``demo``/``cloud``)."""
        return self.profile in FAKE_PROFILES

    @property
    def migrate_on_start(self) -> bool:
        """Whether startup runs the Alembic migrations (else ``create_all``)."""
        return self.db_migrations if self.db_migrations is not None else self.profile == "prod"


def config_file_path() -> Path:
    """Return the TOML file to read (explicit path, ``$HALEWISE_CONFIG``, ``./halewise.toml``).

    Raises:
        FileNotFoundError: If an explicitly configured file does not exist.
    """
    explicit = _config_file_override.get()
    if explicit is None and (env_value := os.environ.get(CONFIG_ENV_VAR)):
        explicit = Path(env_value)
    if explicit is not None:
        if not explicit.is_file():
            raise FileNotFoundError(f"configuration file not found: {explicit}")
        return explicit
    return DEFAULT_CONFIG_FILE


@contextmanager
def _config_file(path: Path | None) -> Iterator[None]:
    token = _config_file_override.set(path)
    try:
        yield
    finally:
        _config_file_override.reset(token)


def load_settings(config_file: str | Path | None = None, **overrides: Any) -> Settings:
    """Load settings, optionally from a specific TOML file and with explicit overrides."""
    with _config_file(Path(config_file) if config_file is not None else None):
        return Settings(**overrides)
