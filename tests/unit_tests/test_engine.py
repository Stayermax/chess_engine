import json
from pathlib import Path

import chess
import pytest

import engine

_INPUTS_PATH = Path(__file__).parent / "inputs" / "test_engine_input.json"
_CASES = json.loads(_INPUTS_PATH.read_text(encoding="utf-8"))

EVALUATIONS = [engine.count_material, engine.count_position]


@pytest.mark.parametrize("evaluate", EVALUATIONS, ids=lambda evaluate: evaluate.__name__)
@pytest.mark.parametrize(
    "case",
    _CASES["test_evaluation_is_color_symmetric"],
    ids=[case["id"] for case in _CASES["test_evaluation_is_color_symmetric"]],
)
def test_evaluation_is_color_symmetric(evaluate, case):
    """Swapping colors (board.mirror) must flip the sign of a White-perspective evaluation."""
    board = chess.Board(case["fen"])
    assert evaluate(board) == -evaluate(board.mirror())
