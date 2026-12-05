import time
import chess
import random
from protocol import send
from dataclasses import dataclass

from chess import Move
# random.seed(179) # for reproducibility, but for real engines we have to be non-deterministic

from defaults import PIECE_SQUARE_TABLES, PIECE_VALUE

@dataclass
class MoveScore:
    move: chess.Move
    score: int
    evaluated_positions: int

NAME = "V6 Alpha-Beta Pruning Engine, position evaluation, quiescence search, MVV-LVA"
DEPTH = 3
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 10)}

### POSITION EVALUATION FUNCTIONS ###
### Default evaluate
def default_evaluate(board: chess.Board) -> int:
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

### V1: Count material
def count_material(board: chess.Board) -> int:
    score = 0
    for piece_type in PIECE_VALUE.keys():
        for position_enc in board.pieces(piece_type, True):
            score += PIECE_VALUE[piece_type]
        for position_enc in board.pieces(piece_type, False):
            score -= PIECE_VALUE[piece_type]
    return score

### V2: Count material and position
def count_position(board: chess.Board) -> int:
    score = 0
    for piece_type in PIECE_VALUE.keys():
        for square in board.pieces(piece_type, chess.WHITE):
            score += PIECE_VALUE[piece_type] + PIECE_SQUARE_TABLES[piece_type][chess.square_mirror(square)]
        for square in board.pieces(piece_type, chess.BLACK):
            score -= PIECE_VALUE[piece_type] + PIECE_SQUARE_TABLES[piece_type][square]
    return score

### V4: NN eval
def nn_evaluate(board: chess.Board) -> int:
    pass

### V4: Count material and position
    # account for forks
    # account for rank of pawns and pieces
    # account for pins 
    # account for checks
    # account for castling
    # account for promotion
    pass


### FUTURE POSITION EVALUATION FUNCTIONS ###
### V1: Minimax
def minmax(board: chess.Board, depth: int) -> [int, int]:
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

### V2: Alpha-Beta Pruning
def alpha_beta(board: chess.Board, depth: int, alpha: int, beta: int) -> [int, int]:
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


### V3: Alpha-Beta Pruning with quiescence search
def quiescence_evaluate(board: chess.Board, alpha: int, beta: int) -> [int, int]:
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

def alpha_beta_quiescence(board: chess.Board, depth: int, alpha: int, beta: int) -> [int, int]:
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
            score, evaluated_positions = alpha_beta_quiescence(board, depth - 1, alpha, beta)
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
            score, evaluated_positions = alpha_beta_quiescence(board, depth - 1, alpha, beta)
            evaluated_positions_total += evaluated_positions
            best_score = min(best_score, score)
            board.pop()
    
            beta = min(beta, best_score)
            if beta <= alpha:
                break
        return best_score, evaluated_positions_total


### V4: Alpha-Beta Pruning with quiescence search + MVV-LVA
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

def mvv_lva_quiescence_evaluate(board: chess.Board, alpha: int, beta: int) -> [int, int]:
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
            score, evaluated_positions = mvv_lva_quiescence_evaluate(board, alpha, beta)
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
            score, evaluated_positions = mvv_lva_quiescence_evaluate(board, alpha, beta)
            evaluated_positions_total += evaluated_positions
            best_score = min(best_score, score)
            board.pop()
    
            beta = min(beta, best_score)
            if beta <= alpha:
                break
        return best_score, evaluated_positions_total

def alpha_beta_quiescence_mvv_lva(board: chess.Board, depth: int, alpha: int, beta: int) -> [int, int]:
    default_score = default_evaluate(board)
    if default_score is not None:
        return default_score, 1
    if depth == 0:
        return mvv_lva_quiescence_evaluate(board, alpha, beta)
    evaluated_positions_total = 0
    sorted_moves = sort_moves(board)
    if board.turn:
        best_score = -float('inf')
        for move in sorted_moves:
            board.push(move)
            score, evaluated_positions = alpha_beta_quiescence_mvv_lva(board, depth - 1, alpha, beta)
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
            score, evaluated_positions = alpha_beta_quiescence_mvv_lva(board, depth - 1, alpha, beta)
            evaluated_positions_total += evaluated_positions
            best_score = min(best_score, score)
            board.pop()
    
            beta = min(beta, best_score)
            if beta <= alpha:
                break
        return best_score, evaluated_positions_total

### BOARD EVALUATION FUNCTIONS ###
### V1: Count material
def evaluate_v1(board: chess.Board) -> [list[MoveScore], int]:
    move_scores = []
    evaluated_positions_total = 0
    moves = list[Move](board.legal_moves)
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    for move in moves:
        board.push(move)
        move_score = default_evaluate(board)
        if move_score is None:
            move_score = count_material(board)
        move_scores.append(MoveScore(move, move_score, 1))
        board.pop()
    evaluated_positions_total = sum(move.evaluated_positions for move in move_scores)
    move_scores.sort(key=lambda x: x.score, reverse=board.turn)
    return move_scores, evaluated_positions_total

### V2: Classic Minimax
def evaluate_v2(board: chess.Board) -> [list[MoveScore], int]:
    move_scores = []
    evaluated_positions_total = 0
    moves = list[Move](board.legal_moves)
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    for move in moves:
        board.push(move)
        move_score, evaluated_positions = minmax(board, DEPTH-1)
        move_scores.append(MoveScore(move, move_score, evaluated_positions))
        evaluated_positions_total += evaluated_positions
        board.pop()
    evaluated_positions_total = sum(move.evaluated_positions for move in move_scores)

    random.shuffle(move_scores)
    move_scores.sort(key=lambda x: x.score, reverse=board.turn)
    return move_scores, evaluated_positions_total


### V3: Alpha-Beta Pruning
def evaluate_v3(board: chess.Board) -> [int, int]:
    move_scores = []
    evaluated_positions_total = 0
    moves = list[Move](board.legal_moves)
    # shuffle before searching, not after: only the first move to reach the best score has an exact score,
    # later moves cut off by alpha/beta may return a bound that merely ties it
    random.shuffle(moves)
    alpha, beta = -float('inf'), float('inf')
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    for move in moves:
        board.push(move)
        move_score, evaluated_positions = alpha_beta(board, DEPTH-1, alpha, beta)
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

### V4: Alpha-Beta Pruning with quiescence search
def evaluate_v4(board: chess.Board) -> [int, int]:
    move_scores = []
    evaluated_positions_total = 0
    moves = list[Move](board.legal_moves)
    # shuffle before searching, not after: only the first move to reach the best score has an exact score,
    # later moves cut off by alpha/beta may return a bound that merely ties it
    random.shuffle(moves)
    alpha, beta = -float('inf'), float('inf')
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    for move in moves:
        board.push(move)
        move_score, evaluated_positions = alpha_beta_quiescence(board, DEPTH-1, alpha, beta)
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

### V5: Alpha-Beta Pruning with quiescence search and mvv-lva
def evaluate_v5(board: chess.Board) -> [int, int]:
    move_scores = []
    evaluated_positions_total = 0
    moves = list[Move](board.legal_moves)
    # shuffle before searching, not after: only the first move to reach the best score has an exact score,
    # later moves cut off by alpha/beta may return a bound that merely ties it
    random.shuffle(moves)
    # stable sort: captures go first, the shuffled order survives among moves with equal keys
    moves.sort(key=lambda move: mvv_lva(board, move), reverse=True)
    alpha, beta = -float('inf'), float('inf')
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    for move in moves:
        board.push(move)
        move_score, evaluated_positions = alpha_beta_quiescence_mvv_lva(board, DEPTH-1, alpha, beta)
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
    move_scores, evaluated_positions_total = evaluate_v5(board)
    end = time.perf_counter()
    send(f"Evaluated {evaluated_positions_total} positions in {round(end - start, 2)} seconds")
    send(f"Top 3 moves: {[f"{move.move.uci()}: {move.score}, {move.evaluated_positions}" for move in move_scores[:3]]}")
    best = move_scores[0]
    score_for_side_to_move = best.score if board.turn == chess.WHITE else -best.score
    elapsed_ms = int((end - start) * 1000)
    send(f"info depth {DEPTH} score cp {int(score_for_side_to_move)} nodes {evaluated_positions_total} time {elapsed_ms} pv {best.move.uci()}")
    return move_scores[0].move
