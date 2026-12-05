import random

import chess

NAME = "Random mover"


def choose_move(board: chess.Board) -> chess.Move | None:
    moves = list(board.legal_moves)
    return random.choice(moves) if moves else None
