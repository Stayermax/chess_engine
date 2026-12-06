import json
from pathlib import Path
from typing import Any

import chess
import pytest

import match

_INPUTS_PATH = Path(__file__).parent / "inputs" / "test_match_input.json"
_CASES = json.loads(_INPUTS_PATH.read_text(encoding="utf-8"))


def _cases(test_name: str) -> Any:
    return pytest.mark.parametrize("case", _CASES[test_name], ids=[case["id"] for case in _CASES[test_name]])


def _score(case: dict[str, Any]) -> match.MatchScore:
    return match.MatchScore(wins=case["wins"], draws=case["draws"], losses=case["losses"])


@_cases("test_elo_difference")
def test_elo_difference(case: dict[str, Any]) -> None:
    elo = _score(case).elo_difference()
    if case["expected_elo"] is None:
        assert elo is None
    else:
        assert elo == pytest.approx(case["expected_elo"], abs=0.1)


@_cases("test_elo_margin")
def test_elo_margin(case: dict[str, Any]) -> None:
    margin = _score(case).elo_margin()
    if case["expected_margin"] is None:
        assert margin is None
    else:
        assert margin == pytest.approx(case["expected_margin"], abs=0.1)


@_cases("test_schedule_game")
def test_schedule_game(case: dict[str, Any]) -> None:
    opening, first_is_white = match.schedule_game(case["game_index"])
    assert opening == match.OPENINGS[case["expected_opening_index"]]
    assert first_is_white == case["expected_first_is_white"]


@_cases("test_parse_option")
def test_parse_option(case: dict[str, Any]) -> None:
    assert match.parse_option(case["text"]) == tuple(case["expected"])


def test_parse_option_without_value_fails() -> None:
    with pytest.raises(ValueError, match="NAME=VALUE"):
        match.parse_option("UCI_Elo")


@_cases("test_player_limit")
def test_player_limit(case: dict[str, Any]) -> None:
    player = match.Player(name="v3", launcher=Path("engine.sh"), depth=case["depth"], movetime=case["movetime"])
    limit = player.limit()
    assert (limit.depth, limit.time) == (case["expected_depth"], case["expected_time"])


@_cases("test_average_plies")
def test_average_plies(case: dict[str, Any]) -> None:
    score = match.MatchScore()
    for points, plies in case["games"]:
        score.add(points, plies)
    assert score.average_plies() == case["expected_plies"]


@_cases("test_search_stats_averages")
def test_search_stats_averages(case: dict[str, Any]) -> None:
    stats = match.SearchStats()
    for nodes, seconds in case["moves"]:
        stats.add(nodes, seconds)
    assert stats.average_nodes() == case["expected_nodes"]
    assert stats.average_seconds() == case["expected_seconds"]
    assert stats.nodes_per_second() == case["expected_nodes_per_second"]


def test_search_stats_merge_adds_up_both_games() -> None:
    first_game, second_game = match.SearchStats(), match.SearchStats()
    first_game.add(1000, 1.0)
    second_game.add(3000, 1.0)
    first_game.merge(second_game)
    assert (first_game.moves, first_game.average_nodes(), first_game.average_seconds()) == (2, 2000, 1.0)


@_cases("test_game_end")
def test_game_end(case: dict[str, Any]) -> None:
    board = chess.Board(case["fen"])
    for move in case["moves"]:
        board.push_uci(move)
    expected = None if case["expected"] is None else tuple(case["expected"])
    assert match.game_end(board) == expected


@_cases("test_points_for_first")
def test_points_for_first(case: dict[str, Any]) -> None:
    assert match.points_for_first(case["result"], case["first_is_white"]) == case["expected_points"]
