"""UCI loop that plays with any module exposing choose_move(board).

Usage: python main.py [player_module]   (default: the latest version in engines/)
"""

import importlib
import logging
import sys
from pathlib import Path
from types import ModuleType

import chess

from protocol import log, send

DEFAULT_PLAYER = "engines.engine_v6"


def parse_position(args: list[str]) -> chess.Board:
    if args[0] == "startpos":
        board = chess.Board()
        rest = args[1:]
    elif args[0] == "fen":
        board = chess.Board(" ".join(args[1:7]))
        rest = args[7:]
    else:
        raise ValueError(f"Unknown position type: {args[0]}")

    if rest and rest[0] == "moves":
        for move in rest[1:]:
            board.push_uci(move)
    return board


def parse_setoption(args: list[str]) -> tuple[str, str | None]:
    """Split `name <id> [value <x>]` into the option name and its value (both may contain spaces)."""
    if "value" in args:
        value_index = args.index("value")
        return " ".join(args[1:value_index]), " ".join(args[value_index + 1 :])
    return " ".join(args[1:]), None


def set_option(player: ModuleType, option: tuple[str, int, int], value: str) -> None:
    attribute, low, high = option
    setattr(player, attribute, max(low, min(high, int(value))))
    log.info("%s set to %s", attribute, getattr(player, attribute))


def main(player: ModuleType) -> None:
    # UCI_OPTIONS maps a GUI option name to (module attribute, min, max), e.g. {"Depth": ("DEPTH", 1, 6)}
    options: dict[str, tuple[str, int, int]] = getattr(player, "UCI_OPTIONS", {})
    board = chess.Board()
    for line in sys.stdin:
        log.debug("<< %s", line.rstrip())
        tokens = line.split()
        if not tokens:
            continue
        command, args = tokens[0], tokens[1:]

        if command == "uci":
            send(f"id name {getattr(player, 'NAME', 'Chess engine')}")
            send("id author vpankrat")
            for name, (attribute, low, high) in options.items():
                send(f"option name {name} type spin default {getattr(player, attribute)} min {low} max {high}")
            send("uciok")
        elif command == "setoption":
            name, value = parse_setoption(args)
            if name in options and value is not None:
                set_option(player, options[name], value)
        elif command == "isready":
            send("readyok")
        elif command == "ucinewgame":
            board = chess.Board()
        elif command == "position":
            board = parse_position(args)
        elif command == "go":
            if "depth" in args and "Depth" in options:
                set_option(player, options["Depth"], args[args.index("depth") + 1])
            move = player.choose_move(board.copy())
            send(f"bestmove {move.uci() if move else '0000'}")
        elif command == "quit":
            break


if __name__ == "__main__":
    player_name = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PLAYER
    log_name = "engine" if player_name == DEFAULT_PLAYER else player_name
    logging.basicConfig(
        filename=Path(__file__).with_name(f"{log_name}.log"),
        level=logging.DEBUG,
        format="%(asctime)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    log.info("%s started", player_name)
    try:
        # imported after logging is configured, so errors in the player module end up in the log
        main(importlib.import_module(player_name))
    except Exception:
        log.exception("%s crashed", player_name)
        raise
