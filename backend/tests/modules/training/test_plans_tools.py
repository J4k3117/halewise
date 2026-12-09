# SPDX-License-Identifier: AGPL-3.0-only

import pytest

from halewise.contracts.tools import ToolCall, ToolResult
from halewise.core.errors import NotFoundError
from halewise.core.runtime import Runtime
from halewise.modules.training.ports import PlanIn, TrainingService


async def call(runtime: Runtime, tool: str, /, **arguments: object) -> ToolResult:
    async with runtime.scope() as scope:
        return await runtime.tools.call(scope, ToolCall(name=tool, arguments=arguments))


async def test_create_plan_tool_and_undo_restores_the_previous_active_plan(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        previous = await scope.service(TrainingService).create_plan(PlanIn(name="Alt", active=True))

    result = await call(seeded, "training_create_plan", name="PPL")
    assert result.summary == 'Training plan "PPL" created and activated'
    assert result.undo is not None
    assert result.undo.arguments["activate_plan_id"] == previous.id

    undone = await call(seeded, result.undo.name, **result.undo.arguments)
    assert undone.summary == 'Training plan "PPL" deleted'
    async with seeded.scope() as scope:
        active = await scope.service(TrainingService).active_plan()
    assert active is not None
    assert active.id == previous.id


async def test_create_routine_resolves_names_and_reports_unknown_ones(seeded: Runtime) -> None:
    await call(seeded, "training_create_plan", name="Split")
    result = await call(
        seeded,
        "training_create_routine",
        name="Oberkörper A",
        exercises=["bankdruecken", "Latziehen", "Seitheben Kurzhantel", "Unterwasser-Rudern"],
        rep_min=6,
        rep_max=10,
    )
    assert result.summary == 'Routine "Oberkörper A" created with 3 exercises; not found: Unterwasser-Rudern'
    assert result.data["unresolved"] == ["Unterwasser-Rudern"]
    assert [item["name"] for item in result.data["matched"]] == [
        "Bench Press",
        "Lat Pulldown",
        "Dumbbell Lateral Raise",
    ]
    assert result.undo is not None
    assert result.undo.name == "training_delete_routine"

    plan = await call(seeded, "training_get_plan")
    routines = plan.data["plan"]["routines"]
    assert routines[-1]["name"] == "Oberkörper A"
    assert routines[-1]["exercises"][0]["reps"] == "6-10"
    assert "Oberkörper A" in plan.summary

    undone = await call(seeded, result.undo.name, **result.undo.arguments)
    assert undone.summary == 'Routine "Oberkörper A" deleted'


async def test_add_exercise_tool_with_undo(seeded: Runtime) -> None:
    await call(seeded, "training_create_plan", name="Beine")
    routine = await call(seeded, "training_create_routine", name="Beine A")
    routine_id = routine.data["routineId"]

    added = await call(
        seeded, "training_add_exercise", routine_id=routine_id, exercise="Beinpresse", rep_min=10, rep_max=10
    )
    assert added.summary == 'Leg Press (3×10) added to "Beine A"'
    assert added.undo is not None

    missing = await call(seeded, "training_add_exercise", routine_id=routine_id, exercise="Quantenkniebeuge")
    assert missing.undo is None
    assert missing.data["unresolved"] == ["Quantenkniebeuge"]

    await call(seeded, added.undo.name, **added.undo.arguments)
    async with seeded.scope() as scope:
        assert (await scope.service(TrainingService).get_routine(routine_id)).exercises == []


async def test_create_routine_without_any_plan_creates_one(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        for plan in await service.list_plans():
            await service.delete_plan(plan.id)
    result = await call(seeded, "training_create_routine", name="Ganzkörper", exercises=["Kniebeuge"])
    assert result.data["planCreated"] is True
    assert result.undo is not None
    assert result.undo.name == "training_delete_plan"
    await call(seeded, result.undo.name, **result.undo.arguments)
    async with seeded.scope() as scope:
        with pytest.raises(NotFoundError):
            await scope.service(TrainingService).get_plan(result.data["planId"])


async def test_get_plan_without_active_plan(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        for plan in await service.list_plans():
            await service.delete_plan(plan.id)
    result = await call(seeded, "training_get_plan")
    assert result.summary == "No active training plan"
    async with seeded.scope() as scope:
        scope.use_language("de")
        german = await seeded.tools.call(scope, ToolCall(name="training_get_plan", arguments={}))
    assert german.summary == "Kein aktiver Trainingsplan"


async def test_get_volume_tool_per_week_and_per_session(seeded: Runtime) -> None:
    await call(seeded, "training_create_plan", name="Volumen")
    routine = await call(
        seeded,
        "training_create_routine",
        name="Brust",
        exercises=["Bankdrücken"],
        target_sets=4,
        rep_min=8,
        rep_max=10,
    )
    week = await call(seeded, "training_get_volume")
    assert week.data["volume"]["per"] == "week"
    assert week.data["volume"]["optimalSets"] == [10, 20]
    chest = next(item for item in week.data["volume"]["groups"] if item["group"] == "chest")
    assert (chest["sets"], chest["rating"]) == (4.0, "low")
    assert week.summary.startswith("Volume per week: Chest 4 (too little)")

    session = await call(seeded, "training_get_volume", routine_id=routine.data["routineId"])
    assert session.data["volume"]["per"] == "session"
    assert session.summary.startswith("Volume per session: Chest 4 (optimal)")


@pytest.mark.usefixtures("german")
async def test_plan_tools_answer_in_german(seeded: Runtime) -> None:
    created = await call(seeded, "training_create_plan", name="PPL")
    assert created.summary == "Trainingsplan „PPL“ angelegt und aktiviert"
    routine = await call(
        seeded,
        "training_create_routine",
        name="Oberkörper A",
        exercises=["Bench Press", "latziehen", "Unterwasser-Rudern"],
        target_sets=4,
    )
    assert (
        routine.summary == "Routine „Oberkörper A“ mit 2 Übungen angelegt; nicht gefunden: Unterwasser-Rudern"
    )
    assert [item["name"] for item in routine.data["matched"]] == ["Bankdrücken", "Latziehen"]
    added = await call(
        seeded,
        "training_add_exercise",
        routine_id=routine.data["routineId"],
        exercise="Leg Press",
        rep_min=10,
    )
    assert added.summary == "Beinpresse (3×10–12) zu „Oberkörper A“ hinzugefügt"
    volume = await call(seeded, "training_get_volume", routine_id=routine.data["routineId"])
    assert volume.summary.startswith("Volumen pro Einheit: Brust 4 (optimal)")
    plan = await call(seeded, "training_get_plan")
    assert plan.summary.startswith("Plan „PPL“: Oberkörper A")
    assert created.undo is not None
    undone = await call(seeded, created.undo.name, **created.undo.arguments)
    assert undone.summary == "Trainingsplan „PPL“ gelöscht"


async def test_routine_without_plan_creates_a_plan_named_in_the_users_language(seeded: Runtime) -> None:
    async with seeded.scope() as scope:
        service = scope.service(TrainingService)
        for plan in await service.list_plans():
            await service.delete_plan(plan.id)
        scope.use_language("de")
        result = await seeded.tools.call(
            scope, ToolCall(name="training_create_routine", arguments={"name": "A", "exercises": ["Squat"]})
        )
        plan = await service.get_plan(result.data["planId"])
    assert plan.name == "Mein Plan"
    assert result.summary == "Routine „A“ mit 1 Übung angelegt"
