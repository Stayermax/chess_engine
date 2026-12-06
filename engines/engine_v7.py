"""V7: endgame tactics.

The same search as v6 with an evaluation that knows how to play and finish an endgame.

What changed since v6
    - Mate distance. A mate is worth 1000000 minus the plies played so far, so a faster mate scores higher:
      `-1000000 + board.ply() if board.turn else 1000000 - board.ply()`. The engine no longer postpones a mate it sees,
      and the side being mated delays it as long as it can.
    - Tapered evaluation. Every piece has a middlegame and an endgame piece-square table, and the score blends them by
      the game phase: `(middlegame * phase + endgame * (24 - phase)) / 24`. The phase (`game_phase`) counts the pieces
      of both sides left on the board, knights and bishops 1, rooks 2, queens 4: 24 at the start, 0 with only kings and
      pawns. So far only the king has a separate endgame table, which sends it to the centre once the pieces are traded,
      instead of hiding it in the corner; the phase moves the king gradually, not in one jump.
    - Mop-up evaluation. With little material left (phase below 10) and a material lead above 400, the stronger side
      gets `10 * distance of the weak king from the centre + 4 * (14 - Manhattan distance between the kings)`. It drives
      the lone king to the edge and brings the own king next to it, which a depth-3 search cannot find on its own: v6
      could not mate with king and queen or king and rook against a lone king, v7 does it in 12 and 16 moves against
      the full-strength Stockfish.

Search
    Alpha-beta to `DEPTH` plies with the bounds shared between root moves (see v3), then quiescence search over
    captures with stand pat (see v5), both in MVV-LVA order (see v6).

Evaluation
    Material plus tapered piece-square tables from White's side in centipawns, plus the mop-up bonus in won endgames.
    Checkmate is +-(1000000 - plies played), a draw is +-50 against the side that made it.

Known weaknesses
    - Pawns, knights, bishops, rooks and queens still use the same table in the middlegame and the endgame, so passed
      pawns are not pushed harder when the board empties.
    - Quiet moves are searched in random order, and every move starts the search from scratch: no opening book, no
      iterative deepening, no transposition table.

Rating: 1574 +- 70 Elo at depth 3, from 100 games against Stockfish 1500 (v6 scores 1497 +- 69 under the same rules).
1651 +- 68 Elo at depth 5 under PyPy, from 100 games against Stockfish 1700.
"""

import random
import time
from dataclasses import dataclass

import chess

from defaults import PIECE_MIDDLEGAME_SQUARE_TABLES, PIECE_ENDGAME_SQUARE_TABLES, PIECE_VALUE
from protocol import send


@dataclass
class MoveScore:
    move: chess.Move
    score: int
    evaluated_positions: int


NAME = "V7 Endgame tactics"
DEPTH = 3
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 10)}


def default_evaluate(board: chess.Board) -> int | None:
    """Score of a finished game, or None if the game goes on.

    A draw is half a pawn in favour of the side to move, that is against the side that has just made the drawing move.
    """
    
    if board.is_checkmate():
        return -1000000 + board.ply() if board.turn else 1000000 - board.ply()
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


def game_phase(board: chess.Board) -> int:
    """24 at the start of the game, 0 when only kings and pawns are left.

    Knights and bishops of both sides count 1, rooks 2, queens 4; pawns and kings do not count.
    Capped at 24, because promotions can bring more pieces than at the start.
    """
    phase = (
        chess.popcount(board.knights | board.bishops)
        + 2 * chess.popcount(board.rooks)
        + 4 * chess.popcount(board.queens)
    )
    return min(phase, 24)

def center_distance_score(square: chess.Square) -> int:
    file, rank = chess.square_file(square), chess.square_rank(square)
    center_distance = max(3 - file, file - 4) + max(3 - rank, rank - 4)
    return center_distance

def count_position(board: chess.Board) -> int:
    score = 0
    pieces_only_score = 0
    phase = game_phase(board)
    for piece_type in PIECE_VALUE.keys():
        for square in board.pieces(piece_type, chess.WHITE):
            score += PIECE_VALUE[piece_type] + (PIECE_MIDDLEGAME_SQUARE_TABLES[piece_type][chess.square_mirror(square)]*phase + PIECE_ENDGAME_SQUARE_TABLES[piece_type][chess.square_mirror(square)]*(24 - phase)) / 24
            pieces_only_score += PIECE_VALUE[piece_type]
        for square in board.pieces(piece_type, chess.BLACK):
            score -= PIECE_VALUE[piece_type] + (PIECE_MIDDLEGAME_SQUARE_TABLES[piece_type][square]*phase + PIECE_ENDGAME_SQUARE_TABLES[piece_type][square]*(24 - phase)) / 24
            pieces_only_score -= PIECE_VALUE[piece_type]
    
    if phase < 10 and abs(pieces_only_score) > 400:
        strong = chess.WHITE if pieces_only_score > 0 else chess.BLACK
        strong_king, weak_king = board.king(strong), board.king(not strong)
        bonus_king_score = 10 * center_distance_score(weak_king) + 4 * (14 - chess.square_manhattan_distance(strong_king, weak_king))
        if strong == chess.WHITE:
            score += bonus_king_score
        else:
            score -= bonus_king_score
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
