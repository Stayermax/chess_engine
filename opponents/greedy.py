import random

import chess

NAME = "Greedy capturer"

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}


def captured_value(board: chess.Board, move: chess.Move) -> int:
    if board.is_en_passant(move):
        return PIECE_VALUES[chess.PAWN]
    victim = board.piece_type_at(move.to_square)
    return PIECE_VALUES.get(victim, 0) if victim else 0


def choose_move(board: chess.Board) -> chess.Move | None:
    """Capture the most valuable piece available, otherwise play a random move. Never looks at replies."""
    moves = list(board.legal_moves)
    if not moves:
        return None
    best_value = max(captured_value(board, move) for move in moves)
    return random.choice([move for move in moves if captured_value(board, move) == best_value])
