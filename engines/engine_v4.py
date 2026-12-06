"""V4: piece-square tables.

The same alpha-beta search as v3 with an evaluation that knows where pieces belong.

What changed since v3
    - Every piece gets a bonus or a penalty for the square it stands on, taken from the piece-square tables of the
      Simplified Evaluation Function (https://www.chessprogramming.org/Simplified_Evaluation_Function), see
      `defaults.py`. Knights want the centre and hate the rim, pawns are worth more the further they advance, the king
      wants to stay castled behind its pawns, rooks like the seventh rank.
    - Material values come from the same source: pawn 100, knight 320, bishop 330, rook 500, queen 900. The king's 20000
      cancels out, both sides always have one.
    - `Depth` goes from 1 to 10.

Search
    Alpha-beta with the bounds shared between root moves, moves shuffled before the search (see v3).

Evaluation
    Material plus the piece-square table bonus of every piece, from White's side in centipawns. The tables are written
    from White's point of view, so a white piece is looked up on the mirrored square. Checkmate is +-1000000, a draw is
    +-50 against the side that made it.

Known weaknesses
    - Horizon effect: the search stops after a fixed number of plies even in the middle of a capture sequence. With
      an odd depth the engine moves last, so it happily takes a defended pawn with its queen because it does not see
      the recapture; with an even depth it is too pessimistic.
    - The king uses the middlegame table all game long, so in the endgame it hides in the corner instead of
      helping its pawns.

Rating: 1235 +- 63 Elo at depth 3 and 1455 +- 65 Elo at depth 4, from 100 games each against Stockfish 1320.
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


NAME = "V4 Alpha-Beta Pruning Engine, no repetition + random shuffle"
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


def alpha_beta(board: chess.Board, depth: int, alpha: float, beta: float) -> tuple[float, int]:
    default_score = default_evaluate(board)
    if default_score is not None:
        return default_score, 1
    if depth == 0:
        return count_position(board), 1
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
