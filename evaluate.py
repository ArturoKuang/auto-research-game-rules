#!/usr/bin/env python3
"""
evaluate.py — Run tournament between bots, compute all metrics, return composite score.

This file is FIXED — the agentic loop does not edit it.
Only rules.py is modified between experiments.

Usage:
    python evaluate.py              # full evaluation, print score
    python evaluate.py --quick      # fewer games, faster feedback
    python evaluate.py --verbose    # print per-metric breakdown
"""

import argparse
import math
import random
import sys
from collections import defaultdict

import rules
from arena import Arena, Action, step_state, create_initial_state
from bots import RandomBot, GreedyBot, MCTSBot


# ── Tournament runner ────────────────────────────────────────────

def run_match(bot_a, bot_b, n_games=100, collect_metrics=False):
    """Run n_games between bot_a (P1) and bot_b (P2). Return results dict."""
    wins = {0: 0, 1: 0, "draw": 0}
    game_lengths = []
    all_events = []       # list of per-game event lists
    all_positions = []    # list of per-game position histories
    all_action_seqs = []  # list of per-game action sequences
    both_took_damage = 0

    for i in range(n_games):
        arena = Arena(seed=i * 1000 + random.randint(0, 999))
        state = arena.state
        game_events = []
        positions = []  # [(tick, p0_pos, p1_pos), ...]
        action_seq = []  # [(tick, a0, a1), ...]
        took_damage = [False, False]

        while not state.game_over:
            a0 = bot_a.get_action(state, 0)
            a1 = bot_b.get_action(state, 1)

            old_hps = [p.hp for p in state.players]
            step_state(state, {0: a0, 1: a1})

            # Track actual damage taken (BUG-8 fix)
            for pid in (0, 1):
                if state.players[pid].hp < old_hps[pid]:
                    took_damage[pid] = True

            if collect_metrics:
                positions.append((state.tick,
                                  (state.players[0].x, state.players[0].y),
                                  (state.players[1].x, state.players[1].y)))
                action_seq.append((state.tick, a0, a1))
                game_events.extend(state.events)

        if state.winner is not None:
            wins[state.winner] += 1
        else:
            wins["draw"] += 1

        game_lengths.append(state.tick)

        # Check if both players took damage during the game
        if all(took_damage):
            both_took_damage += 1

        if collect_metrics:
            all_events.append(game_events)
            all_positions.append(positions)
            all_action_seqs.append(action_seq)

    return {
        "wins": wins,
        "game_lengths": game_lengths,
        "both_damaged_rate": both_took_damage / n_games,
        "events": all_events,
        "positions": all_positions,
        "action_seqs": all_action_seqs,
        "n_games": n_games,
    }


# ── Metric computation ──────────────────────────────────────────

def compute_skill_correlation(results_rg, results_gm, results_rm):
    """
    Compute skill-outcome correlation score.
    Target: MCTS > greedy > random with meaningful gaps (15-25%).
    Returns 0-1 score.
    """
    # Win rates: bot_a is always the "better" bot
    # results_rg: random(P1) vs greedy(P2) → greedy should win more
    greedy_vs_random = results_rg["wins"][1] / results_rg["n_games"]  # P2=greedy wins
    # results_gm: greedy(P1) vs mcts(P2) → mcts should win more
    mcts_vs_greedy = results_gm["wins"][1] / results_gm["n_games"]  # P2=mcts wins
    # results_rm: random(P1) vs mcts(P2) → mcts should win more
    mcts_vs_random = results_rm["wins"][1] / results_rm["n_games"]  # P2=mcts wins

    # Check ordering: mcts > greedy > random
    if not (mcts_vs_random > greedy_vs_random > 0.5):
        return 0.0

    # Score based on how close to target gaps
    # Ideal: greedy beats random ~65-75%, mcts beats greedy ~60-70%, mcts beats random ~75-85%
    def gap_score(rate, low, high):
        if rate < low:
            return rate / low * 0.5  # partial credit
        if rate > high:
            return max(0, 1.0 - (rate - high) / (1.0 - high))  # penalize domination
        return 1.0  # in sweet spot

    s1 = gap_score(greedy_vs_random, 0.55, 0.80)
    s2 = gap_score(mcts_vs_greedy, 0.55, 0.75)
    s3 = gap_score(mcts_vs_random, 0.65, 0.90)

    return (s1 + s2 + s3) / 3.0


def compute_lead_changes(results):
    """Average number of HP-lead changes per game. Target: 2-6."""
    if not results["positions"]:
        return 0.0

    total_changes = 0
    n = 0
    for game_events in results["events"]:
        # Reconstruct HP trajectory from all damage/heal events
        hp = [rules.MAX_HP, rules.MAX_HP]
        leader = None
        changes = 0
        for event in game_events:
            if event[0] == "hit":
                pid, dmg = event[1], event[2]
                hp[pid] -= dmg
            elif event[0] == "recoil":
                pid, recoil_dmg = event[1], event[2]
                hp[pid] -= recoil_dmg
            elif event[0] == "pickup" and len(event) >= 3:
                pid, heal = event[1], event[2]
                hp[pid] += heal
            else:
                continue
            new_leader = 0 if hp[0] > hp[1] else (1 if hp[1] > hp[0] else None)
            if new_leader is not None and new_leader != leader:
                if leader is not None:
                    changes += 1
                leader = new_leader
        total_changes += changes
        n += 1

    avg = total_changes / max(n, 1)
    # Score: 0-1, peaks at 4
    if avg < 1:
        return avg * 0.25
    if avg > 10:
        return max(0, 1.0 - (avg - 10) / 10)
    # Sweet spot 2-6
    if 2 <= avg <= 6:
        return 1.0
    if avg < 2:
        return 0.5 + 0.5 * (avg - 1)
    return 1.0 - (avg - 6) / 4 * 0.5  # 6-10


def compute_spatial_entropy(results):
    """Entropy of cell visitation heatmap. Higher = more map usage. Score 0-1."""
    if not results["positions"]:
        return 0.0

    size = rules.GRID_SIZE
    total_visits = defaultdict(int)

    for game_positions in results["positions"]:
        for tick, p0, p1 in game_positions:
            total_visits[p0] += 1
            total_visits[p1] += 1

    total = sum(total_visits.values())
    if total == 0:
        return 0.0

    # Compute entropy
    entropy = 0.0
    for count in total_visits.values():
        p = count / total
        if p > 0:
            entropy -= p * math.log2(p)

    # Max entropy = log2(GRID_SIZE^2)
    max_entropy = math.log2(size * size)
    normalized = entropy / max_entropy if max_entropy > 0 else 0

    # Sweet spot: 0.5-0.85 (not empty room, not every cell equally visited)
    if normalized < 0.3:
        return normalized / 0.3 * 0.5
    if normalized > 0.9:
        return 1.0 - (normalized - 0.9) / 0.1 * 0.3
    return min(1.0, normalized / 0.85)


def compute_phase_divergence(results):
    """KL divergence between action distributions in early/mid/late game. Score 0-1."""
    if not results["action_seqs"]:
        return 0.0

    # Aggregate action counts per phase across all games
    phase_counts = [{a: 0 for a in Action} for _ in range(3)]

    for game_actions in results["action_seqs"]:
        if len(game_actions) < 6:
            continue
        third = len(game_actions) // 3
        for phase_idx, slice_range in enumerate([(0, third), (third, 2 * third), (2 * third, len(game_actions))]):
            for tick, a0, a1 in game_actions[slice_range[0]:slice_range[1]]:
                phase_counts[phase_idx][a0] += 1
                phase_counts[phase_idx][a1] += 1

    # Compute KL divergence between each pair of phases
    def kl_div(p_counts, q_counts):
        total_p = sum(p_counts.values()) + 1e-10
        total_q = sum(q_counts.values()) + 1e-10
        kl = 0.0
        for a in Action:
            p = (p_counts[a] + 1) / (total_p + len(Action))  # Laplace smoothing
            q = (q_counts[a] + 1) / (total_q + len(Action))
            kl += p * math.log(p / q)
        return kl

    kl_01 = kl_div(phase_counts[0], phase_counts[1])
    kl_12 = kl_div(phase_counts[1], phase_counts[2])
    kl_02 = kl_div(phase_counts[0], phase_counts[2])

    avg_kl = (kl_01 + kl_12 + kl_02) / 3.0

    # Score: sigmoid-ish mapping. KL > 0.05 is meaningful, > 0.3 is great
    return min(1.0, avg_kl / 0.2)


def compute_near_miss_rate(results):
    """Average near-misses per game. Target: > 0.5 per game per player. Score 0-1."""
    if not results["events"]:
        return 0.0

    total = 0
    n = len(results["events"])
    for game_events in results["events"]:
        total += sum(1 for e in game_events if e[0] == "near_miss")

    avg = total / max(n, 1) / 2  # per player
    # Score
    if avg < 0.2:
        return avg / 0.2 * 0.3
    if avg > 5:
        return max(0.5, 1.0 - (avg - 5) / 10)
    return min(1.0, avg / 2.0)


def compute_game_length_score(results):
    """Score based on game length distribution. Target: 50-200 ticks (within range)."""
    lengths = results["game_lengths"]
    if not lengths:
        return 0.0

    avg = sum(lengths) / len(lengths)

    # Hard constraint: average must be 30-400
    if avg < 30 or avg > 400:
        return 0.0

    # Sweet spot: 80-250
    if 80 <= avg <= 250:
        return 1.0
    if avg < 80:
        return (avg - 30) / 50
    return (400 - avg) / 150


# ── Hard constraints ─────────────────────────────────────────────

def check_constraints(results_list):
    """Check hard constraints across all match results. Return (pass, reasons)."""
    failures = []

    for results in results_list:
        # All games must terminate
        if any(l >= rules.MAX_TICKS for l in results["game_lengths"]):
            timeout_rate = sum(1 for l in results["game_lengths"] if l >= rules.MAX_TICKS) / results["n_games"]
            if timeout_rate > 0.5:
                failures.append(f"timeout_rate={timeout_rate:.1%}")

        # Both players should take damage in most games
        if results["both_damaged_rate"] < 0.5:
            failures.append(f"both_damaged_rate={results['both_damaged_rate']:.1%}")

    # First-player advantage: check across the detailed match
    # (We check the greedy-vs-greedy-like match or use the random-vs-greedy)
    rg = results_list[0]  # random vs greedy
    p1_rate = rg["wins"][0] / rg["n_games"]
    if not (0.2 <= p1_rate <= 0.8):
        failures.append(f"first_player_winrate={p1_rate:.1%}")

    return len(failures) == 0, failures


# ── Composite score ──────────────────────────────────────────────

def evaluate(n_games=100, verbose=False):
    """Full evaluation. Returns composite score (0-1) or 0 if constraints fail."""
    if verbose:
        print("Running evaluation...")
        print(f"  Grid: {rules.GRID_SIZE}x{rules.GRID_SIZE}, Walls: {rules.WALL_DENSITY:.0%}")
        print(f"  HP: {rules.MAX_HP}, Damage: {rules.ATTACK_DAMAGE}, Cooldown: {rules.ATTACK_COOLDOWN}")
        print()

    random_bot = RandomBot()
    greedy_bot = GreedyBot()
    mcts_bot = MCTSBot(simulations=100, rollout_depth=30)

    if verbose:
        print("Running Random vs Greedy...", flush=True)
    results_rg = run_match(random_bot, greedy_bot, n_games, collect_metrics=True)

    if verbose:
        rg_wins = results_rg["wins"]
        print(f"  P1(random): {rg_wins[0]}  P2(greedy): {rg_wins[1]}  draws: {rg_wins['draw']}")
        print()

    if verbose:
        print("Running Greedy vs MCTS...", flush=True)
    n_mcts = max(n_games // 2, 20)  # fewer games for MCTS (slow)
    results_gm = run_match(greedy_bot, mcts_bot, n_mcts, collect_metrics=True)

    if verbose:
        gm_wins = results_gm["wins"]
        print(f"  P1(greedy): {gm_wins[0]}  P2(mcts): {gm_wins[1]}  draws: {gm_wins['draw']}")
        print()

    if verbose:
        print("Running Random vs MCTS...", flush=True)
    results_rm = run_match(random_bot, mcts_bot, n_mcts, collect_metrics=True)

    if verbose:
        rm_wins = results_rm["wins"]
        print(f"  P1(random): {rm_wins[0]}  P2(mcts): {rm_wins[1]}  draws: {rm_wins['draw']}")
        print()

    # Check hard constraints
    passes, failures = check_constraints([results_rg, results_gm, results_rm])

    if verbose:
        print(f"Hard constraints: {'PASS' if passes else 'FAIL'}")
        if failures:
            for f in failures:
                print(f"  FAILED: {f}")
        print()

    if not passes:
        if verbose:
            print("SCORE: 0.0 (constraints failed)")
        return 0.0

    # Compute metrics
    skill = compute_skill_correlation(results_rg, results_gm, results_rm)
    lead = compute_lead_changes(results_rg)
    spatial = compute_spatial_entropy(results_rg)
    phase = compute_phase_divergence(results_rg)
    near_miss = compute_near_miss_rate(results_rg)
    length = compute_game_length_score(results_rg)

    # Composite score
    score = (
        0.35 * skill
        + 0.15 * lead
        + 0.15 * spatial
        + 0.10 * phase
        + 0.10 * near_miss
        + 0.15 * length
    )

    if verbose:
        print("Metrics:")
        print(f"  Skill correlation:   {skill:.3f}  (weight 0.35)")
        print(f"  Lead changes:        {lead:.3f}  (weight 0.15)")
        print(f"  Spatial entropy:     {spatial:.3f}  (weight 0.15)")
        print(f"  Phase divergence:    {phase:.3f}  (weight 0.10)")
        print(f"  Near-miss rate:      {near_miss:.3f}  (weight 0.10)")
        print(f"  Game length:         {length:.3f}  (weight 0.15)")
        print()
        print(f"COMPOSITE SCORE: {score:.4f}")

    return score


def main():
    parser = argparse.ArgumentParser(description="Evaluate game rules")
    parser.add_argument("--quick", action="store_true", help="Fewer games for faster feedback")
    parser.add_argument("--verbose", "-v", action="store_true", help="Print metric breakdown")
    args = parser.parse_args()

    n = 30 if args.quick else 100
    score = evaluate(n_games=n, verbose=args.verbose or True)
    print(f"\n{score:.4f}")


if __name__ == "__main__":
    main()
