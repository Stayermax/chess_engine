"""Play many games between two UCI engines at once and report how the first one scored.

Usage:
    uv run python match.py current v3 --games 32 --depth 3
    uv run python match.py current stockfish --depth 3 --second-movetime 0.5 \
        --second-option UCI_LimitStrength=true --second-option UCI_Elo=1320 --second-elo 1320

An engine is "current" (engine.sh of this repository), a version name such as "v3"
(engine.sh in ../Chess engines/versions/v3), a path to any UCI launcher script such as
opponents/greedy.sh, or a program on PATH such as stockfish.

Every opening from OPENINGS is played twice, once with each color, so neither engine gets
the easier side more often. The Elo difference is estimated from the score; the margin is a
95% interval, so "+40 ± 60" still means the engines may be equally strong.
"""

import argparse
import logging
import math
import os
import shutil
import time
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import chess
import chess.engine
import chess.pgn
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger("match")

REPOSITORY_DIR = Path(__file__).resolve().parent
VERSIONS_DIR = REPOSITORY_DIR.parent / "Chess engines" / "versions"
MATCHES_DIR = REPOSITORY_DIR.parent / "Chess engines" / "matches"

OPENINGS = [
    "e2e4 e7e5",  # open game
    "e2e4 c7c5",  # Sicilian
    "e2e4 e7e6",  # French
    "e2e4 c7c6",  # Caro-Kann
    "d2d4 d7d5",  # queen's pawn
    "d2d4 g8f6",  # Indian defences
    "c2c4 e7e5",  # English
    "g1f3 d7d5",  # Reti
]
MAX_PLIES = 400
Z_95 = 1.96


class Player(BaseModel):
    """One side of the match: which engine to start, how to configure it and how long it thinks."""

    name: str
    launcher: Path
    options: dict[str, str] = Field(default_factory=dict, description="UCI options set before the first move.")
    depth: int | None = Field(default=None, description="Depth sent with every go; None leaves it to the engine.")
    movetime: float | None = Field(default=None, description="Seconds per move; None leaves it to the engine.")

    @property
    def label(self) -> str:
        """Name the player with its options, for example "stockfish UCI_Elo=1320"."""
        return " ".join([self.name, *(f"{name}={value}" for name, value in self.options.items())])

    def limit(self) -> chess.engine.Limit:
        """Build the limit sent with every go; an empty one lets the engine use its own default."""
        return chess.engine.Limit(depth=self.depth, time=self.movetime)


class SearchStats(BaseModel):
    """How much one engine searched over its moves: how many positions and how long."""

    moves: int = 0
    seconds: float = 0.0
    nodes: int = 0
    moves_with_nodes: int = Field(default=0, description="Moves whose info line reported nodes; some engines omit it.")
    seconds_with_nodes: float = Field(default=0.0, description="Time of the moves counted in moves_with_nodes.")

    def add(self, nodes: int | None, seconds: float) -> None:
        """Count one move.

        Args:
            nodes: Positions the engine reported for the move; None when it did not report them.
            seconds: Wall-clock time the move took.
        """
        self.moves += 1
        self.seconds += seconds
        if nodes is None:
            return
        self.nodes += nodes
        self.moves_with_nodes += 1
        self.seconds_with_nodes += seconds

    def merge(self, other: "SearchStats") -> None:
        """Add the moves of another game to these ones."""
        self.moves += other.moves
        self.seconds += other.seconds
        self.nodes += other.nodes
        self.moves_with_nodes += other.moves_with_nodes
        self.seconds_with_nodes += other.seconds_with_nodes

    def average_nodes(self) -> float | None:
        """Find the average positions per move, or None when no move reported them."""
        return self.nodes / self.moves_with_nodes if self.moves_with_nodes else None

    def average_seconds(self) -> float | None:
        """Find the average seconds per move, or None when there were no moves."""
        return self.seconds / self.moves if self.moves else None

    def nodes_per_second(self) -> float | None:
        """Find the search speed, or None when no move reported nodes."""
        return self.nodes / self.seconds_with_nodes if self.seconds_with_nodes else None

    def summary(self) -> str:
        """Describe the search in one line, for example "12345 nodes/move, 0.42 s/move, 29393 nodes/s"."""
        nodes, seconds, speed = self.average_nodes(), self.average_seconds(), self.nodes_per_second()
        nodes_text = "nodes unknown" if nodes is None else f"{nodes:.0f} nodes/move"
        seconds_text = "no moves" if seconds is None else f"{seconds:.2f} s/move"
        speed_text = "" if speed is None else f", {speed:.0f} nodes/s"
        return f"{nodes_text}, {seconds_text}{speed_text} over {self.moves} moves"


class _Side(BaseModel):
    """One color in a running game: its engine process, how long it thinks and what it searched so far."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    engine: chess.engine.SimpleEngine
    limit: chess.engine.Limit
    stats: SearchStats


class MatchScore(BaseModel):
    """Wins, draws and losses of the first engine against the second."""

    wins: int = 0
    draws: int = 0
    losses: int = 0
    plies: int = Field(default=0, description="Half-moves of all finished games, the opening moves included.")

    @property
    def games(self) -> int:
        """Count the finished games."""
        return self.wins + self.draws + self.losses

    def add(self, points: float, plies: int) -> None:
        """Count one finished game.

        Args:
            points: What the first engine got: 1 for a win, 0.5 for a draw, 0 for a loss.
            plies: How many half-moves the game lasted.
        """
        self.plies += plies
        if points == 1:
            self.wins += 1
        elif points == 0:
            self.losses += 1
        else:
            self.draws += 1

    def elo_difference(self) -> float | None:
        """Estimate by how many Elo points the first engine is stronger.

        Returns:
            The estimate, or None when there are no games or one side won every game,
            because then the difference could be anything.
        """
        if self.games == 0:
            return None
        score = self._score()
        if not 0 < score < 1:
            return None
        return _elo_from_score(score)

    def elo_margin(self) -> float | None:
        """Find the half-width of the 95% interval around the Elo difference.

        Returns:
            The margin, or None when there are no games or the interval reaches 0% or 100%.
        """
        if self.games == 0:
            return None
        score = self._score()
        variance = (
            self.wins * (1 - score) ** 2 + self.draws * (0.5 - score) ** 2 + self.losses * score**2
        ) / self.games
        spread = Z_95 * math.sqrt(variance / self.games)
        low, high = score - spread, score + spread
        if low <= 0 or high >= 1:
            return None
        return (_elo_from_score(high) - _elo_from_score(low)) / 2

    def average_plies(self) -> float | None:
        """Find how many half-moves a game lasts on average, or None when there are no games."""
        return self.plies / self.games if self.games else None

    def summary(self) -> str:
        """Describe the score in one line, for example "+9 =3 -4 (66%), Elo +115 ± 170, 92 plies/game"."""
        elo, margin, plies = self.elo_difference(), self.elo_margin(), self.average_plies()
        elo_text = "unknown" if elo is None else f"{round(elo):+d}"
        margin_text = " ± ?" if margin is None else f" ± {round(margin)}"
        plies_text = "" if plies is None else f", {plies:.0f} plies/game"
        percent = 0 if self.games == 0 else 100 * self._score()
        return f"+{self.wins} ={self.draws} -{self.losses} ({percent:.0f}%), Elo {elo_text}{margin_text}{plies_text}"

    def _score(self) -> float:
        """Find the share of points the first engine got, from 0 to 1."""
        return (self.wins + self.draws / 2) / self.games


def main() -> None:
    """Parse the command line, play the match and print the final score."""
    parser = argparse.ArgumentParser(description="Play many games between two UCI engines in parallel.")
    parser.add_argument("first", help='engine under test: "current", a version such as "v3", or a launcher path')
    parser.add_argument("second", help="its opponent, in the same form")
    parser.add_argument("--games", type=int, default=2 * len(OPENINGS), help="number of games (default: %(default)s)")
    parser.add_argument("--depth", type=int, help="search depth for both engines (default: each engine's own DEPTH)")
    parser.add_argument("--movetime", type=float, help="seconds per move for both engines")
    for side in ("first", "second"):
        parser.add_argument(f"--{side}-depth", type=int, help=f"search depth of the {side} engine (default: --depth)")
        parser.add_argument(f"--{side}-movetime", type=float, help=f"seconds per move of the {side} engine")
        parser.add_argument(
            f"--{side}-option",
            action="append",
            default=[],
            metavar="NAME=VALUE",
            help=f"UCI option of the {side} engine",
        )
    parser.add_argument("--second-elo", type=float, help="known rating of the second engine, to estimate the first's")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=max(1, (os.cpu_count() or 2) - 2),
        help="games played at the same time (default: %(default)s)",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    # our engines print non-UCI lines such as "Top 3 moves", and python-chess warns about each of them
    logging.getLogger("chess.engine").setLevel(logging.ERROR)

    players = (_build_player(args, "first"), _build_player(args, "second"))
    score, stats = run_match(players, args.games, args.concurrency)
    print(f"\n{players[0].label} vs {players[1].label}: {score.summary()}")
    for player, player_stats in zip(players, stats):
        print(f"{player.label}: {player_stats.summary()}")
    elo = score.elo_difference()
    if args.second_elo is not None and elo is not None:
        print(f"{args.first} rating ≈ {args.second_elo + elo:.0f}")


def _build_player(args: argparse.Namespace, side: str) -> Player:
    """Collect the settings of one side from the command line.

    Args:
        args: Parsed command line.
        side: "first" or "second".

    Returns:
        The player; its own depth and move time win over the shared --depth and --movetime.
    """
    name = getattr(args, side)
    side_depth, side_movetime = getattr(args, f"{side}_depth"), getattr(args, f"{side}_movetime")
    return Player(
        name=name,
        launcher=find_launcher(name),
        options=dict(parse_option(text) for text in getattr(args, f"{side}_option")),
        depth=side_depth if side_depth is not None else args.depth,
        movetime=side_movetime if side_movetime is not None else args.movetime,
    )


def parse_option(text: str) -> tuple[str, str]:
    """Split a command line option such as "UCI_Elo=1320" into its name and value.

    Args:
        text: Option in the form NAME=VALUE; the name may contain spaces, as in "Skill Level=0".

    Returns:
        The name and the value, both as text; python-chess converts the value to the option's type.

    Raises:
        ValueError: When there is no "=".
    """
    name, separator, value = text.partition("=")
    if not separator:
        raise ValueError(f'engine option "{text}" must look like NAME=VALUE')
    return name, value


def run_match(
    players: tuple[Player, Player], games: int, concurrency: int
) -> tuple[MatchScore, tuple[SearchStats, SearchStats]]:
    """Play the games in parallel and save them all to one PGN file in MATCHES_DIR.

    Args:
        players: Engine under test and its opponent.
        games: Number of games.
        concurrency: Games played at the same time.

    Returns:
        The score of the first engine, and how much each engine searched over the whole match.
    """
    first, second = players
    MATCHES_DIR.mkdir(parents=True, exist_ok=True)
    pgn_path = MATCHES_DIR / f"{first.name}-vs-{second.name}-{datetime.now():%Y%m%d-%H%M%S}.pgn"
    logger.info(
        "match started first=%s limit=%s second=%s limit=%s games=%d concurrency=%d",
        first.label,
        first.limit(),
        second.label,
        second.limit(),
        games,
        concurrency,
    )

    score = MatchScore()
    stats = (SearchStats(), SearchStats())
    with ThreadPoolExecutor(max_workers=concurrency) as pool, pgn_path.open("w", encoding="utf-8") as pgn_file:
        futures: dict[Future[tuple[chess.pgn.Game, tuple[SearchStats, SearchStats]]], int] = {
            pool.submit(play_game, game_index, players): game_index for game_index in range(games)
        }
        for future in as_completed(futures):
            game, game_stats = future.result()
            for match_stats, one_game_stats in zip(stats, game_stats):
                match_stats.merge(one_game_stats)
            _, first_is_white = schedule_game(futures[future])
            score.add(points_for_first(game.headers["Result"], first_is_white), game.end().ply())
            print(game, file=pgn_file, end="\n\n", flush=True)
            logger.info(
                "game %d/%d: %s - %s %s, %s after %d plies | %s",
                score.games,
                games,
                game.headers["White"],
                game.headers["Black"],
                game.headers["Result"],
                game.headers["Termination"],
                game.end().ply(),
                score.summary(),
            )
    logger.info("match finished first=%s second=%s pgn=%s", first.label, second.label, pgn_path)
    return score, stats


def find_launcher(engine: str) -> Path:
    """Find the script or program that starts an engine.

    Args:
        engine: "current", a version name such as "v3", a path to a launcher script, or a program on PATH.

    Returns:
        Absolute path of the launcher.

    Raises:
        FileNotFoundError: When the engine is none of these.
    """
    if engine == "current":
        return REPOSITORY_DIR / "engine.sh"
    path = Path(engine)
    if path.is_file():
        return path.resolve()
    launcher = VERSIONS_DIR / engine / "engine.sh"
    if launcher.is_file():
        return launcher
    program = shutil.which(engine)
    if program is not None:
        return Path(program)
    raise FileNotFoundError(f'"{engine}" is not "current", a launcher, a version in {VERSIONS_DIR}, or on PATH')


def schedule_game(game_index: int) -> tuple[str, bool]:
    """Find the opening of a game and whether the first engine plays it as White.

    Games come in pairs: game 0 and game 1 share the first opening with colors swapped.

    Args:
        game_index: Number of the game, starting from 0.

    Returns:
        The opening moves in UCI notation, and True when the first engine is White.
    """
    return OPENINGS[game_index // 2 % len(OPENINGS)], game_index % 2 == 0


def play_game(
    game_index: int, players: tuple[Player, Player]
) -> tuple[chess.pgn.Game, tuple[SearchStats, SearchStats]]:
    """Play one game from its scheduled opening, each engine in its own fresh process.

    Args:
        game_index: Number of the game, starting from 0.
        players: Engine under test and its opponent.

    Returns:
        The game with the result and the reason it ended in its headers, and how much the first
        and the second engine searched in it.
    """
    opening, first_is_white = schedule_game(game_index)
    white, black = players if first_is_white else players[::-1]
    first_stats, second_stats = SearchStats(), SearchStats()
    white_stats, black_stats = (first_stats, second_stats) if first_is_white else (second_stats, first_stats)
    board = chess.Board()
    for move in opening.split():
        board.push_uci(move)

    with (
        chess.engine.SimpleEngine.popen_uci(str(white.launcher)) as white_engine,
        chess.engine.SimpleEngine.popen_uci(str(black.launcher)) as black_engine,
    ):
        white_engine.configure(white.options)
        black_engine.configure(black.options)
        result, termination = _play_until_end(
            board,
            {
                chess.WHITE: _Side(engine=white_engine, limit=white.limit(), stats=white_stats),
                chess.BLACK: _Side(engine=black_engine, limit=black.limit(), stats=black_stats),
            },
        )

    game = chess.pgn.Game.from_board(board)
    game.headers.update(
        Event=f"{players[0].label} vs {players[1].label}",
        Round=str(game_index + 1),
        White=white.label,
        Black=black.label,
        Result=result,
        Termination=termination,
    )
    return game, (first_stats, second_stats)


def _play_until_end(board: chess.Board, sides: dict[chess.Color, _Side]) -> tuple[str, str]:
    """Let the engines move in turn until the game is over, counting how much each one searched.

    An engine that crashes or returns no move loses the game. After MAX_PLIES the game is a draw.

    Args:
        board: Position to play from; the moves are pushed onto it.
        sides: Engine, limit and search statistics of each color.

    Returns:
        The PGN result such as "1-0", and why the game ended such as "checkmate".
    """
    loss_for_side_to_move = {chess.WHITE: "0-1", chess.BLACK: "1-0"}
    while board.ply() < MAX_PLIES:
        end = game_end(board)
        if end is not None:
            return end
        side = sides[board.turn]
        try:
            start = time.perf_counter()
            played = side.engine.play(board, side.limit, info=chess.engine.INFO_ALL)
            side.stats.add(played.info.get("nodes"), time.perf_counter() - start)
        except chess.engine.EngineError as error:
            logger.warning("engine failed, game forfeited side=%s error=%s", chess.COLOR_NAMES[board.turn], error)
            return loss_for_side_to_move[board.turn], "engine error"
        if played.move is None:
            logger.warning("engine returned no move, game forfeited side=%s", chess.COLOR_NAMES[board.turn])
            return loss_for_side_to_move[board.turn], "no move"
        board.push(played.move)
    return "1/2-1/2", "max plies"


def game_end(board: chess.Board) -> tuple[str, str] | None:
    """Tell whether the game is over in the current position.

    Threefold repetition and the fifty-move rule end the game only once they have happened on the board.
    `board.outcome(claim_draw=True)` would also end it when the side to move merely could reach them with its next
    move, which cuts short won endgames where the winning side repeats a position once on its way to mate.

    Args:
        board: Position with the moves that led to it, which repetitions are counted from.

    Returns:
        The PGN result and why the game ended, such as ("1/2-1/2", "threefold_repetition"), or None if it goes on.
    """
    outcome = board.outcome()
    if outcome is not None:
        return outcome.result(), outcome.termination.name.lower()
    if board.is_repetition(3):
        return "1/2-1/2", chess.Termination.THREEFOLD_REPETITION.name.lower()
    if board.is_fifty_moves():
        return "1/2-1/2", chess.Termination.FIFTY_MOVES.name.lower()
    return None


def points_for_first(result: str, first_is_white: bool) -> float:
    """Convert a PGN result into the points of the first engine.

    Args:
        result: "1-0", "0-1" or "1/2-1/2".
        first_is_white: Whether the first engine played White.

    Returns:
        1 for a win, 0.5 for a draw, 0 for a loss.
    """
    if result == "1/2-1/2":
        return 0.5
    white_won = result == "1-0"
    return 1.0 if white_won == first_is_white else 0.0


def _elo_from_score(score: float) -> float:
    """Convert an expected score into an Elo difference, for example 0.64 into +100.

    Args:
        score: Share of points, strictly between 0 and 1.

    Returns:
        How many Elo points stronger a player with this expected score is.
    """
    return -400 * math.log10(1 / score - 1)


if __name__ == "__main__":
    main()
