# Bug Report

Bugs found via code review and automated testing of the arena game engine.

---

## BUG-1: Game ends by timeout with no UI indication (LIKELY the reported bug)

**Files:** `arena.py:317`, `renderer.py:180-191`

**Description:** When `MAX_TICKS` (200) is reached, the game silently ends and the player with higher HP wins. At `TICK_RATE=10`, this is a **20-second timer** with zero visual warning. The renderer just shows "BOT WINS!" or "YOU WIN!" with no mention of timeout. A user seeing the game end with both players at 10 HP and 20 HP is almost certainly hitting this timeout.

**Reproduction:** Play a game for ~20 seconds without killing the opponent. Game abruptly ends. Higher HP wins.

**Fix:** Add a tick counter / countdown to the sidebar, and show "TIMEOUT" in the game-over message when the game ends via `state.tick >= rules.MAX_TICKS`.

---

## BUG-2: Recoil applies even on whiff (0 damage dealt)

**File:** `rules.py:40-53`

**Description:** `on_hit()` subtracts 6 HP recoil from the attacker **before** the random damage roll. 20% of the time the roll returns 0 ("whiff"), but the attacker still loses 6 HP for landing a shot that dealt no damage.

```python
def on_hit(attacker, defender, damage):
    attacker.hp -= 6  # recoil — always applied
    roll = _rng.random()
    if roll < 0.20:
        return 0  # whiff — but recoil already happened!
```

**Fix:** Move `attacker.hp -= 6` after the roll, or only apply recoil when damage > 0.

---

## BUG-3: Recoil comment/code mismatch

**File:** `rules.py:43-44`

**Description:** Docstring says "Recoil 5" but code does `attacker.hp -= 6`.

**Fix:** Align the comment with the code (or vice versa).

---

## BUG-4: HP can go negative (no floor)

**File:** `arena.py:262`

**Description:** `p.hp -= dmg` has no floor. HP can go arbitrarily negative (-3, -40, etc.). The renderer masks this with `max(0, p.hp)`, but internal state is inconsistent. This compounds with BUG-5 since negative HP is checked by `p.hp > 0`.

**Verified:** Player at 3 HP takes 6 recoil, HP becomes -3.

**Fix:** Clamp HP: `p.hp = max(0, p.hp - dmg)`. Same for recoil in `on_hit`.

---

## BUG-5: Recoil can make a player intangible (projectile order bias)

**Files:** `arena.py:230-231` (shooting order), `arena.py:245-268` (projectile processing)

**Description:** Projectiles are created and processed in player-ID order (P0 always first). If P0's projectile hits P1, P0 takes recoil. If that recoil kills P0 (HP <= 0), then P1's projectile checks `p.hp > 0` for P0 — which is now False — and **passes through the dead player**. P1's shot is wasted.

This creates a systematic P1 advantage: P0 always resolves recoil first, so P0 is more likely to die from recoil before P1's projectile is even checked.

**Verified:** P0 at 4 HP, P1 at 30 HP, both projectiles in flight. P0's proj hits P1 (P0 takes recoil, HP -> -2). P1's proj then skips P0 because `hp <= 0`. Result: P1 takes 10 damage, P0 takes only 6 recoil. The "simultaneous" combat is not actually simultaneous.

**Fix:** Collect all hits first, then apply damage simultaneously. Or snapshot HP before processing projectiles and use the snapshot for alive-checks.

---

## BUG-6: Players can swap positions (walk through each other)

**File:** `arena.py:214-224`

**Description:** The simultaneous movement code prevents both players from moving to the same tile, and prevents one player from moving onto the other's final position. But it does **not** prevent swapping: P0 moves right onto P1's tile while P1 moves left onto P0's tile. They pass through each other.

**Verified:** P0 at (3,3), P1 at (4,3). P0 moves right, P1 moves left. Result: P0 at (4,3), P1 at (3,3). Swapped.

**Fix:** Detect when `targets[0] == (players[1].x, players[1].y)` AND `targets[1] == (players[0].x, players[0].y)` and block both moves.

---

## BUG-7: `compute_lead_changes` ignores recoil and healing

**File:** `evaluate.py:126-143`

**Description:** The metric reconstructs HP trajectories from `("hit", pid, dmg)` events, but:
1. **Recoil** is applied directly in `on_hit()` and never recorded as an event
2. **Healing** from pickups is recorded as `("pickup", pid)` but never processed in the reconstruction

The metric tracks a phantom HP trajectory that diverges from reality, making the "lead changes" score unreliable.

**Fix:** Either record recoil as a separate event in `arena.py`, or reconstruct HP by replaying the full game state instead of using events.

---

## BUG-8: `both_damaged_rate` checks end-state HP, not actual damage taken

**File:** `evaluate.py:65`

**Description:** `all(p.hp < rules.MAX_HP for p in state.players)` only checks whether HP is below max at game end. A player who took damage but healed back to full via health packs would be counted as "undamaged." With `HEALTH_PACK_HEAL=25` and `MAX_HP=30`, a single health pack nearly fully heals.

**Fix:** Track a `took_damage` flag per player during the game, rather than checking end-state HP.

---

## BUG-9: Watch mode labels P1 as "YOU"

**File:** `renderer.py:141`

**Description:** `label = "YOU" if p.id == 0 else "BOT"` is hardcoded. In `--watch` mode both players are bots, but P1 is still labeled "YOU".

**Fix:** Pass a `watch_mode` flag to the renderer and label both as their bot names.

---

## BUG-10: 4x crit one-shots from full HP

**File:** `rules.py:52-53`

**Description:** `ATTACK_DAMAGE=10` with a 20% chance of 4x multiplier = 40 damage. `MAX_HP=30`. A single lucky shot kills from full health with 10 overkill. Combined with `ATTACK_COOLDOWN=1` (rapid fire), games can end in 1-2 ticks with no counterplay.

**Severity:** Design issue more than a bug, but it undermines the skill-differentiation goals of the evaluation metrics.

---

## Summary

| # | Bug | Severity | File(s) |
|---|-----|----------|---------|
| 1 | No timeout indication in UI | High (UX) | arena.py, renderer.py |
| 2 | Recoil on whiff | Medium | rules.py |
| 3 | Recoil comment says 5, code does 6 | Low | rules.py |
| 4 | HP goes negative | Medium | arena.py |
| 5 | Recoil intangibility + P0/P1 order bias | High | arena.py |
| 6 | Players swap through each other | Medium | arena.py |
| 7 | Lead changes metric is wrong | Medium | evaluate.py |
| 8 | both_damaged_rate is unreliable | Low | evaluate.py |
| 9 | Watch mode labels wrong | Low | renderer.py |
| 10 | 4x crit one-shots from full HP | Low (design) | rules.py |
