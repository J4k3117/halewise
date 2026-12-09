# SPDX-License-Identifier: AGPL-3.0-only

import pytest

from halewise.contracts.tools import ToolCall
from halewise.core.errors import NotFoundError
from halewise.core.runtime import Runtime
from halewise.modules.body.ports import BodyService


async def test_add_weight_tool_offers_undo(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        result = await runtime.tools.call(
            scope, ToolCall(name="body_add_weight", arguments={"weight_kg": 81.3})
        )
    assert result.summary == "Weight 81.3 kg logged"
    assert result.undo is not None
    assert result.undo.name == "body_delete_weight"

    async with runtime.scope() as scope:
        undone = await runtime.tools.call(scope, result.undo)
    assert undone.summary == "Weight entry deleted"


@pytest.mark.usefixtures("german")
async def test_tool_summaries_in_german(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        result = await runtime.tools.call(
            scope, ToolCall(name="body_add_weight", arguments={"weight_kg": 81.3})
        )
    assert result.summary == "Gewicht 81,3 kg eingetragen"
    assert result.undo is not None

    async with runtime.scope() as scope:
        undone = await runtime.tools.call(scope, result.undo)
    assert undone.summary == "Gewichtseintrag gelöscht"


async def test_errors_carry_both_languages(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        with pytest.raises(NotFoundError) as missing:
            await scope.service(BodyService).delete_weight("0198a6f0-0000-7000-8000-000000000000")
    assert missing.value.detail == "This measurement does not exist."
    assert missing.value.detail_in("de") == "Diese Messung gibt es nicht."


async def test_trend_tool_reports_the_body_fat_trend(runtime: Runtime) -> None:
    async with runtime.scope() as scope:
        added = await runtime.tools.call(
            scope, ToolCall(name="body_add_weight", arguments={"weight_kg": 80.2, "body_fat_pct": 18.4})
        )
    assert added.undo is not None

    async with runtime.scope() as scope:
        trend = await runtime.tools.call(scope, ToolCall(name="body_get_trend", arguments={"days": 1}))
        scope.use_language("de")
        german = await runtime.tools.call(scope, ToolCall(name="body_get_trend", arguments={"days": 1}))
    assert "body fat trend" in trend.summary
    assert "(scale estimate)" in trend.summary
    assert "Körperfett-Trend" in german.summary
    assert trend.data is not None
    assert "bodyFatTrendPct" in trend.data["points"][-1]

    async with runtime.scope() as scope:
        await runtime.tools.call(scope, added.undo)
