import json
import statistics
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pytest

import match

_INPUTS_PATH = Path(__file__).parent / "inputs" / "test_engine_input.json"
_CASES = json.loads(_INPUTS_PATH.read_text(encoding="utf-8"))

_RUNS = 5
# root moves are shuffled before the search, and without move ordering one position can take 4x more nodes in some runs
_SLACK = 3


@pytest.mark.parametrize(
    "case",
    _CASES["test_node_count_stays_near_typical"],
    ids=[case["id"] for case in _CASES["test_node_count_stays_near_typical"]],
)
def test_node_count_stays_near_typical(case: dict[str, Any]) -> None:
    board = chess.Board(case["fen"])
    limit = chess.engine.Limit(depth=case["depth"])
    with chess.engine.SimpleEngine.popen_uci(str(match.find_launcher(case["version"]))) as engine:
        nodes = [engine.play(board, limit, info=chess.engine.INFO_ALL).info["nodes"] for _ in range(_RUNS)]
    median_nodes = statistics.median(nodes)
    print(f"{case['id']}: median {median_nodes:.0f} nodes, typical {case['typical_nodes']}, runs {nodes}")
    assert median_nodes <= _SLACK * case["typical_nodes"]
