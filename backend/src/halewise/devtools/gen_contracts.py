# SPDX-License-Identifier: AGPL-3.0-only

"""Generate the contract artifacts in ``contracts/`` (``make contracts`` / ``halewise contracts``).

Outputs (byte-stable; stale files in these directories are removed):

* ``openapi/<module>.json`` - one OpenAPI document per module router, plus ``core.json`` for the system API
* ``tools/<module>.json`` - the assistant tools of a module (name, description, JSON schema of the arguments)
"""

import importlib
import json
from pathlib import Path
from typing import Any, Final

from fastapi import APIRouter

from halewise.core.config import ALL_MODULES
from halewise.core.openapi import build_openapi, dumps
from halewise.core.registry import MODULE_PACKAGE, ModuleSpec, load_modules
from halewise.core.system import router as system_router

CONTRACTS_VERSION: Final = "0.1.0"
MANAGED_DIRS: Final = ("openapi", "tools")


def default_out_dir() -> Path:
    """Return ``<repo>/contracts`` (relative to this source file)."""
    return Path(__file__).resolve().parents[4] / "contracts"


def _module_description(name: str) -> str:
    doc = importlib.import_module(f"{MODULE_PACKAGE}.{name}").__doc__ or ""
    return doc.strip().splitlines()[0] if doc.strip() else name


def module_openapi(spec: ModuleSpec) -> dict[str, Any]:
    """Return the OpenAPI document of one module's router."""
    holder = APIRouter()
    if spec.router is not None:
        holder.include_router(spec.router, prefix=spec.prefix)
    return build_openapi(
        title=f"Halewise API – {spec.name}",
        version=CONTRACTS_VERSION,
        routes=holder.routes,
        description=_module_description(spec.name),
    )


def core_openapi() -> dict[str, Any]:
    """Return the OpenAPI document of the core system endpoints."""
    holder = APIRouter()
    holder.include_router(system_router, prefix="/api")
    return build_openapi(
        title="Halewise API – core",
        version=CONTRACTS_VERSION,
        routes=holder.routes,
        description="System endpoints: health, capabilities and domain events (SSE).",
    )


def module_tools(spec: ModuleSpec) -> list[dict[str, Any]]:
    """Return the tool descriptions of one module."""
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "mutates": tool.mutates,
            "inputSchema": tool.json_schema(),
        }
        for tool in sorted(spec.tools, key=lambda tool: tool.name)
    ]


def build_files() -> dict[str, bytes]:
    """Build every artifact in memory (path relative to the contracts directory -> content)."""
    files: dict[str, bytes] = {"openapi/core.json": dumps(core_openapi()).encode("utf-8")}
    for spec in load_modules(ALL_MODULES):
        files[f"openapi/{spec.name}.json"] = dumps(module_openapi(spec)).encode("utf-8")
        if spec.tools:
            text = json.dumps(module_tools(spec), indent=2, ensure_ascii=False) + "\n"
            files[f"tools/{spec.name}.json"] = text.encode("utf-8")
    return dict(sorted(files.items()))


def _existing_files(out_dir: Path) -> set[str]:
    found: set[str] = set()
    for managed in MANAGED_DIRS:
        directory = out_dir / managed
        if directory.is_dir():
            found.update(
                path.relative_to(out_dir).as_posix() for path in directory.iterdir() if path.is_file()
            )
    return found


def generate(out_dir: Path | None = None) -> list[Path]:
    """Write all artifacts and remove stale files in the managed directories."""
    target = out_dir if out_dir is not None else default_out_dir()
    files = build_files()
    for stale in sorted(_existing_files(target) - set(files)):
        (target / stale).unlink()
    written: list[Path] = []
    for name, content in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.is_file() or path.read_bytes() != content:
            path.write_bytes(content)
        written.append(path)
    return written
