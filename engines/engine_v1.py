"""V1: minimax over material count.

The first engine: it looks at every sequence of moves a few plies ahead and assumes both sides play the best move for them.

Search
    Minimax. White picks the move with the highest score, Black the move with the lowest one; every position at the
    end of the search is scored by `count_material`. The engine looks `DEPTH` plies ahead, its own move included, and
    every branch is searched to the end, nothing is cut. The depth is the UCI option `Depth` (1 to 6) and is also taken
    from `go depth N`.

Evaluation
    Material in pawns from White's side: pawn 1, knight 3, bishop 3, rook 5, queen 9. Checkmate is +-1000000, every draw
    (stalemate, insufficient material, the 75-move rule, fivefold repetition) is 0.

Known weaknesses
    - It has no idea where the pieces stand, so in a quiet position all moves look equal and it plays the first one
      python-chess generates.
    - It does not see threefold repetition and is happy to repeat moves in a won position.
    - Minimax grows by about 30x with every ply, so it cannot go deeper than this.

Rating: 950 +- 63 Elo, from 100 games against v2.
"""

import time
from dataclasses import dataclass

import chess

from protocol import send


@dataclass
class MoveScore:
    move: chess.Move
    score: int
    evaluated_positions: int


NAME = "V1 Minimax Engine, material count"
DEPTH = 3
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 6)}


def default_evaluate(board: chess.Board) -> int | None:
    """Score of a finished game, or None if the game goes on."""
    if board.is_checkmate():
        return -1000000 if board.turn else 1000000
    if board.is_stalemate():
        return 0
    if board.is_insufficient_material():
        return 0
    if board.is_seventyfive_moves():
        return 0
    if board.is_fivefold_repetition():
        return 0
    return None


def count_material(board: chess.Board) -> int:
    score = 0
    piece_values = {
        chess.PAWN: 1,
        chess.KNIGHT: 3,
        chess.BISHOP: 3,
        chess.ROOK: 5,
        chess.QUEEN: 9,
        chess.KING: 0,
    }
    for piece_type in piece_values.keys():
        for _ in board.pieces(piece_type, chess.WHITE):
            score += piece_values[piece_type]
        for _ in board.pieces(piece_type, chess.BLACK):
            score -= piece_values[piece_type]
    return score


def minmax(board: chess.Board, depth: int) -> tuple[int, int]:
    default_score = default_evaluate(board)
    if default_score is not None:
        return default_score, 1
    if depth == 0:
        return count_material(board), 1
    evaluated_positions_total = 0
    if board.turn:
        best_score = -float('inf')
        for move in board.legal_moves:
            board.push(move)
            score, evaluated_positions = minmax(board, depth - 1)
            evaluated_positions_total += evaluated_positions
            board.pop()
            best_score = max(best_score, score)
        return best_score, evaluated_positions_total
    else:
        best_score = float('inf')
        for move in board.legal_moves:
            board.push(move)
            score, evaluated_positions = minmax(board, depth - 1)
            evaluated_positions_total += evaluated_positions
            board.pop()
            best_score = min(best_score, score)
        return best_score, evaluated_positions_total


def choose_move(board: chess.Board) -> chess.Move | None:
    """Return the best move for the side to move, or None if there are no legal moves."""
    moves = list(board.legal_moves)
    if not moves:
        return None
    move_scores = []
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    evaluated_positions_total = 0
    start = time.perf_counter()
    for move in moves:
        board.push(move)
        score, evaluated_positions = minmax(board, DEPTH - 1)
        evaluated_positions_total += evaluated_positions
        move_scores.append(MoveScore(move, score, evaluated_positions))
        board.pop()
    end = time.perf_counter()

    move_scores.sort(key=lambda x: x.score, reverse=board.turn)
    send(f"Evaluated {evaluated_positions_total} positions in {round(end - start, 2)} seconds")
    send(f"Top 3 moves: {[f'{move.move.uci()}: {move.score}, {move.evaluated_positions}' for move in move_scores[:3]]}")
    return move_scores[0].move
