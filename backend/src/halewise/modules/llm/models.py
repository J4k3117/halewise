# SPDX-License-Identifier: AGPL-3.0-only

"""Tables of the ``llm`` module (prefixed ``llm_``; no foreign keys to other modules)."""

from sqlalchemy import ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from halewise.core.db import Base, CreatedAt, UpdatedAt, UUIDPk


class LlmEndpoint(Base):
    """A configured endpoint (Ollama/vLLM or another OpenAI-compatible server, Whisper, fake)."""

    __tablename__ = "llm_endpoints"

    id: Mapped[UUIDPk]
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(200), default="")
    base_url: Mapped[str | None] = mapped_column(String(500))
    api_key_enc: Mapped[str | None] = mapped_column(Text)
    """API key encrypted with Fernet (``HALEWISE_SECRET_KEY``)."""
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class LlmRole(Base):
    """Which endpoint serves a role (``coach``, ``fast``, ``transcribe``); no row means the default."""

    __tablename__ = "llm_roles"

    role: Mapped[str] = mapped_column(String(32), primary_key=True)
    endpoint_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("llm_endpoints.id", ondelete="CASCADE"), index=True
    )
    updated_at: Mapped[UpdatedAt]
