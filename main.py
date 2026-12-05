import logging
import sys
from pathlib import Path

import chess

from protocol import log, send

LOG_FILE = Path(__file__).with_name("engine.log")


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


def main() -> None:
    import engine  # imported after logging is configured, so errors in engine.py end up in the log

    board = chess.Board()
    for line in sys.stdin:
        log.debug("<< %s", line.rstrip())
        tokens = line.split()
        if not tokens:
            continue
        command, args = tokens[0], tokens[1:]

        if command == "uci":
            send("id name Chess engine")
            send("id author vpankrat")
            send("uciok")
        elif command == "isready":
            send("readyok")
        elif command == "ucinewgame":
            board = chess.Board()
        elif command == "position":
            board = parse_position(args)
        elif command == "go":
            move = engine.choose_move(board.copy())
            send(f"bestmove {move.uci() if move else '0000'}")
        elif command == "quit":
            break


if __name__ == "__main__":
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.DEBUG,
        format="%(asctime)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    log.info("engine started")
    try:
        main()
    except Exception:
        log.exception("engine crashed")
        raise
