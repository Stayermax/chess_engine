import json
from pathlib import Path

import chess
import pytest

from engines import (
    engine_v1,
    engine_v2,
    engine_v3,
    engine_v4,
    engine_v5,
    engine_v6,
    engine_v7,
    engine_v8,
)

_INPUTS_PATH = Path(__file__).parent / "inputs" / "test_engines_input.json"
_CASES = json.loads(_INPUTS_PATH.read_text(encoding="utf-8"))

EVALUATIONS = {
    "v1": engine_v1.count_material,
    "v2": engine_v2.count_material,
    "v3": engine_v3.count_material,
    "v4": engine_v4.count_position,
    "v5": engine_v5.count_position,
    "v6": engine_v6.count_position,
    "v7": engine_v7.count_position,
    "v8": engine_v8.count_position,
}


@pytest.mark.parametrize("evaluate", EVALUATIONS.values(), ids=EVALUATIONS.keys())
@pytest.mark.parametrize(
    "case",
    _CASES["test_evaluation_is_color_symmetric"],
    ids=[case["id"] for case in _CASES["test_evaluation_is_color_symmetric"]],
)
def test_evaluation_is_color_symmetric(evaluate, case):
    """Swapping colors (board.mirror) must flip the sign of a White-perspective evaluation."""
    board = chess.Board(case["fen"])
    assert evaluate(board) == -evaluate(board.mirror())
