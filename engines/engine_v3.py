"""V3: alpha-beta pruning.

The same evaluation as v2, searched much faster.

What changed since v2
    - Alpha-beta pruning instead of plain minimax. The search keeps two bounds: alpha, the score White is already sure
      to get somewhere else, and beta, the score Black is already sure to get. As soon as a move gives the opponent a
      reply that is worse for us than a bound we already have, the rest of that branch is skipped: the opponent would
      never let the game go there. The chosen move and its score are exactly the ones minimax finds, only with far fewer
      positions evaluated.
    - The bounds are shared between the root moves too: each root move is searched with the best score found so far.
      Because of that only the first move that reaches the best score has an exact score, later ones may come back
      with a bound that merely ties it. So moves are shuffled before the search, not after, and the stable sort keeps
      the first one first.
    - Scores are in centipawns: pawn 100, knight 300, bishop 300, rook 500, queen 900, a draw +-50.
    - After each move the engine sends the UCI `info` line with depth, score, positions evaluated (`nodes`), time and
      the move, so the GUI shows the evaluation.
    - `Depth` goes from 1 to 5.

Search
    Alpha-beta, fail-soft (a cut branch returns the best score found in it, not the bound). White maximises, Black
    minimises.

Evaluation
    Material from White's side in centipawns. Checkmate is +-1000000, a draw is +-50 against the side that made it.

Known weaknesses
    - At a fixed depth it plays exactly like v2: alpha-beta only makes the search cheaper. Its gain is the deeper search
      it makes affordable.
    - Still nothing but material: pieces have no preferred squares.
    - Moves are searched in random order, so alpha-beta cuts much less than it could.

Rating: 1008 +- 49 Elo at depth 3, from 100 games each against v2 and v4.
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


NAME = "V3 Alpha-Beta Pruning Engine, no repetition + random shuffle"
DEPTH = 3
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 5)}


def default_evaluate(board: chess.Board) -> int | None:
    """Score of a finished game, or None if the game goes on.

    A draw is half a pawn in favour of the side to move, that is against the side that has just made the drawing move.
    """
    if board.is_checkmate():
        return -1000000 if board.turn else 1000000
    if board.is_stalemate():
        return 50 if board.turn else -50
    if board.is_insufficient_material():
        return 50 if board.turn else -50
    if board.is_seventyfive_moves():
        return 50 if board.turn else -50
    if board.is_fivefold_repetition():
        return 50 if board.turn else -50
    if board.is_repetition(3):
        return 50 if board.turn else -50
    return None


def count_material(board: chess.Board) -> int:
    score = 0
    piece_values = {
        chess.PAWN: 100,
        chess.KNIGHT: 300,
        chess.BISHOP: 300,
        chess.ROOK: 500,
        chess.QUEEN: 900,
        chess.KING: 0,
    }
    for piece_type in piece_values.keys():
        for _ in board.pieces(piece_type, chess.WHITE):
            score += piece_values[piece_type]
        for _ in board.pieces(piece_type, chess.BLACK):
            score -= piece_values[piece_type]
    return score


def alpha_beta(board: chess.Board, depth: int, alpha: float, beta: float) -> tuple[float, int]:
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
            score, evaluated_positions = alpha_beta(board, depth - 1, alpha, beta)
            evaluated_positions_total += evaluated_positions
            best_score = max(best_score, score)
            board.pop()

            alpha = max(alpha, best_score)
            if alpha >= beta:
                break
        return best_score, evaluated_positions_total
    else:
        best_score = float('inf')
        for move in board.legal_moves:
            board.push(move)
            score, evaluated_positions = alpha_beta(board, depth - 1, alpha, beta)
            evaluated_positions_total += evaluated_positions
            best_score = min(best_score, score)
            board.pop()

            beta = min(beta, best_score)
            if beta <= alpha:
                break
        return best_score, evaluated_positions_total


def evaluate_moves(board: chess.Board) -> tuple[list[MoveScore], int]:
    """Score every legal move, best first, and count the positions evaluated."""
    move_scores = []
    evaluated_positions_total = 0
    moves = list(board.legal_moves)
    # shuffle before searching, not after: only the first move to reach the best score has an exact score,
    # later moves cut off by alpha/beta may return a bound that merely ties it
    random.shuffle(moves)
    alpha, beta = -float('inf'), float('inf')
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    for move in moves:
        board.push(move)
        move_score, evaluated_positions = alpha_beta(board, DEPTH - 1, alpha, beta)
        board.pop()
        move_scores.append(MoveScore(move, move_score, evaluated_positions))
        evaluated_positions_total += evaluated_positions
        if board.turn == chess.WHITE:
            alpha = max(alpha, move_score)
        else:
            beta = min(beta, move_score)
    # stable sort keeps the first-searched move first among equal scores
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
    best = move_scores[0]
    score_for_side_to_move = best.score if board.turn == chess.WHITE else -best.score
    elapsed_ms = int((end - start) * 1000)
    send(f"info depth {DEPTH} score cp {int(score_for_side_to_move)} nodes {evaluated_positions_total} time {elapsed_ms} pv {best.move.uci()}")
    return move_scores[0].move
