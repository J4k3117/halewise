# SPDX-License-Identifier: AGPL-3.0-only

"""Rough AI assessment of the progress photos: reference photos, prompt, stored result, tool and API."""

import base64
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete

from halewise.contracts.tools import ToolCall
from halewise.core.errors import UnavailableError, ValidationFailedError
from halewise.core.runtime import Scope
from halewise.modules.body.assessment import (
    demo_draft,
    pick_photos,
    summary,
    system_prompt,
    trend_lines,
    user_message,
)
from halewise.modules.body.models import BodyAssessment, BodyPhoto
from halewise.modules.body.ports import (
    AssessmentIn,
    BodyService,
    PhotoAssessment,
    PhotoIn,
    ProgressPhoto,
    TrendPoint,
    WeightIn,
)
from halewise.modules.llm.adapters.fake import FakeChatModel, FakeReply, scripted
from halewise.modules.llm.ports import ChatMessage

CSRF = {"X-Halewise": "1"}
JPEG = b"\xff\xd8\xff\xe0" + b"\x01" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x02" * 16
ANSWER = {
    "kfaVon": 19,
    "kfaBis": 16.5,
    "richtung": "besser",
    "empfehlung": "aufbau",
    "begruendung": "Bauch deutlich flacher, Schultern zeichnen sich ab. Zeit für einen sauberen Aufbau.",
}


def data_url(media_type: str, data: bytes) -> str:
    return f"data:{media_type};base64,{base64.b64encode(data).decode()}"


def photo(day: date, pose: str, index: int = 0) -> ProgressPhoto:
    return ProgressPhoto(
        id=f"0198a6f0-0000-7000-8000-{index:012d}",
        day=day,
        pose=pose,  # pyright: ignore[reportArgumentType]
        media_type="image/jpeg",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


@pytest.fixture
def llm_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[ChatMessage]]]:
    """Record the system prompt and messages of every structured call to the fake model."""
    calls: list[tuple[str, list[ChatMessage]]] = []
    original = FakeChatModel.answer_json

    async def record(
        self: FakeChatModel, system: str, messages: Sequence[ChatMessage], schema: dict[str, Any]
    ) -> str:
        calls.append((system, list(messages)))
        return await original(self, system, messages, schema)

    monkeypatch.setattr(FakeChatModel, "answer_json", record)
    return calls


@pytest.fixture
async def clean(scope: Scope) -> Scope:
    """The scope without photos and assessments of other tests (rolled back at the end)."""
    await scope.session.execute(delete(BodyPhoto))
    await scope.session.execute(delete(BodyAssessment))
    return scope


def test_reference_is_about_four_weeks_older_else_the_first_photo() -> None:
    day = date(2026, 11, 13)
    photos = [
        photo(day - timedelta(days=60), "front", 1),
        photo(day - timedelta(days=30), "front", 2),
        photo(day - timedelta(days=20), "side", 3),
        photo(day - timedelta(days=10), "side", 4),
        photo(day - timedelta(days=7), "front", 5),
        photo(day, "front", 6),
        photo(day, "side", 7),
        photo(day, "back", 8),
    ]
    current, references = pick_photos(photos, day)
    assert [item.pose for item in current] == ["front", "side", "back"]
    # front: newest at least 28 days older; side: none old enough -> its first; back: no earlier photo
    assert [(item.pose, item.day) for item in references] == [
        ("front", day - timedelta(days=30)),
        ("side", day - timedelta(days=20)),
    ]
    assert pick_photos(photos, day + timedelta(days=1)) == ([], [])


def test_prompt_marks_the_scale_body_fat_as_unreliable() -> None:
    day = date(2026, 11, 13)
    points = [
        TrendPoint(day=day - timedelta(days=28), scale_kg=84, trend_kg=84.0, body_fat_trend_pct=21.0),
        TrendPoint(day=day, scale_kg=82, trend_kg=82.0, body_fat_trend_pct=20.2),
    ]
    lines = trend_lines(points, "en")
    assert lines[0] == (
        "Trend weight: 84.0 kg on 2026-10-16 → 82.0 kg on 2026-11-13 (−2.0 kg, about −0.50 kg per week)."
    )
    assert "unreliable estimate – only the direction counts" in lines[1]
    assert "21.0 % → 20.2 %" in lines[1]
    assert trend_lines([], "en") == ["Weight: no measurements in the period."]

    text = user_message([photo(day, "front"), photo(day, "back")], [], points[:1], None, "en")
    assert text.startswith("Current photos from 2026-11-13: image 1 front, image 2 back.")
    assert 'set richtung to "gleich"' in text
    assert "Trend weight on 2026-10-16: 84.0 kg." in text


def test_prompt_in_german() -> None:
    day = date(2026, 11, 13)
    points = [
        TrendPoint(day=day - timedelta(days=28), scale_kg=84, trend_kg=84.0, body_fat_trend_pct=21.0),
        TrendPoint(day=day, scale_kg=82, trend_kg=82.0, body_fat_trend_pct=20.2),
    ]
    lines = trend_lines(points, "de")
    assert lines[0] == (
        "Trendgewicht: 84,0 kg am 16.10.2026 → 82,0 kg am 13.11.2026 (−2,0 kg, etwa −0,50 kg pro Woche)."
    )
    assert "unzuverlässige Schätzung – nur die Richtung zählt" in lines[1]
    assert "21,0 % → 20,2 %" in lines[1]
    assert trend_lines([], "de") == ["Gewicht: keine Messungen im Zeitraum."]

    text = user_message([photo(day, "front"), photo(day, "back")], [], points[:1], None, "de")
    assert text.startswith("Aktuelle Fotos vom 13.11.2026: Bild 1 vorne, Bild 2 hinten.")
    assert 'setze richtung auf "gleich"' in text
    assert "Trendgewicht am 16.10.2026: 84,0 kg." in text

    assert "2–3 kurze Sätze auf Deutsch" in system_prompt("de")
    assert "2–3 short sentences in English" in system_prompt("en")
    assert demo_draft("de").begruendung.startswith("Beispiel aus dem Demo-Modus")
    assert demo_draft("en").begruendung.startswith("Example from demo mode")


def test_summary_in_both_languages() -> None:
    assessment = PhotoAssessment(
        id="0198a6f0-0000-7000-8000-000000000001",
        day=date(2026, 11, 13),
        kfa_von=16.5,
        kfa_bis=19,
        richtung="besser",
        empfehlung="diaet_weiter",
        begruendung="",
        created_at=datetime(2026, 11, 13, tzinfo=UTC),
    )
    assert summary(assessment, "en") == (
        "Photos from 2026-11-13: body fat about 16.5–19 % (rough estimate), direction better, "
        "recommendation: keep cutting"
    )
    assert summary(assessment, "de") == (
        "Fotos vom 13.11.2026: Körperfett etwa 16,5–19 % (grobe Schätzung), Richtung besser, "
        "Empfehlung: Diät weiterführen"
    )


async def test_assessment_compares_with_photos_four_weeks_earlier(
    clean: Scope, today: date, llm_calls: list[tuple[str, list[ChatMessage]]]
) -> None:
    service = clean.service(BodyService)
    before = today - timedelta(days=29)
    for day, weight, fat in ((before, 84.0, 21.0), (today, 82.4, 20.1)):
        await service.add_weight(
            WeightIn(
                weight_kg=weight,
                body_fat_pct=fat,
                measured_at=datetime(day.year, day.month, day.day, 6, tzinfo=UTC),
            )
        )
    await service.add_photo(PhotoIn(pose="front", image=data_url("image/png", PNG), day=before))
    await service.add_photo(PhotoIn(pose="front", image=data_url("image/jpeg", JPEG)))
    await service.add_photo(PhotoIn(pose="side", image=data_url("image/jpeg", JPEG)))

    with scripted(FakeReply(data=ANSWER)):
        result = await service.assess_photos(AssessmentIn())

    assert (result.day, result.reference_day) == (today, before)
    assert (result.kfa_von, result.kfa_bis) == (16.5, 19.0)  # swapped into order
    assert (result.richtung, result.empfehlung) == ("besser", "aufbau")
    assert result.begruendung.startswith("Bauch deutlich flacher")

    system, messages = llm_calls[0]
    assert "bioimpedance" in system
    assert messages[0].images == [
        data_url("image/jpeg", JPEG),
        data_url("image/jpeg", JPEG),
        data_url("image/png", PNG),
    ]
    assert "image 3 front from" in messages[0].content
    assert "Body fat trend of the scale (bioimpedance, unreliable estimate" in messages[0].content

    assert await service.latest_assessment() == result
    assert await service.list_assessments(today, today) == [result]
    assert await service.list_assessments(end=today - timedelta(days=1)) == []

    # A second assessment of the same day replaces the first and mentions no earlier assessment.
    with scripted(FakeReply(data={**ANSWER, "empfehlung": "halten"})):
        again = await service.assess_photos(AssessmentIn(day=today))
    assert again.id != result.id
    assert [item.empfehlung for item in await service.list_assessments()] == ["halten"]
    assert "Last assessment" not in llm_calls[1][1][0].content


async def test_first_photos_get_a_demo_assessment_without_direction(
    clean: Scope, today: date, llm_calls: list[tuple[str, list[ChatMessage]]]
) -> None:
    service = clean.service(BodyService)
    first = today - timedelta(days=7)
    await service.add_photo(PhotoIn(pose="back", image=data_url("image/jpeg", JPEG), day=first))
    with scripted(FakeReply(data={**ANSWER, "richtung": "schlechter"})):
        initial = await service.assess_photos(AssessmentIn())
    assert (initial.day, initial.reference_day, initial.richtung) == (first, None, "gleich")

    # Without a script the fake answers a minimal object; the demo shows a readable example instead.
    await service.add_photo(PhotoIn(pose="back", image=data_url("image/jpeg", JPEG)))
    demo = await service.assess_photos(AssessmentIn())
    assert (demo.reference_day, demo.empfehlung, demo.begruendung) == (
        first,
        "diaet_weiter",
        demo_draft("en").begruendung,
    )
    assert "Last assessment from" in llm_calls[-1][1][0].content


async def test_demo_assessment_and_prompt_follow_the_language(
    clean: Scope, today: date, llm_calls: list[tuple[str, list[ChatMessage]]]
) -> None:
    clean.use_language("de")
    service = clean.service(BodyService)
    await service.add_photo(
        PhotoIn(pose="front", image=data_url("image/jpeg", JPEG), day=today - timedelta(days=30))
    )
    await service.add_photo(PhotoIn(pose="front", image=data_url("image/jpeg", JPEG)))
    demo = await service.assess_photos(AssessmentIn())
    assert demo.begruendung == demo_draft("de").begruendung
    system, messages = llm_calls[-1]
    assert system == system_prompt("de")
    assert "Bild 2 vorne vom" in messages[0].content
    assert messages[0].content.endswith("Schätze die aktuellen Fotos grob ein.")


async def test_assessment_needs_photos_and_a_model(clean: Scope, today: date) -> None:
    service = clean.service(BodyService)
    with pytest.raises(ValidationFailedError, match="no photos to assess yet") as missing:
        await service.assess_photos(AssessmentIn())
    assert missing.value.detail_in("de") == "Es gibt noch keine Fotos zum Einschätzen."
    await service.add_photo(PhotoIn(pose="front", image=data_url("image/jpeg", JPEG)))
    day = today - timedelta(days=1)
    with pytest.raises(ValidationFailedError, match=f"no photos on {day.isoformat()}") as empty:
        await service.assess_photos(AssessmentIn(day=day))
    assert empty.value.detail_in("de") == f"Am {day:%d.%m.%Y} gibt es keine Fotos."
    with scripted(FakeReply(unavailable="Kein Modell erreichbar.")), pytest.raises(UnavailableError):
        await service.assess_photos(AssessmentIn())
    assert await service.latest_assessment() is None


async def test_progress_tool_reports_the_latest_assessment(clean: Scope, today: date) -> None:
    tools = clean.runtime.tools
    empty = await tools.call(clean, ToolCall(name="body_get_progress", arguments={}))
    assert empty.summary == "No progress photos yet; new photos are due"

    service = clean.service(BodyService)
    await service.add_photo(PhotoIn(pose="front", image=data_url("image/jpeg", JPEG)))
    pending = await tools.call(clean, ToolCall(name="body_get_progress", arguments={}))
    assert pending.summary == "No assessment of the progress photos yet"

    with scripted(FakeReply(data=ANSWER)):
        await service.assess_photos(AssessmentIn())
    result = await tools.call(clean, ToolCall(name="body_get_progress", arguments={"count": 1}))
    assert result.summary == (
        f"Photos from {today.isoformat()}: body fat about 16.5–19 % (rough estimate), direction same, "
        "recommendation: switch to a lean bulk"
    )
    clean.use_language("de")
    german = await tools.call(clean, ToolCall(name="body_get_progress", arguments={"count": 1}))
    assert german.summary == (
        f"Fotos vom {today:%d.%m.%Y}: Körperfett etwa 16,5–19 % (grobe Schätzung), Richtung gleich, "
        "Empfehlung: auf Aufbau umschalten"
    )
    assert result.undo is None
    assert result.data is not None
    assert result.data["photoStatus"]["due"] is False
    assert result.data["assessments"][0]["kfaVon"] == 16.5
    assert "id" not in result.data["assessments"][0]


async def test_assessment_api(client: AsyncClient) -> None:
    created = await client.post(
        "/api/body/photos", json={"pose": "front", "image": data_url("image/jpeg", JPEG)}, headers=CSRF
    )
    day = created.json()["day"]
    try:
        with scripted(FakeReply(data=ANSWER)):
            assessed = await client.post("/api/body/photos/assess", json={"day": day}, headers=CSRF)
        assert assessed.status_code == 201
        body = assessed.json()
        assert (body["day"], body["kfaVon"], body["kfaBis"], body["empfehlung"]) == (
            day,
            16.5,
            19.0,
            "aufbau",
        )

        listed = await client.get("/api/body/assessments", params={"from": day, "to": day})
        assert [item["id"] for item in listed.json()] == [body["id"]]

        with scripted(FakeReply(unavailable="Kein Modell erreichbar.")):
            failed = await client.post("/api/body/photos/assess", json={"day": day}, headers=CSRF)
        assert failed.status_code == 503
    finally:
        await client.delete(f"/api/body/photos/{created.json()['id']}", headers=CSRF)
