"""UCI loop that plays with any module exposing choose_move(board).

Usage: python main.py [player_module]   (default: engine)
"""

import importlib
import logging
import sys
from pathlib import Path
from types import ModuleType

import chess

from protocol import log, send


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


def main(player: ModuleType) -> None:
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
            send("uciok")
        elif command == "isready":
            send("readyok")
        elif command == "ucinewgame":
            board = chess.Board()
        elif command == "position":
            board = parse_position(args)
        elif command == "go":
            move = player.choose_move(board.copy())
            send(f"bestmove {move.uci() if move else '0000'}")
        elif command == "quit":
            break


if __name__ == "__main__":
    player_name = sys.argv[1] if len(sys.argv) > 1 else "engine"
    logging.basicConfig(
        filename=Path(__file__).with_name(f"{player_name}.log"),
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
