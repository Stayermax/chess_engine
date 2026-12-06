# Plan

Next improvements, roughly in order.

- [x] Quiescence search: at depth 0 keep searching captures until the position is quiet
- [x] MVV-LVA move ordering: try captures of the most valuable victim with the cheapest attacker first, and promotions next to them
- [x] Mate distance: prefer faster mates
- [x] Endgame king table and tapered evaluation
- [x] Mop-up evaluation: in a won endgame reward driving the enemy king to the edge and bringing our king close to it
- [ ] Report `score mate N` in the UCI `info` line instead of a huge centipawn score
- [ ] Endgame piece-square tables for the other pieces, for example passed pawns worth more as the board empties
- [ ] Opening book: play the first moves from a Polyglot book (`chess.polyglot`)
- [ ] Iterative deepening and time management: search depth 1, 2, 3… until the clock (`go wtime/btime`) runs out
- [ ] Quiet move ordering by piece-square tables: try moves that improve a piece's square first
- [ ] Killer moves: try quiet moves that caused a cutoff at the same depth right after the captures
- [ ] History heuristic: order quiet moves by how often each from-to pair caused a cutoff
- [ ] Quiescence search in check: search all evasions instead of standing pat
- [ ] Static Exchange Evaluation (SEE): play out all captures on one square to find losing captures, then order them last or skip them in quiescence search
- [ ] Transposition table with Zobrist hashing
- [ ] Negamax refactor: one branch instead of separate white and black code
- [ ] Neural network evaluation
