# SPDX-License-Identifier: AGPL-3.0-only

"""Assistant tools: what the coach (LLM) may do in the app.

Every module offers tools in its ``tools.py`` (see :class:`halewise.core.tools.ToolSpec`). A tool returns a
:class:`ToolResult`; the chat shows it as an action card ("Logged: 200 g skyr") with an optional undo
button that executes :attr:`ToolResult.undo` - another tool call - and an "Open" link.
"""

from typing import Any

from pydantic import Field

from halewise.contracts.base import ContractModel


class ToolCall(ContractModel):
    """A call of an assistant tool."""

    name: str
    """Tool name, ``"<module>_<verb>"`` (e.g. ``"body_add_weight"``)."""
    arguments: dict[str, Any] = Field(default_factory=dict)
    """Arguments matching the tool's input model."""


class ToolResult(ContractModel):
    """Outcome of a tool call, shown as an action card in the chat."""

    summary: str
    """Short sentence for the card in the user's language, e.g. ``"Weight 82.4 kg logged"``."""
    data: dict[str, Any] = Field(default_factory=dict)
    """Structured result the model can read (IDs, values)."""
    undo: ToolCall | None = None
    """Tool call that reverts this change (``None``: read-only or not revertible)."""
    link: str | None = None
    """Frontend route that shows the affected item (``"/weight"``)."""
