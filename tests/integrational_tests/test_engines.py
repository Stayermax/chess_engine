import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import match

_INPUTS_PATH = Path(__file__).parent / "inputs" / "test_engines_input.json"
_CASES = json.loads(_INPUTS_PATH.read_text(encoding="utf-8"))

_SEED = 179
# each search runs in its own interpreter inside its own checkout, so a version imports its own defaults.py
_SEARCH_SCRIPT = """
import importlib, random, sys
import chess
player = importlib.import_module(sys.argv[1])
player.DEPTH = int(sys.argv[3])
random.seed(int(sys.argv[4]))
print("bestmove", player.choose_move(chess.Board(sys.argv[2])).uci())
"""


def _search(checkout: Path, module: str, fen: str, depth: int) -> tuple[str, str]:
    completed = subprocess.run(
        [str(checkout / ".venv" / "bin" / "python"), "-c", _SEARCH_SCRIPT, module, fen, str(depth), str(_SEED)],
        cwd=checkout,
        capture_output=True,
        text=True,
        check=True,
    )
    sent_lines = completed.stdout.splitlines()
    top_moves = next(line for line in sent_lines if line.startswith("Top 3 moves"))
    best_move = next(line for line in sent_lines if line.startswith("bestmove"))
    return best_move, top_moves


def _tagged_module(checkout: Path, version: str) -> str:
    """Releases before v7 kept the engine in engine.py, later ones in engines/engine_<version>.py."""
    return f"engines.engine_{version}" if (checkout / "engines" / f"engine_{version}.py").exists() else "engine"


@pytest.mark.parametrize(
    "case",
    _CASES["test_engine_searches_like_its_tag"],
    ids=[case["id"] for case in _CASES["test_engine_searches_like_its_tag"]],
)
def test_engine_searches_like_its_tag(case: dict[str, Any]) -> None:
    tagged_checkout = match.VERSIONS_DIR / case["version"]
    assert tagged_checkout.exists(), f"no checkout of {case['version']} at {tagged_checkout}"
    engine_search = _search(match.REPOSITORY_DIR, f"engines.engine_{case['version']}", case["fen"], case["depth"])
    tagged_search = _search(tagged_checkout, _tagged_module(tagged_checkout, case["version"]), case["fen"], case["depth"])
    assert engine_search == tagged_search
