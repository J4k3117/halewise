# SPDX-License-Identifier: AGPL-3.0-only

from halewise.contracts.stream import (
    ActionCard,
    DataActionPart,
    FinishPart,
    StartPart,
    TextDeltaPart,
    decode_stream,
    encode_done,
    encode_part,
)
from halewise.contracts.tools import ToolCall


def test_parts_round_trip_through_sse() -> None:
    card = ActionCard(
        tool="body_add_weight",
        summary="Gewicht 82,4 kg eingetragen",
        link="/weight",
        undo=ToolCall(name="body_delete_weight", arguments={"measurement_id": "x"}),
    )
    raw = b"".join(
        [
            encode_part(StartPart(message_id="m1")),
            encode_part(TextDeltaPart(id="t1", delta="Erledigt.")),
            encode_part(DataActionPart(id="a1", data=card)),
            encode_part(FinishPart()),
            encode_done(),
        ]
    )
    assert b'"type":"data-action"' in raw
    assert b'"messageId":"m1"' in raw
    decoded = decode_stream(raw)
    assert decoded.done
    assert [part.type for part in decoded.parts] == ["start", "text-delta", "data-action", "finish"]
    action = decoded.parts[2]
    assert isinstance(action, DataActionPart)
    assert action.data.undo is not None
    assert action.data.undo.name == "body_delete_weight"
