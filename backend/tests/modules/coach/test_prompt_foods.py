# SPDX-License-Identifier: AGPL-3.0-only

from datetime import datetime
from zoneinfo import ZoneInfo

from halewise.modules.coach.prompt import system_prompt


def test_prompt_explains_what_to_do_with_unknown_foods() -> None:
    prompt = system_prompt(datetime(2026, 11, 4, 12, 0, tzinfo=ZoneInfo("Europe/Berlin")), "Europe/Berlin")
    assert "foods_search" in prompt
    assert "foods_create" in prompt
    assert "nutrition label" in prompt
    assert "nutrition_add_entry" in prompt
    assert "Internet" not in prompt
    german = system_prompt(
        datetime(2026, 11, 4, 12, 0, tzinfo=ZoneInfo("Europe/Berlin")), "Europe/Berlin", language="de"
    )
    assert "Nährwerttabelle" in german
    assert "foods_create" in german
