# SPDX-License-Identifier: AGPL-3.0-only

"""Tool registry: the assistant tools of all enabled modules.

A module lists its tools in ``ModuleSpec.tools`` (defined in the module's ``tools.py``). The coach hands them
to the model as JSON-schema functions and
runs the chosen tool with :meth:`ToolRegistry.call` inside a unit-of-work scope.
"""

import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from pydantic import BaseModel, ValidationError

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.i18n import Text

if TYPE_CHECKING:
    from halewise.core.runtime import Scope

TOOL_NAME_PATTERN: Final = re.compile(r"^[a-z][a-z0-9]*_[a-z][a-z0-9_]{1,50}$")
"""``<module>_<verb>``; function names of the model APIs may not contain dots."""

type ToolHandler = Callable[[Scope, Any], Awaitable[ToolResult]]
"""``async def handler(scope, args: InputModel) -> ToolResult``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolSpec:
    """An assistant tool offered by a module.

    Attributes:
        name: ``"<module>_<verb>"``, unique across modules.
        description: What the tool does, written for the model (English, one or two sentences).
        input_model: Pydantic model of the arguments; its JSON schema is shown to the model.
        handler: Implementation; runs in the caller's scope (one transaction).
        mutates: Whether the tool changes data (the coach shows an action card with undo).
    """

    name: str
    description: str
    input_model: type[BaseModel]
    handler: ToolHandler
    mutates: bool = False

    def __post_init__(self) -> None:
        if not TOOL_NAME_PATTERN.match(self.name):
            raise ValueError(f"tool name must look like 'module_verb', got {self.name!r}")

    @property
    def module(self) -> str:
        """Name of the module that owns the tool."""
        return self.name.split("_", 1)[0]

    def json_schema(self) -> dict[str, Any]:
        """Return the JSON schema of the arguments."""
        return self.input_model.model_json_schema()


class ToolRegistry:
    """All tools of the enabled modules, addressable by name."""

    def __init__(self, tools: Iterable[ToolSpec] = ()) -> None:
        self._tools: dict[str, ToolSpec] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"tool {tool.name!r} is defined twice")
            self._tools[tool.name] = tool

    def __len__(self) -> int:
        return len(self._tools)

    def specs(self) -> list[ToolSpec]:
        """Return all tools sorted by name."""
        return [self._tools[name] for name in sorted(self._tools)]

    def get(self, name: str) -> ToolSpec:
        """Return the tool ``name``.

        Raises:
            NotFoundError: If no enabled module offers it.
        """
        tool = self._tools.get(name)
        if tool is None:
            raise NotFoundError(Text(f"Unknown tool {name!r}.", f"Unbekanntes Werkzeug {name!r}."))
        return tool

    async def call(self, scope: "Scope", call: ToolCall) -> ToolResult:
        """Validate the arguments and run the tool in ``scope``.

        Raises:
            NotFoundError: If the tool is unknown.
            ValidationFailedError: If the arguments do not match the input model.
        """
        tool = self.get(call.name)
        try:
            args = tool.input_model.model_validate(call.arguments)
        except ValidationError as exc:
            raise ValidationFailedError(
                Text(
                    f"Invalid arguments for {call.name}: {exc.errors()}",
                    f"Ungültige Argumente für {call.name}: {exc.errors()}",
                )
            ) from exc
        return await tool.handler(scope, args)
