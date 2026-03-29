# autorules

This is an experiment to have an LLM autonomously design a fun 2D game.

## Setup

To set up a new experiment, work with the user to:

1. **Agree on a run tag**: propose a tag based on today's date (e.g. `mar28`). The branch `autorules/<tag>` must not already exist — this is a fresh run.
2. **Create the branch**: `git checkout -b autorules/<tag>` from current main.
3. **Read the in-scope files**: The repo is small. Read these files for full context:
   - `program.md` — this file. Your instructions.
   - `rules.py` — the file you modify. Game parameters and mechanic hooks.
   - `evaluate.py` — fixed. Runs bot tournament + computes composite score. Do not modify.
   - `arena.py` — fixed game engine. Imports from rules.py. Do not modify.
   - `bots.py` — fixed bot implementations (random, greedy, MCTS). Do not modify.
4. **Verify setup**: Check that `python -c "import pygame"` works. If not, tell the human to run `pip install -r requirements.txt`.
5. **Initialize results.tsv**: Create `results.tsv` with just the header row. The baseline will be recorded after the first run.
6. **Confirm and go**: Confirm setup looks good.

Once you get confirmation, kick off the experimentation.

## The game

Grid Arena Deathmatch: two agents on a grid. Each has HP. They move (WASD), shoot (arrow keys), pick up health packs, and try to kill each other. Game ends when one dies or time runs out. The human can play it with `python play.py`.

## Experimentation

Each experiment runs the evaluation harness, which simulates hundreds of bot-vs-bot games across three skill tiers (random, greedy, MCTS). You launch it simply as: `python evaluate.py --quick`.

**What you CAN do:**
- Modify `rules.py` — this is the only file you edit. Everything is fair game: grid size, wall density, HP, damage, projectile speed/range, cooldowns, health packs, spawn positions, and the mechanic hook functions (`on_hit`, `on_pickup`, `spawn_positions`).

**What you CANNOT do:**
- Modify `evaluate.py`. It is read-only. It contains the fixed evaluation metrics and bot tournament logic.
- Modify `arena.py`. It is read-only. It contains the game engine.
- Modify `bots.py`. It is read-only. It contains the bot implementations.
- Install new packages or add dependencies.

**The goal is simple: get the highest composite score.** The composite score (0–1) measures how fun, balanced, and skill-rewarding the game is. Higher is better.

**Simplicity criterion**: All else being equal, simpler is better. A small improvement that adds ugly complexity to the hook functions is not worth it. Conversely, removing something and getting equal or better results is a great outcome — that's a simplification win. When evaluating whether to keep a change, weigh the complexity cost against the improvement magnitude.

**The first run**: Your very first run should always be to establish the baseline, so you will run the evaluation as-is.

## Evaluation metric (composite score, 0–1)

### Hard constraints (must ALL pass, or score = 0)

| Constraint | Requirement | Why |
|---|---|---|
| Games terminate | Timeout rate < 50% | No stalemates |
| Combat happens | Both players take damage in > 50% of games | No passive play |
| Fairness | First-player win rate between 20–80% | No spawn advantage |

If ANY hard constraint fails, the composite score is 0. Fix constraints before optimizing metrics.

### Soft metrics (weighted sum, only computed if constraints pass)

| Weight | Metric | What it measures | Sweet spot |
|--------|--------|-----------------|------------|
| 0.35 | Skill correlation | MCTS > greedy > random with meaningful win-rate gaps | 15–25% gaps |
| 0.15 | Lead changes | HP-lead swaps per game | 2–6 per game |
| 0.15 | Spatial entropy | How much of the map gets used | Mid-range |
| 0.10 | Phase divergence | Different action patterns in early/mid/late game | Non-zero KL |
| 0.10 | Near-miss rate | Projectiles passing close to players (tension) | > 0.5 per game |
| 0.15 | Game length | Average ticks per game | 80–250 ticks |

Skill correlation has the highest weight (0.35). A game where better play reliably wins is the foundation of fun.

## Output format

Once the evaluation finishes it prints a summary like this:

```
Metrics:
  Skill correlation:   0.750  (weight 0.35)
  Lead changes:        0.800  (weight 0.15)
  Spatial entropy:     0.650  (weight 0.15)
  Phase divergence:    0.400  (weight 0.10)
  Near-miss rate:      0.300  (weight 0.10)
  Game length:         0.900  (weight 0.15)

COMPOSITE SCORE: 0.6543
```

You can extract the key metric:

```
python evaluate.py --quick 2>&1 | tail -1
```

## Logging results

When an experiment is done, log it to `results.tsv` (tab-separated, NOT comma-separated — commas break in descriptions).

The TSV has a header row and 5 columns:

```
commit	score	constraints	status	description
```

1. git commit hash (short, 7 chars)
2. composite score achieved (e.g. 0.6543) — use 0.0000 for crashes or constraint failures
3. constraints: `pass` or `fail`
4. status: `keep`, `discard`, or `crash`
5. short text description of what this experiment tried

Example:

```
commit	score	constraints	status	description
a1b2c3d	0.3200	pass	keep	baseline
b2c3d4e	0.4100	pass	keep	increase HP to 150 and reduce damage to 15
c3d4e5f	0.0000	fail	discard	set damage to 80 (one-shot kills - games too short)
d4e5f6g	0.0000	fail	crash	syntax error in on_hit hook
e5f6g7h	0.3900	pass	discard	add knockback in on_hit (score decreased)
```

## The experiment loop

The experiment runs on a dedicated branch (e.g. `autorules/mar28`).

LOOP FOREVER:

1. Look at the git state: the current branch/commit we're on.
2. Tune `rules.py` with an experimental idea by directly hacking the parameters or hook functions.
3. git commit.
4. Run the experiment: `python evaluate.py --quick 2>&1 > run.log`
5. Read out the results: `tail -10 run.log`
6. If the output looks wrong or empty, the run crashed. Run `tail -n 30 run.log` to read the Python stack trace and attempt a fix. If you can't get things to work after more than a few attempts, give up on this idea.
7. Record the results in the TSV (NOTE: do not commit the results.tsv file, leave it untracked by git).
8. If composite score improved (higher), you "advance" the branch, keeping the git commit.
9. If composite score is equal or worse, you git reset back to where you started.

**Crashes**: If a run crashes (a bug in a hook function, a bad parameter value), use your judgment: If it's something dumb and easy to fix (e.g. a typo, a missing return), fix it and re-run. If the idea itself is fundamentally broken, just skip it, log "crash" as the status in the tsv, and move on.

**NEVER STOP**: Once the experiment loop has begun (after the initial setup), do NOT pause to ask the human if you should continue. Do NOT ask "should I keep going?" or "is this a good stopping point?". The human might be asleep, or gone from a computer and expects you to continue working *indefinitely* until you are manually stopped. You are autonomous. If you run out of ideas, think harder — re-read the metric definitions, try combining previous near-misses, try more radical mechanic changes. The loop runs until the human interrupts you, period.

## What to try (rough priority order)

**Parameter tuning (start here):**
- HP and damage ratio (how many hits to kill? 3–7 is usually interesting)
- Attack cooldown (too low = spam, too high = boring)
- Projectile speed and range (affects dodgeability and engagement distance)
- Grid size and wall density (affects map complexity and sightlines)
- Health pack count, heal amount, respawn rate

**Mechanic hooks (once parameters are good):**
- `on_hit()` — distance-based damage, armor, critical hits, damage scaling over time
- `on_pickup()` — variable heal amounts, overheal, temporary buffs
- `spawn_positions()` — try different spawn configurations

**Common failure modes to avoid:**
- One-shot kills (damage >= HP) → games too short, fails game length constraint
- Very high HP or low damage → games time out, fails termination constraint
- Asymmetric spawns → fails fairness constraint
- Zero wall density → map is empty, low spatial entropy
- Very high wall density → players can't reach each other, games time out

As an example use case, a user might leave you running while they sleep. Each experiment takes roughly 1–3 minutes depending on MCTS simulation count, so you can run approx 20–60 experiments overnight. The user then wakes up to a results.tsv full of experiments and (hopefully) a significantly better game.
