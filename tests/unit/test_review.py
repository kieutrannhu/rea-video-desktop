from __future__ import annotations

import math
import time

import pytest

from rea_desktop.core.review import ReviewError, _validate, parse_shot_range


def test_huge_shot_range_is_clipped_without_building_it() -> None:
    """Regression: '1-999999999' built a billion-number set and the MCP process ran out of memory."""
    started = time.monotonic()
    assert parse_shot_range("1-999999999", 5) == [1, 2, 3, 4, 5]
    assert time.monotonic() - started < 1


TEMPLATE = {"shots": [{"id": "shot_001"}]}


@pytest.mark.parametrize(
    "shot",
    [
        {"id": ["shot_001"], "label_probs": {"live_action": 1}},
        {"id": "shot_001", "label_probs": {"live_action": True}},
        {"id": "shot_001", "label_probs": {"live_action": math.inf}},
        {"id": "shot_001", "label_probs": {"live_action": 1e308, "ai_video": 1e308}},
    ],
)
def test_bad_answers_give_a_clear_error(shot: dict[str, object]) -> None:
    with pytest.raises(ReviewError):
        _validate({"shots": [shot]}, TEMPLATE)
