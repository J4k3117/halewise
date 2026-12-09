# SPDX-License-Identifier: AGPL-3.0-only

import uuid

from halewise.contracts.tools import ToolCall
from halewise.core.runtime import Runtime
from halewise.modules.exercises.seed import seed_exercises


async def test_search_tool_finds_by_name_and_group(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
        by_name = await runtime.tools.call(
            scope, ToolCall(name="exercises_search", arguments={"query": "latziehen"})
        )
        by_group = await runtime.tools.call(
            scope, ToolCall(name="exercises_search", arguments={"group": "calves", "limit": 2})
        )
        nothing = await runtime.tools.call(
            scope, ToolCall(name="exercises_search", arguments={"query": "xyzxyz"})
        )
    assert by_name.data["exercises"][0]["name"] == "Lat Pulldown"
    assert by_name.summary.startswith("Found: Lat Pulldown")
    assert len(by_group.data["exercises"]) == 2
    assert all(item["primaryGroup"] == "calves" for item in by_group.data["exercises"])
    assert nothing.summary == "No matching exercise found"


async def test_search_tool_answers_in_german(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        await seed_exercises(scope.session)
        scope.use_language("de")
        by_name = await runtime.tools.call(
            scope, ToolCall(name="exercises_search", arguments={"query": "lat pulldown"})
        )
        nothing = await runtime.tools.call(
            scope, ToolCall(name="exercises_search", arguments={"query": "xyzxyz"})
        )
    assert by_name.data["exercises"][0]["name"] == "Latziehen"
    assert by_name.summary.startswith("Gefunden: Latziehen")
    assert nothing.summary == "Keine passende Übung gefunden"


async def test_create_tool_offers_undo(runtime: Runtime) -> None:
    name = f"Jefferson Curl {uuid.uuid4().hex[:6]}"
    async with runtime.scope() as scope:
        result = await runtime.tools.call(
            scope,
            ToolCall(name="exercises_create", arguments={"name": name, "primary_group": "hamstrings"}),
        )
    assert result.summary == f'Exercise "{name}" (Hamstrings) created'
    assert result.undo is not None
    assert result.undo.name == "exercises_delete"

    async with runtime.scope() as scope:
        undone = await runtime.tools.call(scope, result.undo)
    assert undone.summary == f'Exercise "{name}" deleted'


async def test_create_tool_summaries_in_german(runtime: Runtime) -> None:
    name = f"Jefferson Curl {uuid.uuid4().hex[:6]}"
    async with runtime.scope() as scope:
        scope.use_language("de")
        result = await runtime.tools.call(
            scope,
            ToolCall(name="exercises_create", arguments={"name": name, "primary_group": "hamstrings"}),
        )
        assert result.undo is not None
        undone = await runtime.tools.call(scope, result.undo)
    assert result.summary == f"Übung „{name}“ (Beinbizeps) angelegt"
    assert undone.summary == f"Übung „{name}“ gelöscht"


async def test_update_tool_changes_groups_and_undo_restores_them(runtime: Runtime) -> None:
    name = f"Rudern breit {uuid.uuid4().hex[:6]}"
    async with runtime.scope() as scope:
        created = await runtime.tools.call(
            scope,
            ToolCall(
                name="exercises_create",
                arguments={"name": name, "primary_group": "back", "secondary_groups": ["biceps"]},
            ),
        )
        exercise_id = created.data["exercise"]["id"]
        changed = await runtime.tools.call(
            scope,
            ToolCall(
                name="exercises_update",
                arguments={
                    "exercise_id": exercise_id,
                    "primary_group": "upper_back",
                    "secondary_groups": ["rear_delts", "biceps"],
                    "equipment": "machine",
                },
            ),
        )
    assert changed.summary == f'Exercise "{name}" (Upper back) changed'
    assert changed.data["exercise"]["primaryGroup"] == "upper_back"
    assert changed.undo is not None

    async with runtime.scope() as scope:
        undone = await runtime.tools.call(scope, changed.undo)
    assert undone.data["exercise"]["primaryGroup"] == "back"
    assert undone.data["exercise"]["secondaryGroups"] == ["biceps"]
