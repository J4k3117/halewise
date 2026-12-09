# SPDX-License-Identifier: AGPL-3.0-only

from halewise.modules.exercises.ports import (
    BODY_REGION_LABELS,
    BODY_REGION_LABELS_EN,
    EQUIPMENT_LABELS,
    EQUIPMENT_LABELS_EN,
    MUSCLE_GROUP_LABELS,
    MUSCLE_GROUP_LABELS_EN,
    body_region_label,
    equipment_label,
    muscle_group_label,
)


def test_every_label_exists_in_both_languages() -> None:
    assert list(MUSCLE_GROUP_LABELS_EN) == list(MUSCLE_GROUP_LABELS)
    assert list(BODY_REGION_LABELS_EN) == list(BODY_REGION_LABELS)
    assert list(EQUIPMENT_LABELS_EN) == list(EQUIPMENT_LABELS)


def test_labels_follow_the_language() -> None:
    assert muscle_group_label("hamstrings", "en") == "Hamstrings"
    assert muscle_group_label("hamstrings", "de") == "Beinbizeps"
    assert body_region_label("legs", "en") == "Legs"
    assert body_region_label("legs", "de") == "Beine"
    assert equipment_label("smith_machine", "en") == "Smith machine"
    assert equipment_label("smith_machine", "de") == "Multipresse"
