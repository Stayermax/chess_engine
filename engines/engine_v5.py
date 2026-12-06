"""V5: quiescence search.

The same evaluation as v4, with a search that does not stop in the middle of a capture sequence.

What changed since v4
    - Quiescence search. When alpha-beta reaches depth 0 the position is not scored right away: if there are captures,
      they are searched further, with no depth limit, until the position is quiet. This cures the horizon effect
      of v4: the engine no longer grabs a defended pawn with its queen because it now sees the recapture.
    - Stand pat. In quiescence search the side to move is not forced to capture: it may decline every capture and keep
      the current score. So the current score is the floor of what it gets, and if it is already better than the
      opponent's bound the position is cut right away.

Search
    Alpha-beta to `DEPTH` plies with the bounds shared between root moves, moves shuffled before the search (see v3),
    then quiescence search over captures only.

Evaluation
    Material plus piece-square tables from White's side in centipawns (see v4). Checkmate is +-1000000, a draw is +-50
    against the side that made it.

Known weaknesses
    - Captures are searched in random order, so in positions with many captures quiescence search explodes: 725 674
      positions and 16 seconds per move on average, and in one game a single move took over two hours.
    - Quiescence search ignores checks, so an escape from check that is not a capture is not seen.

Rating: 1521 +- 62 Elo at depth 3, from 100 games against Stockfish 1500.
"""

import random
import time
from dataclasses import dataclass

import chess

from defaults import PIECE_MIDDLEGAME_SQUARE_TABLES, PIECE_VALUE
from protocol import send


@dataclass
class MoveScore:
    move: chess.Move
    score: int
    evaluated_positions: int


NAME = "V5 Alpha-Beta Pruning Engine, position evaluation, quiescence search"
DEPTH = 3
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 10)}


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


def count_position(board: chess.Board) -> int:
    score = 0
    for piece_type in PIECE_VALUE.keys():
        for square in board.pieces(piece_type, chess.WHITE):
            score += PIECE_VALUE[piece_type] + PIECE_MIDDLEGAME_SQUARE_TABLES[piece_type][chess.square_mirror(square)]
        for square in board.pieces(piece_type, chess.BLACK):
            score -= PIECE_VALUE[piece_type] + PIECE_MIDDLEGAME_SQUARE_TABLES[piece_type][square]
    return score


def quiescence_evaluate(board: chess.Board, alpha: float, beta: float) -> tuple[float, int]:
    default_score = default_evaluate(board)
    if default_score is not None:
        return default_score, 1
    # stand pat: the side to move may decline all captures, so the current score is already reachable
    current_score = count_position(board)
    if board.turn and current_score >= beta:
        return current_score, 1
    if not board.turn and current_score <= alpha:
        return current_score, 1
    evaluated_positions_total = 1
    captures = list(board.generate_legal_captures())
    if board.turn:
        best_score = current_score
        alpha = max(alpha, current_score)
        for move in captures:
            board.push(move)
            score, evaluated_positions = quiescence_evaluate(board, alpha, beta)
            evaluated_positions_total += evaluated_positions
            best_score = max(best_score, score)
            board.pop()

            alpha = max(alpha, best_score)
            if alpha >= beta:
                break
        return best_score, evaluated_positions_total
    else:
        best_score = current_score
        beta = min(beta, current_score)
        for move in captures:
            board.push(move)
            score, evaluated_positions = quiescence_evaluate(board, alpha, beta)
            evaluated_positions_total += evaluated_positions
            best_score = min(best_score, score)
            board.pop()

            beta = min(beta, best_score)
            if beta <= alpha:
                break
        return best_score, evaluated_positions_total


def alpha_beta(board: chess.Board, depth: int, alpha: float, beta: float) -> tuple[float, int]:
    default_score = default_evaluate(board)
    if default_score is not None:
        return default_score, 1
    if depth == 0:
        return quiescence_evaluate(board, alpha, beta)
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
