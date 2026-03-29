"""
rules.py — THE ONE FILE THE AGENT EDITS.

This defines all tunable game parameters and mechanic hooks for
the grid arena deathmatch. The agentic loop modifies this file,
runs evaluate.py, and keeps or discards based on the composite score.
"""

import random as _rng

# === Grid ===
GRID_SIZE = 7
WALL_DENSITY = 0.10

# === Player ===
MAX_HP = 30
MOVE_SPEED = 1  # tiles per action (always 1 for grid movement)

# === Combat ===
ATTACK_DAMAGE = 10
PROJECTILE_SPEED = 1  # slow — projectiles linger as hazards
PROJECTILE_RANGE = 6  # covers most of grid
ATTACK_COOLDOWN = 1   # rapid fire creates dense minefield

# === Pickups ===
HEALTH_PACK_HEAL = 25
HEALTH_PACK_COUNT = 2
PICKUP_RESPAWN_TICKS = 25

# === Game ===
MAX_TICKS = 200
TICK_RATE = 10  # ticks per second (visual mode only)

# === Spawn ===
SPAWN_MARGIN = 1  # tiles from corner


# ---------- Mechanic hooks (agent can modify logic) ----------

def on_hit(attacker, defender, damage):
    """Called when a projectile hits a player. Return actual damage dealt.
    Wild variance: 20% whiff, 30% normal, 30% 2x, 20% 3x.
    Recoil 6 (only on actual hit)."""
    roll = _rng.random()
    if roll < 0.20:
        return 0  # whiff — no recoil
    elif roll < 0.50:
        dmg = damage
    elif roll < 0.80:
        dmg = damage * 2
    else:
        dmg = damage * 3
    attacker.hp = max(0, attacker.hp - 6)  # recoil only on actual hit
    return dmg


def on_pickup(player, pickup_type):
    """Called when a player picks up an item. Return heal amount."""
    return HEALTH_PACK_HEAL


def spawn_positions(grid_size):
    """Return ((x1,y1), (x2,y2)) spawn positions — must be rotationally symmetric.
    Corner spawns: random fills grid with projectiles while greedy approaches."""
    m = SPAWN_MARGIN
    return ((m, m), (grid_size - 1 - m, grid_size - 1 - m))
