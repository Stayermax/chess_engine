# Chess engine

A chess engine in Python, written to learn how engines think. The rules come from [python-chess](https://python-chess.readthedocs.io/), the board is [En Croissant](https://encroissant.org/), and the engine talks to it over the UCI protocol. The search (minimax, then alpha-beta) and the evaluation are written by hand.

## Rating

Elo of every version at search depth 3-5:

```mermaid
xychart-beta
    title "Elo at depth"
    x-axis [v1d3, v2d3, v3d3, v4d3, v4d4, v5d3, v6d3, v6d4, v7d3, v7d5, v8d5, v9d5]
    y-axis "Elo" 800 --> 1900
    bar [950, 1028, 1008, 1235, 1455, 1521, 1507, 1521, 1574, 1651, 1778, 1831]
    line [950, 1028, 1008, 1235, 1455, 1521, 1507, 1521, 1574, 1651, 1778, 1831]
```

| Version | Depth | Elo | How it was measured |
|---|---|---|---|
| v1 | 3 | 950 ± 63 | 100 games against v2 |
| v2 | 3 | 1028 ± 50 | 100 games each against v3 and v4 |
| v3 | 3 | 1008 ± 49 | 100 games each against v2 and v4 |
| v4 | 3 | 1235 ± 63 | 100 games against Stockfish 1320 |
| v4 | 4 | 1455 ± 65 | 100 games against Stockfish 1320 |
| v5 | 3 | 1521 ± 62 | 100 games against Stockfish 1500 |
| v6 | 3 | 1507 ± 65 | 100 games against Stockfish 1500 |
| v6 | 4 | 1521 ± 61 | 100 games against Stockfish 1500 |
| v6 | 3 | 1497 ± 69 | 100 games against Stockfish 1500, real repetition rule |
| v7 | 3 | 1574 ± 70 | 100 games against Stockfish 1500, real repetition rule |
| v7 | 5 | 1651 ± 68 | 100 games against Stockfish 1700, real repetition rule, [PyPy](#pypy) |
| v8 | 5 | 1778 ± 69 | 100 games against Stockfish 1700, real repetition rule, [PyPy](#pypy) |
| v9 | 5 | 1831 ± 73 | 100 games against Stockfish 1700, real repetition rule, [PyPy](#pypy) |

The anchors are Stockfish with `UCI_LimitStrength` and `UCI_Elo` set to 1320, 1500 or 1700, whose rating is calibrated to the [CCRL](https://computerchess.org.uk/ccrl/) engine rating list, so these numbers are on the engine scale, not FIDE or Lichess. The older versions are too weak to score against Stockfish, so they are rated through matches with each other and with v4; the ratings are a weighted fit of all those matches. Margins are 95% intervals.

v2 and v3 have the same strength: at a fixed depth alpha-beta finds the same moves as minimax, only faster. Its gain shows up as the deeper search it makes affordable. The same holds for v5 and v6: move ordering does not change the result of the search, only how many positions it takes to get there.

v7, v8 and v9 at depth 5 show how wide the noise of a 100-game match is. v7 and v8 play the same moves at the same depth, yet measured 1651 and 1778, 127 Elo apart. v9 gives the best move the same score as v8, so its 1831 is within that noise of v8. It may still gain a little from ties: the evaluation is coarse, so several moves often share the best score, and where v8 plays the first of them in random order, v9 plays the one that was best at the previous depth. Telling such small differences apart takes several hundred games.

Until v7, `match.py` ended a game in a draw as soon as the side to move could reach a threefold repetition or the fifty-move rule with its next move, not only once it had happened. That cut short won endgames where the winning side repeats a position once on its way to mate. All ratings above the last two rows were measured that way. Since v7 a game ends only on a real threefold repetition or after fifty moves; v6 measured under both rules gives 1507 and 1497, the same within the margin, but its draws drop from 12 to 1 per 100 games.

## Match results

Wins, draws and losses are counted for the first engine of the match. Plies (half-moves) per game include the two opening moves set by `match.py`. Positions per move and seconds per move are averages over all moves of the version under test; `match.py` reports them since v5, so the older matches have no numbers there.

| Match | Depth | Games | Wins | Draws | Losses | Plies per game | Positions per move | Seconds per move |
|---|---|---|---|---|---|---|---|---|
| v1 vs v2 | 3 | 100 | 5 | 68 | 27 | 91 | – | – |
| v2 vs v3 | 3 | 100 | 34 | 26 | 40 | 122 | – | – |
| v2 vs v4 | 3 | 100 | 15 | 27 | 58 | 101 | – | – |
| v4 vs v3 | 3 | 100 | 66 | 33 | 1 | 114 | – | – |
| v4 vs Stockfish 1320 | 3 | 100 | 28 | 20 | 52 | 98 | – | – |
| v4 vs Stockfish 1320 | 4 | 100 | 58 | 21 | 21 | 95 | – | – |
| v5 vs Stockfish 1500 | 3 | 100 | 44 | 18 | 38 | 98 | 725 674 | 16.24 |
| v6 vs Stockfish 1500 | 3 | 100 | 45 | 12 | 43 | 96 | 4 792 | 0.12 |
| v6 vs Stockfish 1500 | 4 | 100 | 42 | 22 | 36 | 99 | 22 441 | 0.61 |
| v6 vs Stockfish 1500, real repetition rule | 3 | 100 | 49 | 1 | 50 | 99 | 4 539 | 0.12 |
| v7 vs Stockfish 1500, real repetition rule | 3 | 100 | 60 | 1 | 39 | 97 | 5 277 | 0.15 |
| v7 vs Stockfish 1700, real repetition rule, PyPy | 5 | 100 | 41 | 4 | 55 | 110 | 218 645 | 2.55 |
| v8 vs Stockfish 1700, real repetition rule, PyPy | 5 | 10 | 7 | 0 | 3 | 93 | 162 445 | 1.08 |
| v8 vs Stockfish 1700, real repetition rule, PyPy | 5 | 100 | 59 | 4 | 37 | 101 | 213 545 | 3.86 |
| v9 vs Stockfish 1700, real repetition rule, PyPy | 5 | 100 | 66 | 4 | 30 | 97 | 77 963 | 0.63 |

Games last about 100 plies (50 moves) whatever the versions. Up to v6 the engines could not finish a won endgame quickly, and under the old draw rule many such games ended in threefold repetition instead. With the real rule nearly every game is played out to mate, which keeps them long even though v7 mates a lone king in 12 to 16 moves. v5 searches 725 674 positions per move on average because quiescence search without move ordering explodes in positions with many captures: in one game a single move ran for over two hours and was stopped, which counts as a loss. MVV-LVA in v6 cuts that to 4 792 positions per move, so the 100 games against Stockfish took 4 minutes instead of hours. v8 plays the same moves as v7 at the same depth, so its 10 games only measure speed: a move takes 1.08 s instead of 2.55 s. Its 100 games ran while the machine was busy with other work, so their 3.86 s per move is not comparable; both sides search to a fixed depth, so the load slows the games down without changing their result. v9 searches a third of the positions of v7 at depth 5 and takes 0.63 s per move, so its 100 games took 8 minutes.

## Versions

| Version | What changed |
|---|---|
| [v1](engines/engine_v1.py) | Minimax over material count |
| [v2](engines/engine_v2.py) | Draw penalty, threefold repetition check, random choice among equal moves |
| [v3](engines/engine_v3.py) | Alpha-beta pruning, scores in centipawns, UCI `info` line |
| [v4](engines/engine_v4.py) | Piece-square tables from the [Simplified Evaluation Function](https://www.chessprogramming.org/Simplified_Evaluation_Function) |
| [v5](engines/engine_v5.py) | Quiescence search: at depth 0 captures are searched until the position is quiet |
| [v6](engines/engine_v6.py) | MVV-LVA move ordering: captures of the most valuable victim with the cheapest attacker are searched first |
| [v7](engines/engine_v7.py) | Mate distance, tapered evaluation with an endgame king table, mop-up evaluation that drives a lone king to the edge |
| [v8](engines/engine_v8.py) | Twice as fast evaluation and end-of-game checks, the same moves as v7 |

Each version is one self-contained file in [`engines/`](engines) with only the code that version plays with, and a description at the top: what changed, how the search and the evaluation work, known weaknesses and the rating. `main.py` plays the latest one, set in `DEFAULT_PLAYER`.

Every released version is also a git tag (`v1`, `v2`, …) and is checked out next to this repository in `../Chess engines/versions/<tag>`, so old versions can still play in matches. `current` means the code in this repository, which may already be ahead of the last tag.

## Setup

```bash
uv sync
```

In En Croissant, add a local engine and point it to `engine.sh`. The search depth is the `Depth` option: set it in the engine settings, or pick a depth in analysis mode.

### PyPy

The same code runs under [PyPy](https://pypy.org/), whose JIT compiler makes the search 1.5 to 3 times faster the deeper it goes, about one extra ply for the same time. PyPy is at Python 3.11 while the project asks for 3.12, so it gets its own environment with only python-chess:

```bash
uv venv --python pypy@3.11 .venv-pypy
uv pip install --python .venv-pypy/bin/python chess
```

Then use `engine-pypy.sh` instead of `engine.sh`, in En Croissant or in `match.py`:

```bash
uv run python match.py engine-pypy.sh stockfish --games 100 --first-depth 5 \
  --second-movetime 0.5 \
  --second-option UCI_LimitStrength=true --second-option UCI_Elo=1700 \
  --second-elo 1700
```

## Engine logs

Every engine writes everything it receives and sends to `engine.log` in its own folder:

```bash
tail -f engine.log
```

## Tests

```bash
uv run pytest
```

`tests/integrational_tests` checks that every file in `engines/` picks the same moves with the same scores and position counts as its checked-out tag, and starts every released version to check how many positions it evaluates at depth 3; add `-s` to see the counts:

```bash
uv run pytest tests/integrational_tests -s
```

## Matches

`match.py` plays many games at once, prints the score, an Elo estimate and the average game length in plies, and saves the games to `../Chess engines/matches/` as PGN. Each opening is played twice, once with each color. A game ends on checkmate, stalemate, insufficient material, a threefold repetition that has happened on the board, the fifty-move rule, or after 400 plies. For each engine it also prints the average positions per move (from the `nodes` of its `info` line), seconds per move and positions per second.

The code in progress against the last release, at the same depth:

```bash
uv run python match.py current v4 --games 100 --depth 3
```

Against Stockfish with a known rating (1320 is the lowest it allows). Use `--first-depth` rather than `--depth` here, because `--depth` would limit Stockfish too and make it weaker than its rating:

```bash
uv run python match.py current stockfish --games 100 --first-depth 3 \
  --second-movetime 0.5 \
  --second-option UCI_LimitStrength=true --second-option UCI_Elo=1320 \
  --second-elo 1320
```

An engine is `current`, a version tag such as `v3`, a launcher script such as `opponents/greedy.sh`, or a program on `PATH` such as `stockfish`. Run `uv run python match.py --help` for all options.

## Releasing a new version

1. Write the new version in its own file, starting from a copy of the latest one, and make `main.py` play it:

   ```bash
   cp engines/engine_v9.py engines/engine_v10.py
   ```

   Set `DEFAULT_PLAYER = "engines.engine_v10"` in `main.py`, then update the description at the top of the new file.

2. Commit the changes:

   ```bash
   git add -A
   git commit -m "v10: opening book"
   ```

3. Tag the commit and push it together with the tag:

   ```bash
   git tag -a v10 -m "Opening book"
   git push origin main v10
   ```

4. Check the tag out into its own folder, so it can keep playing after the code changes:

   ```bash
   git worktree add --detach "../Chess engines/versions/v10" v10
   cd "../Chess engines/versions/v10" && uv sync
   ```

   Add the new version to the integration tests in `tests/integrational_tests/inputs/`.

5. Measure its rating and add it to the chart above.

## Plan

Next improvements are listed in [PLAN.md](PLAN.md).
