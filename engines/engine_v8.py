"""V8: faster evaluation.

The same search and evaluation as v7, about twice as fast: at the same depth it plays the same moves with the same
scores and searches the same positions.

What changed since v7
    - `count_position` walks the bitboards (`board.pawns & white` and so on) instead of calling `board.pieces` twelve
      times, looks squares up in tables reindexed once at import for each color instead of mirroring every square,
      counts material with `popcount`, and blends the middlegame and endgame sums by the phase once at the end instead
      of dividing by 24 for every piece. It takes a third of the time it took in v7.
    - `default_evaluate` gets told whether the side to move has a legal move: `alpha_beta` generates the moves anyway,
      and an empty list means checkmate in check and stalemate otherwise. The draw rules are checked only when they can
      apply: insufficient material only without pawns, rooks and queens, and the threefold repetition, which walks the
      whole game history, only after at least 8 plies without captures or pawn moves.
    - `alpha_beta` hands depth 0 straight to quiescence search, which checks for the end of the game itself; v7 checked
      every leaf twice.

    Dividing once also makes the scores exact: v7 sums a rounded fraction for every piece, so it can score a position
    893.6666666666679 where v8 gives 893.6666666666666, and in rare positions such a tie breaks a cutoff differently.

Search
    Alpha-beta to `DEPTH` plies with the bounds shared between root moves (see v3), then quiescence search over
    captures with stand pat (see v5), both in MVV-LVA order (see v6).

Evaluation
    Material plus tapered piece-square tables and the mop-up bonus in won endgames (see v7).
    Checkmate is +-(1000000 - plies played), a draw is +-50 against the side that made it.

Known weaknesses
    - Quiet moves are searched in random order, so alpha-beta finds a good bound late: at depth 6 a quiet middlegame
      position can take 20-30 million positions and over two minutes.
    - Every move starts the search from scratch: no iterative deepening, no transposition table.

Speed: 1.08 s and 162 445 positions per move at depth 5 under PyPy, against 2.55 s for v7 (151 000 positions per
second against 86 000). The strength is that of v7 at the same depth, 1651 +- 68 Elo at depth 5.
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


NAME = "V8 Faster evaluation"
DEPTH = 3
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 10)}


def default_evaluate(board: chess.Board, has_legal_moves: bool) -> int | None:
    """Score of a finished game, or None if the game goes on.

    The caller says whether the side to move has a legal move, because it usually generates the moves anyway.
    A draw is half a pawn in favour of the side to move, that is against the side that has just made the drawing move.
    """
    if not has_legal_moves:
        if board.is_check():
            return -1000000 + board.ply() if board.turn else 1000000 - board.ply()
        return 50 if board.turn else -50
    # a pawn, a rook or a queen is always enough material to mate
    if not (board.pawns | board.rooks | board.queens) and board.is_insufficient_material():
        return 50 if board.turn else -50
    if board.halfmove_clock >= 150:
        return 50 if board.turn else -50
    # is_repetition walks the whole game history; a position can come back no sooner than 4 plies later,
    # so a threefold repetition needs at least 8 plies without captures or pawn moves
    if board.halfmove_clock >= 8 and board.is_repetition(3):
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

def tables_by_square(tables: dict[chess.PieceType, list[int]], color: chess.Color) -> dict[chess.PieceType, list[int]]:
    """Reindex White-side piece-square tables by python-chess square numbers for one color."""
    return {
        piece_type: [table[chess.square_mirror(square) if color == chess.WHITE else square] for square in chess.SQUARES]
        for piece_type, table in tables.items()
    }


WHITE_MIDDLEGAME_TABLES = tables_by_square(PIECE_MIDDLEGAME_SQUARE_TABLES, chess.WHITE)
WHITE_ENDGAME_TABLES = tables_by_square(PIECE_ENDGAME_SQUARE_TABLES, chess.WHITE)
BLACK_MIDDLEGAME_TABLES = tables_by_square(PIECE_MIDDLEGAME_SQUARE_TABLES, chess.BLACK)
BLACK_ENDGAME_TABLES = tables_by_square(PIECE_ENDGAME_SQUARE_TABLES, chess.BLACK)


def count_position(board: chess.Board) -> float:
    white, black = board.occupied_co[chess.WHITE], board.occupied_co[chess.BLACK]
    phase = game_phase(board)
    material = middlegame = endgame = 0
    for piece_type, pieces in (
        (chess.PAWN, board.pawns),
        (chess.KNIGHT, board.knights),
        (chess.BISHOP, board.bishops),
        (chess.ROOK, board.rooks),
        (chess.QUEEN, board.queens),
        (chess.KING, board.kings),
    ):
        white_pieces, black_pieces = pieces & white, pieces & black
        material += PIECE_VALUE[piece_type] * (chess.popcount(white_pieces) - chess.popcount(black_pieces))
        middlegame_table, endgame_table = WHITE_MIDDLEGAME_TABLES[piece_type], WHITE_ENDGAME_TABLES[piece_type]
        for square in chess.scan_reversed(white_pieces):
            middlegame += middlegame_table[square]
            endgame += endgame_table[square]
        middlegame_table, endgame_table = BLACK_MIDDLEGAME_TABLES[piece_type], BLACK_ENDGAME_TABLES[piece_type]
        for square in chess.scan_reversed(black_pieces):
            middlegame -= middlegame_table[square]
            endgame -= endgame_table[square]
    score = material + (middlegame * phase + endgame * (24 - phase)) / 24

    if phase < 10 and abs(material) > 400:
        strong = chess.WHITE if material > 0 else chess.BLACK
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
    default_score = default_evaluate(board, any(board.generate_legal_moves()))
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
    if depth == 0:
        return quiescence_evaluate(board, alpha, beta)
    sorted_moves = sort_moves(board)
    default_score = default_evaluate(board, bool(sorted_moves))
    if default_score is not None:
        return default_score, 1
    evaluated_positions_total = 0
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
