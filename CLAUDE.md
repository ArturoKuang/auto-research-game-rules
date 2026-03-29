# autorules

Autonomous game design loop inspired by [karpathy/autoresearch](https://github.com/karpathy/autoresearch). An LLM agent edits one file (`rules.py`) to iteratively design a 2D grid arena deathmatch, evaluated by bot tournaments.

## Project structure

```
rules.py       — THE ONE FILE THE AGENT EDITS. Game parameters + mechanic hooks.
evaluate.py    — Fixed. Runs bot tournament, computes composite score (0–1). Do not modify.
arena.py       — Fixed. Game engine (pure logic, no rendering). Do not modify.
bots.py        — Fixed. Three bot tiers: RandomBot, GreedyBot, MCTSBot. Do not modify.
renderer.py    — Fixed. Pygame rendering + input handling.
play.py        — Fixed. Human-playable entry point (pygame window).
program.md     — Agent instructions for the autonomous loop.
results.tsv    — Experiment log (untracked by git).
```

## Commands

```bash
python play.py                          # play vs greedy bot (WASD=move, arrows=shoot)
python play.py --vs mcts                # play vs MCTS bot
python play.py --watch --p1 greedy --p2 mcts  # watch bots play
python evaluate.py --quick              # fast eval (~30 games per matchup)
python evaluate.py -v                   # full eval with metric breakdown
```

## Game engine details

- **Grid**: `GRID_SIZE x GRID_SIZE` (default 15x15), 0=floor, 1=wall
- **Coordinate system**: (x, y) where y=0 is top row, y increases downward
- **Actions per tick**: one of 9 — NONE, 4 movement directions, 4 shoot directions
- **Tick order**: movement (simultaneous) → shooting → projectile movement + hits → pickups → cooldowns → win check
- **Projectiles**: spawn at shooter position, move PROJECTILE_SPEED tiles/tick, check walls/hits at each intermediate tile
- **Maps**: randomly generated with 180-degree rotational symmetry, connectivity guaranteed between spawns
- **Simultaneous movement**: if both players target the same tile, neither moves

## Evaluation pipeline

`evaluate.py` runs three matchups:
1. Random vs Greedy (N games, fast)
2. Greedy vs MCTS (N/2 games, slower)
3. Random vs MCTS (N/2 games, slower)

### Hard constraints (all must pass or score = 0)
- Timeout rate < 50% (games must end before MAX_TICKS)
- Both players take damage in > 50% of games
- First-player win rate between 20–80% (fairness)

### Soft metrics (weighted composite)
| Weight | Metric | Sweet spot |
|--------|--------|------------|
| 0.35 | Skill correlation (MCTS > greedy > random) | 15–25% win-rate gaps |
| 0.15 | Lead changes per game | 2–6 |
| 0.15 | Spatial entropy | Mid-range map usage |
| 0.10 | Phase divergence (early/mid/late action distributions) | Non-zero KL |
| 0.10 | Near-miss rate | > 0.5 per game per player |
| 0.15 | Game length | 80–250 ticks average |

## Bot hierarchy

- **RandomBot**: uniform random from all 9 actions. Baseline.
- **GreedyBot**: heuristic — dodge projectiles, shoot if axis-aligned with clear line, seek health when low, BFS pathfind toward enemy. 10% noise to avoid deterministic loops.
- **MCTSBot**: flat Monte Carlo — evaluates each root action via N simulated rollouts using a fast greedy policy (no BFS, Manhattan movement). Evaluates on HP ratio + distance. Strongest bot.

## Known issues and history

- **BFS bug (fixed)**: GreedyBot's BFS originally blocked the enemy tile, making it unreachable as a pathfinding target. Bot always returned NONE. Fixed by allowing BFS to reach the destination tile.
- **MCTS random rollouts (fixed)**: original tree-MCTS with random rollouts was weaker than greedy because random play in this game is uninformative. Replaced with flat Monte Carlo using fast greedy rollouts.
- **Baseline not yet tuned**: default `rules.py` parameters currently fail hard constraints in evaluation (greedy dominates random 100%, games are short, MCTS matchups have high timeout rates). The autonomous loop's job is to find parameters that pass constraints and maximize the composite score.

## The autonomous loop (program.md)

Follows the autoresearch pattern:
1. Edit `rules.py` with an experimental idea
2. Git commit
3. Run `python evaluate.py --quick 2>&1 > run.log`
4. If score improved → keep. If not → `git reset` to previous commit.
5. Log result to `results.tsv`
6. Repeat forever (NEVER STOP — agent runs until interrupted)

## rules.py design space

Parameters the agent can tune:
- `GRID_SIZE`, `WALL_DENSITY` — map geometry
- `MAX_HP`, `ATTACK_DAMAGE`, `ATTACK_COOLDOWN` — combat pacing (hits-to-kill = MAX_HP / ATTACK_DAMAGE)
- `PROJECTILE_SPEED`, `PROJECTILE_RANGE` — engagement distance and dodgeability
- `HEALTH_PACK_HEAL`, `HEALTH_PACK_COUNT`, `PICKUP_RESPAWN_TICKS` — sustain and map control
- `MAX_TICKS` — game duration cap
- `SPAWN_MARGIN` — spawn distance from corners

Hook functions the agent can modify:
- `on_hit(attacker, defender, damage)` → actual damage dealt (armor, crits, distance scaling)
- `on_pickup(player, pickup_type)` → heal amount (variable healing, overheal)
- `spawn_positions(grid_size)` → spawn locations (must be rotationally symmetric)
