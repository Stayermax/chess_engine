# Plan

Next improvements, roughly in order.

- [x] Quiescence search: at depth 0 keep searching captures until the position is quiet
- [ ] MVV-LVA move ordering: try captures of the most valuable victim with the cheapest attacker first
- [ ] Opening book: play the first moves from a Polyglot book (`chess.polyglot`)
- [ ] Iterative deepening and time management: search depth 1, 2, 3… until the clock (`go wtime/btime`) runs out
- [ ] Mate distance: prefer faster mates and report `score mate N`
- [ ] Endgame king table and tapered evaluation
- [ ] Quiescence search in check: search all evasions instead of standing pat
- [ ] Transposition table with Zobrist hashing
- [ ] Negamax refactor: one branch instead of separate white and black code
- [ ] Neural network evaluation
