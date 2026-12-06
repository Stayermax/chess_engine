"""V6: MVV-LVA move ordering.

The same search and evaluation as v5, with moves searched in a smart order instead of a random one.

What changed since v5
    - MVV-LVA (Most Valuable Victim, Least Valuable Attacker). Before searching, the moves are sorted by
      `10 * victim - attacker`, with pieces numbered pawn 1 to king 6: taking a queen with a pawn comes first, taking
      a pawn with a queen comes last among the captures, quiet moves go after all captures. A promotion adds
      `10 * promoted piece`, so promoting to a queen is tried early. En passant takes a pawn that is not on the target
      square, so its victim is a pawn by definition.
    - Moves are ordered in quiescence search, inside alpha-beta and at the root. At the root the moves are shuffled
      first and then stably sorted, so moves with the same key keep a random order.
    - Ordering never changes the result of the search, only how fast alpha-beta finds a good move and cuts the rest:
      v6 plays like v5 but evaluates about 150 times fewer positions, 4 792 per move instead of 725 674.

Search
    Alpha-beta to `DEPTH` plies with the bounds shared between root moves (see v3), then quiescence search over
    captures with stand pat (see v5), both in MVV-LVA order.

Evaluation
    Material plus piece-square tables from White's side in centipawns (see v4). Checkmate is +-1000000, a draw is +-50
    against the side that made it.

Known weaknesses
    - A mate in 1 and a mate in 5 score the same, so the engine may postpone a mate it sees.
    - The king uses the middlegame table in the endgame, and there is no plan for mating a lone king, so won endgames
      drag on: games last about 96 plies.
    - Quiet moves are searched in random order.

Rating: 1507 +- 65 Elo at depth 3 and 1521 +- 61 Elo at depth 4, from 100 games each against Stockfish 1500.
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


NAME = "V6 Alpha-Beta Pruning Engine, position evaluation, quiescence search, MVV-LVA"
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


def mvv_lva(board: chess.Board, move: chess.Move) -> int:
    score = 0
    if move.promotion:
        score += 10*move.promotion
    if board.is_capture(move):
        # en passant lands on an empty square, the captured pawn stands next to it
        victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
        attacker = board.piece_type_at(move.from_square)
        score += 10*victim - attacker
    return score


def quiescence_sort_moves(board: chess.Board) -> list[chess.Move]:
    return sorted(board.generate_legal_captures(), key=lambda move: mvv_lva(board, move), reverse=True)


def sort_moves(board: chess.Board) -> list[chess.Move]:
    return sorted(board.legal_moves, key=lambda move: mvv_lva(board, move), reverse=True)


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
    sorted_moves = quiescence_sort_moves(board)
    if board.turn:
        best_score = current_score
        alpha = max(alpha, current_score)
        for move in sorted_moves:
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
        for move in sorted_moves:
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
    sorted_moves = sort_moves(board)
    if board.turn:
        best_score = -float('inf')
        for move in sorted_moves:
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
        for move in sorted_moves:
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
    # stable sort: captures go first, the shuffled order survives among moves with equal keys
    moves.sort(key=lambda move: mvv_lva(board, move), reverse=True)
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
