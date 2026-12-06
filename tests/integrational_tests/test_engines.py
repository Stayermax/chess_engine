import importlib
import importlib.util
import json
import random
from pathlib import Path
from types import ModuleType
from typing import Any

import chess
import pytest

import match

_INPUTS_PATH = Path(__file__).parent / "inputs" / "test_engines_input.json"
_CASES = json.loads(_INPUTS_PATH.read_text(encoding="utf-8"))

_SEED = 179


def _load_tagged_engine(version: str) -> ModuleType:
    path = match.VERSIONS_DIR / version / "engine.py"
    spec = importlib.util.spec_from_file_location(f"tagged_engine_{version}", path)
    assert spec is not None and spec.loader is not None, f"no checkout of {version} at {path}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _search(player: ModuleType, board: chess.Board, depth: int, capsys: pytest.CaptureFixture[str]) -> tuple[chess.Move, str]:
    player.DEPTH = depth
    random.seed(_SEED)
    move = player.choose_move(board.copy())
    sent_lines = capsys.readouterr().out.splitlines()
    top_moves = next(line for line in sent_lines if line.startswith("Top 3 moves"))
    return move, top_moves


@pytest.mark.parametrize(
    "case",
    _CASES["test_engine_searches_like_its_tag"],
    ids=[case["id"] for case in _CASES["test_engine_searches_like_its_tag"]],
)
def test_engine_searches_like_its_tag(case: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    board = chess.Board(case["fen"])
    engine = importlib.import_module(f"engines.engine_{case['version']}")
    tagged_engine = _load_tagged_engine(case["version"])
    assert _search(engine, board, case["depth"], capsys) == _search(tagged_engine, board, case["depth"], capsys)
