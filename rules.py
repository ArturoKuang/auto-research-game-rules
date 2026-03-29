"""
rules.py — THE ONE FILE THE AGENT EDITS.

This defines all tunable game parameters and mechanic hooks for
the grid arena deathmatch. The agentic loop modifies this file,
runs evaluate.py, and keeps or discards based on the composite score.
"""

import random as _rng

# === Grid ===
GRID_SIZE = 5
WALL_DENSITY = 0.0  # open arena — 5x5 is mostly cleared by spawn zones anyway

# === Player ===
MAX_HP = 30
MOVE_SPEED = 1  # tiles per action (always 1 for grid movement)

# === Combat ===
ATTACK_DAMAGE = 10
PROJECTILE_SPEED = 1  # slow — fills tiny grid with hazards
PROJECTILE_RANGE = 4  # covers entire 5x5 grid
ATTACK_COOLDOWN = 1   # rapid fire

# === Pickups ===
HEALTH_PACK_HEAL = 20
HEALTH_PACK_COUNT = 1
PICKUP_RESPAWN_TICKS = 20

# === Game ===
MAX_TICKS = 200
TICK_RATE = 10  # ticks per second (visual mode only)

# === Spawn ===
SPAWN_MARGIN = 1  # tiles from corner


# ---------- Mechanic hooks (agent can modify logic) ----------

def on_hit(attacker, defender, damage):
    """Called when a projectile hits a player. Return actual damage dealt.
    Wild variance: 20% whiff, 30% normal, 30% 2x, 20% 4x.
    Recoil 5. On a 5x5 grid, every hit is close quarters."""
    attacker.hp -= 5  # recoil
    roll = _rng.random()
    if roll < 0.20:
        return 0  # whiff
    elif roll < 0.50:
        return damage
    elif roll < 0.80:
        return damage * 2
    else:
        return damage * 4


def on_pickup(player, pickup_type):
    """Called when a player picks up an item. Return heal amount."""
    return HEALTH_PACK_HEAL


def spawn_positions(grid_size):
    """Return ((x1,y1), (x2,y2)) spawn positions — must be rotationally symmetric.
    Close spawns on same row."""
    mid = grid_size // 2
    return ((mid - 1, mid), (mid + 1, mid))
