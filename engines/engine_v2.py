"""V2: minimax that avoids draws and does not always play the same game.

The same minimax over material as v1, with fixes for how it behaved in real games.

What changed since v1
    - Draw penalty. A draw is no longer 0 but half a pawn in favour of the side to move, that is against the side that
      just made the drawing move. The engine stops walking into a draw when the position is equal.
    - Threefold repetition counts as a draw. v1 only knew about fivefold repetition, which games almost never reach.
    - Random choice among equal moves. Candidate moves are shuffled before the stable sort by score, so among moves with
      the same score the engine plays a random one, and two games from the same position are not identical.

Search
    Minimax, every branch is searched to the end. White maximises, Black minimises.

Evaluation
    Material in pawns from White's side: pawn 1, knight 3, bishop 3, rook 5, queen 9. Checkmate is +-1000000, a draw is
    +-0.5 against the side that made it.

Known weaknesses
    - Still no idea where the pieces stand: in a quiet position it plays a random move.
    - Minimax is slow, so depth 3 is the practical limit.

Rating: 1028 +- 50 Elo at depth 3, from 100 games each against v3 and v4.
"""

import random
import time
from dataclasses import dataclass

import chess

from protocol import send


@dataclass
class MoveScore:
    move: chess.Move
    score: int
    evaluated_positions: int


NAME = "V2 Minimax Engine, no repetition + random shuffle"
DEPTH = 3
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 6)}


def default_evaluate(board: chess.Board) -> float | None:
    """Score of a finished game, or None if the game goes on.

    A draw is half a pawn in favour of the side to move, that is against the side that has just made the drawing move.
    """
    if board.is_checkmate():
        return -1000000 if board.turn else 1000000
    if board.is_stalemate():
        return 0.5 if board.turn else -0.5
    if board.is_insufficient_material():
        return 0.5 if board.turn else -0.5
    if board.is_seventyfive_moves():
        return 0.5 if board.turn else -0.5
    if board.is_fivefold_repetition():
        return 0.5 if board.turn else -0.5
    if board.is_repetition(3):
        return 0.5 if board.turn else -0.5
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


def minmax(board: chess.Board, depth: int) -> tuple[float, int]:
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
            best_score = max(best_score, score)
            board.pop()
        return best_score, evaluated_positions_total
    else:
        best_score = float('inf')
        for move in board.legal_moves:
            board.push(move)
            score, evaluated_positions = minmax(board, depth - 1)
            evaluated_positions_total += evaluated_positions
            best_score = min(best_score, score)
            board.pop()
        return best_score, evaluated_positions_total


def evaluate_moves(board: chess.Board) -> tuple[list[MoveScore], int]:
    """Score every legal move, best first, and count the positions evaluated."""
    move_scores = []
    moves = list(board.legal_moves)
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    for move in moves:
        board.push(move)
        move_score, evaluated_positions = minmax(board, DEPTH - 1)
        move_scores.append(MoveScore(move, move_score, evaluated_positions))
        board.pop()
    evaluated_positions_total = sum(move.evaluated_positions for move in move_scores)

    # stable sort after a shuffle: a random move among the ones with the best score comes first
    random.shuffle(move_scores)
    move_scores.sort(key=lambda x: x.score, reverse=board.turn)
    return move_scores, evaluated_positions_total


def choose_move(board: chess.Board) -> chess.Move | None:
    """Return the best move for the side to move, or None if there are no legal moves."""
    if not any(board.legal_moves):
        return None
    start = time.perf_counter()
    move_scores, evaluated_positions_total = evaluate_moves(board)
    end = time.perf_counter()
    send(f"Evaluated {evaluated_positions_total} positions in {round(end - start, 2)} seconds")
    send(f"Top 3 moves: {[f'{move.move.uci()}: {move.score}, {move.evaluated_positions}' for move in move_scores[:3]]}")
    return move_scores[0].move
