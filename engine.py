import random

import chess
from protocol import send
from dataclasses import dataclass
import time

@dataclass
class MoveScore:
    move: chess.Move
    score: int
    evaluated_positions: int

DEPTH = 4
NAME = "Minimax Engine"
UCI_OPTIONS = {"Depth": ("DEPTH", 1, 6)}

### EVALUATION FUNCTIONS ###
### V1: Count material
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
        for position_enc in board.pieces(piece_type, True):
            score += piece_values[piece_type]
        for position_enc in board.pieces(piece_type, False):
            score -= piece_values[piece_type]
    return score

### V2: Count material and position
def count_position(board: chess.Board) -> int:
    # account for forks
    # account for rank of pawns and pieces
    # account for pins 
    # account for checks
    # account for castling
    # account for promotion
    pass

### V3: 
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

### EVALUATION FUNCTIONS ###
### V1: Count material
def evaluate_v1(board: chess.Board) -> int:
    default_score = default_evaluate(board)
    if default_score is not None:
        return default_score
    return count_material(board)

### V2: Classic Minimax
def evaluate_v2(board: chess.Board) -> [int, int]:
    return minmax(board, DEPTH-1)


def default_evaluate(board: chess.Board) -> int:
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

def choose_move(board: chess.Board) -> chess.Move | None:
    """Return the best move for the side to move, or None if there are no legal moves."""
    moves = list(board.legal_moves)
    move_scores = []
    send(f"Evaluating {len(moves)} moves into the {DEPTH} steps future")
    evaluated_positions_total = 0
    start = time.perf_counter()
    for move in moves:
        board.push(move)
        score, evaluated_positions = evaluate_v2(board)
        evaluated_positions_total += evaluated_positions
        move_scores.append(MoveScore(move, score, evaluated_positions))
        board.pop()
    end = time.perf_counter()
    
    move_scores.sort(key=lambda x: x.score, reverse=board.turn)
    evaluated_positions_total += evaluated_positions_total
    send(f"Evaluated {evaluated_positions_total} positions in {round(end - start, 2)} seconds")
    send(f"Top 3 moves: {[f"{move.move.uci()}: {move.score}, {move.evaluated_positions}" for move in move_scores[:3]]}")
    return move_scores[0].move
