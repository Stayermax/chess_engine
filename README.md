# Chess engine

A chess engine in Python, written to learn how engines think. The rules come from [python-chess](https://python-chess.readthedocs.io/), the board is [En Croissant](https://encroissant.org/), and the engine talks to it over the UCI protocol. The search (minimax, then alpha-beta) and the evaluation are written by hand.

## Rating

Elo of every version at search depth 3-4:

```mermaid
xychart-beta
    title "Elo at depth"
    x-axis [v1d3, v2d3, v3d3, v4d3, v4d4, v5d3]
    y-axis "Elo" 800 --> 1700
    bar [950, 1028, 1008, 1235, 1455, 1573]
    line [950, 1028, 1008, 1235, 1455, 1573]
```

| Version | Depth | Elo | How it was measured |
|---|---|---|---|
| v1 | 3 | 950 ± 63 | 100 games against v2 |
| v2 | 3 | 1028 ± 50 | 100 games each against v3 and v4 |
| v3 | 3 | 1008 ± 49 | 100 games each against v2 and v4 |
| v4 | 3 | 1235 ± 63 | 100 games against Stockfish 1320 |
| v4 | 4 | 1455 ± 65 | 100 games against Stockfish 1320 |
| v5 | 3 | 1573 ± 166 | 32 games against v4 |

The anchor is Stockfish with `UCI_LimitStrength` and `UCI_Elo=1320`, whose rating is calibrated to the [CCRL](https://computerchess.org.uk/ccrl/) engine rating list, so these numbers are on the engine scale, not FIDE or Lichess. The older versions are too weak to score against Stockfish, so they are rated through matches with each other and with v4; the ratings are a weighted fit of all those matches. Margins are 95% intervals.

v2 and v3 have the same strength: at a fixed depth alpha-beta finds the same moves as minimax, only faster. Its gain shows up as the deeper search it makes affordable.

## Versions

| Version | What changed |
|---|---|
| v1 | Minimax over material count |
| v2 | Draw penalty, threefold repetition check, random choice among equal moves, depth set from the GUI |
| v3 | Alpha-beta pruning, scores in centipawns, UCI `info` line |
| v4 | Piece-square tables from the [Simplified Evaluation Function](https://www.chessprogramming.org/Simplified_Evaluation_Function) |
| v5 | Quiescence search: at depth 0 captures are searched until the position is quiet |
| v6 | MVV-LVA move ordering: captures of the most valuable victim with the cheapest attacker are searched first |

Every released version is a git tag (`v1`, `v2`, …) and is checked out next to this repository in `../Chess engines/versions/<tag>`, so old versions can still play. `current` means the code in this repository, which may already be ahead of the last tag.

## Setup

```bash
uv sync
```

In En Croissant, add a local engine and point it to `engine.sh`. The search depth is the `Depth` option: set it in the engine settings, or pick a depth in analysis mode.

## Engine logs

Every engine writes everything it receives and sends to `engine.log` in its own folder:

```bash
tail -f engine.log
```

## Tests

```bash
uv run pytest
```

`tests/integrational_tests` starts every released version and checks how many positions it evaluates at depth 3; add `-s` to see the counts:

```bash
uv run pytest tests/integrational_tests -s
```

## Matches

`match.py` plays many games at once, prints the score and an Elo estimate, and saves the games to `../Chess engines/matches/` as PGN. Each opening is played twice, once with each color. For each engine it also prints the average positions per move (from the `nodes` of its `info` line), seconds per move and positions per second.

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

1. Commit the changes:

   ```bash
   git add -A
   git commit -m "v7: endgame evaluation"
   ```

2. Tag the commit and push it together with the tag:

   ```bash
   git tag -a v7 -m "Endgame evaluation"
   git push origin main v7
   ```

3. Check the tag out into its own folder, so it can keep playing after the code changes:

   ```bash
   git worktree add --detach "../Chess engines/versions/v7" v7
   cd "../Chess engines/versions/v7" && uv sync
   ```

4. Measure its rating and add it to the chart above.

## Plan

Next improvements are listed in [PLAN.md](PLAN.md).
