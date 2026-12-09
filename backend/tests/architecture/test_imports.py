# SPDX-License-Identifier: AGPL-3.0-only

"""Architecture rules (docs/architecture/index.md), checked on the source AST.

* A module imports only ``halewise.contracts``, ``halewise.core``, its own sub-modules and the ``ports`` of modules
  in *lower* layers (same-layer modules never import each other).
* ``halewise.core`` imports no module and no entry point; ``halewise.contracts`` imports nothing from Halewise.
* Imports inside ``if TYPE_CHECKING:`` count as well.
* A module opens only its own media namespace (``scope.media("<own name>")``, a string literal).

import-linter enforces the layer order on top (``lint-imports``); this test adds the "ports only" rule.
"""

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

from halewise.core.config import ALL_MODULES
from halewise.core.registry import load_modules

SRC = Path(__file__).resolve().parents[2] / "src"
PACKAGE_ROOT = SRC / "halewise"

LAYERS: dict[str, int] = {
    "settings": 1,
    "llm": 1,
    "jobs": 1,
    "exercises": 2,
    "foods": 2,
    "training": 3,
    "nutrition": 3,
    "body": 3,
    "activities": 3,
    "goals": 4,
    "integrations": 4,
    "insights": 5,
    "coach": 6,
}
"""Layer of every module (docs/architecture/index.md)."""

ENTRY_POINTS = ("halewise.app", "halewise.cli", "halewise.devtools", "halewise.__main__")
MODULE_LAYOUT = (
    "__init__.py",
    "ports.py",
    "models.py",
    "service.py",
    "api.py",
    "tools.py",
    "module.py",
    "adapters/__init__.py",
)


def module_name(path: Path) -> str:
    """Return the dotted module name of a source file."""
    parts = list(path.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def imported_targets(source: str, importer: str, *, is_package: bool = False) -> Iterator[tuple[int, str]]:
    """Yield ``(line, module)`` for every import in ``source``.

    ``from x import y`` yields ``x.y`` when ``x`` is a Halewise package (``y`` may be a sub-module), else ``x``.
    """
    package = importer if is_package else importer.rpartition(".")[0]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".")
                base_parts = base_parts[: len(base_parts) - (node.level - 1)]
                base = ".".join([*base_parts, node.module] if node.module else base_parts)
            else:
                base = node.module or ""
            for alias in node.names:
                if base == "halewise" or base == "halewise.modules" or _is_module_package(base):
                    yield node.lineno, f"{base}.{alias.name}"
                else:
                    yield node.lineno, base


def _is_module_package(name: str) -> bool:
    parts = name.split(".")
    return len(parts) == 3 and parts[:2] == ["halewise", "modules"]


def violation(importer: str, target: str) -> str | None:
    """Return why ``importer`` must not import ``target``, or ``None`` if the import is allowed."""
    if not (target == "halewise" or target.startswith("halewise.")):
        return None
    if importer.startswith("halewise.contracts"):
        if target.startswith("halewise.contracts"):
            return None
        return "contracts must not import other Halewise packages"
    if importer.startswith("halewise.core"):
        if target.startswith(("halewise.modules", *ENTRY_POINTS)):
            return "core must not import modules or entry points"
        return None
    if importer.startswith("halewise.modules."):
        own = importer.split(".")[2]
        if target.startswith(("halewise.contracts", "halewise.core")):
            return None
        if target.startswith(ENTRY_POINTS):
            return "modules must not import entry points"
        parts = target.split(".")
        if parts[:2] != ["halewise", "modules"] or len(parts) < 3:
            return "import a lower module's ports explicitly (halewise.modules.<x>.ports)"
        other = parts[2]
        if other == own:
            return None
        if other not in LAYERS:
            return f"unknown module {other!r}"
        if LAYERS[other] >= LAYERS[own]:
            return f"{own} (L{LAYERS[own]}) must not import {other} (L{LAYERS[other]}): use events"
        if len(parts) < 4 or parts[3] != "ports":
            return f"only halewise.modules.{other}.ports may be imported, not {target}"
        return None
    return None


def find_violations(path: Path) -> list[str]:
    """Return human-readable rule violations of one source file."""
    importer = module_name(path)
    source = path.read_text(encoding="utf-8")
    problems = []
    for line, target in imported_targets(source, importer, is_package=path.name == "__init__.py"):
        reason = violation(importer, target)
        if reason is not None:
            problems.append(f"{path.relative_to(SRC)}:{line}: {target}: {reason}")
    return problems


def source_files(*packages: str) -> list[Path]:
    """Return all Python files below the given sub-packages of ``halewise``."""
    return sorted(path for package in packages for path in (PACKAGE_ROOT / package).rglob("*.py"))


# --------------------------------------------------------------------------------------------------
# The rules on the real code base
# --------------------------------------------------------------------------------------------------
def test_modules_import_only_contracts_core_and_lower_ports() -> None:
    problems = [problem for path in source_files("modules") for problem in find_violations(path)]
    assert problems == [], "\n".join(problems)


def test_core_does_not_import_modules_or_entry_points() -> None:
    problems = [problem for path in source_files("core") for problem in find_violations(path)]
    assert problems == [], "\n".join(problems)


def test_contracts_are_self_contained() -> None:
    problems = [problem for path in source_files("contracts") for problem in find_violations(path)]
    assert problems == [], "\n".join(problems)


def test_layer_table_matches_module_specs() -> None:
    assert set(LAYERS) == set(ALL_MODULES)
    for spec in load_modules(ALL_MODULES):
        assert spec.layer == LAYERS[spec.name], spec.name


@pytest.mark.parametrize("name", ALL_MODULES)
def test_module_has_standard_layout(name: str) -> None:
    root = PACKAGE_ROOT / "modules" / name
    missing = [entry for entry in MODULE_LAYOUT if not (root / entry).is_file()]
    assert missing == []


def test_tables_are_prefixed_and_foreign_keys_stay_inside_the_module() -> None:
    for spec in load_modules(ALL_MODULES):
        for table in spec.tables:
            assert table.name.startswith(f"{spec.name}_"), table.name
            for fk in table.foreign_keys:
                assert fk.column.table.name.startswith(f"{spec.name}_"), f"{table.name}.{fk.parent.name}"


def media_violations(source: str, own: str) -> list[int]:
    """Return the lines where ``source`` opens a media namespace other than ``own`` (or a computed one)."""
    lines = []
    for node in ast.walk(ast.parse(source)):
        if not (
            isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "media"
        ):
            continue
        args = [*node.args, *(keyword.value for keyword in node.keywords)]
        if len(args) != 1 or not (isinstance(args[0], ast.Constant) and args[0].value == own):
            lines.append(node.lineno)
    return lines


def test_modules_open_only_their_own_media_namespace() -> None:
    problems = [
        f"{path.relative_to(SRC)}:{line}: scope.media() must name the own module"
        for path in source_files("modules")
        for line in media_violations(
            path.read_text(encoding="utf-8"), path.relative_to(PACKAGE_ROOT).parts[1]
        )
    ]
    assert problems == [], "\n".join(problems)


@pytest.mark.parametrize(
    ("source", "allowed"),
    [
        ('media = scope.media("body")', True),
        ('media = scope.media(module="body")', True),
        ('media = scope.media("coach")', False),
        ("media = scope.media(name)", False),
    ],
)
def test_media_checker_detects_foreign_namespaces(source: str, allowed: bool) -> None:
    assert (media_violations(source, "body") == []) is allowed


# --------------------------------------------------------------------------------------------------
# Self-test of the checker (so the rules above cannot pass vacuously)
# --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("importer", "source", "allowed"),
    [
        ("halewise.modules.coach.service", "from halewise.modules.training.ports import Plan", True),
        ("halewise.modules.coach.service", "from halewise.modules.training import ports", True),
        ("halewise.modules.coach.service", "import halewise.modules.training.ports", True),
        ("halewise.modules.coach.service", "from halewise.modules.training.service import X", False),
        ("halewise.modules.coach.service", "from halewise.modules.training import service", False),
        ("halewise.modules.coach.service", "from halewise.modules import training", False),
        ("halewise.modules.training.service", "from halewise.modules.nutrition.ports import Diary", False),
        ("halewise.modules.training.service", "from halewise.modules.goals.ports import Goal", False),
        ("halewise.modules.training.service", "from ..exercises.ports import Exercise", True),
        ("halewise.modules.training.service", "from ..exercises.models import ExercisesExercise", False),
        ("halewise.modules.training.service", "from .ports import Plan", True),
        ("halewise.modules.training.service", "from halewise.app import create_app", False),
        ("halewise.modules.training.service", "from halewise.core.runtime import Scope", True),
        ("halewise.modules.training.service", "import fastapi", True),
        ("halewise.core.registry", "from halewise.modules.llm.ports import LLM", False),
        ("halewise.core.registry", "from halewise.contracts.events import DomainEvent", True),
        ("halewise.contracts.tools", "from halewise.core.ids import new_id", False),
        ("halewise.contracts.tools", "from halewise.contracts.base import ContractModel", True),
    ],
)
def test_checker_detects_violations(importer: str, source: str, allowed: bool) -> None:
    reasons = [violation(importer, target) for _, target in imported_targets(source, importer)]
    assert all(reason is None for reason in reasons) is allowed, reasons


def test_the_module_list_matches_the_module_packages() -> None:
    """``ALL_MODULES`` (core) lists exactly the packages that have a ``module.py``."""
    from halewise.core.config import ALL_MODULES

    packages = sorted(path.parent.name for path in (SRC / "halewise" / "modules").glob("*/module.py"))
    assert sorted(ALL_MODULES) == packages


def test_import_linter_layers_match_the_module_specs() -> None:
    """The layers in pyproject's import-linter contract follow ``ModuleSpec.layer`` (no stale copy)."""
    import tomllib

    from halewise.core.config import ALL_MODULES
    from halewise.core.registry import load_modules

    config = tomllib.loads((SRC.parent / "pyproject.toml").read_text(encoding="utf-8"))
    contract = next(
        item
        for item in config["tool"]["importlinter"]["contracts"]
        if item.get("containers") == ["halewise.modules"]
    )
    linter = {
        name.strip(): 6 - index for index, layer in enumerate(contract["layers"]) for name in layer.split("|")
    }
    specs = {spec.name: spec.layer for spec in load_modules(ALL_MODULES)}
    assert linter == specs
