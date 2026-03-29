"""
rules.py — THE ONE FILE THE AGENT EDITS.

This defines all tunable game parameters and mechanic hooks for
the grid arena deathmatch. The agentic loop modifies this file,
runs evaluate.py, and keeps or discards based on the composite score.
"""

import random as _rng

# === Grid ===
GRID_SIZE = 7
WALL_DENSITY = 0.05  # nearly open arena — tiny grid forces encounters

# === Player ===
MAX_HP = 45
MOVE_SPEED = 1  # tiles per action (always 1 for grid movement)

# === Combat ===
ATTACK_DAMAGE = 15
PROJECTILE_SPEED = 2  # tiles moved per tick
PROJECTILE_RANGE = 6  # covers most of the small grid
ATTACK_COOLDOWN = 2   # ticks between shots

# === Pickups ===
HEALTH_PACK_HEAL = 15
HEALTH_PACK_COUNT = 1
PICKUP_RESPAWN_TICKS = 40

# === Game ===
MAX_TICKS = 200
TICK_RATE = 10  # ticks per second (visual mode only)

# === Spawn ===
SPAWN_MARGIN = 1  # tiles from corner


# ---------- Mechanic hooks (agent can modify logic) ----------

def on_hit(attacker, defender, damage):
    """Called when a projectile hits a player. Return actual damage dealt.
    Recoil: attacker takes 5 HP self-damage on every hit (ensures both take damage).
    Crit: 40% chance of 2x damage adds upset variance."""
    attacker.hp -= 5  # recoil — ensures both take damage
    if _rng.random() < 0.50:
        return int(damage * 2.5)  # strong crits give random upset potential
    return damage


def on_pickup(player, pickup_type):
    """Called when a player picks up an item. Return heal amount."""
    return HEALTH_PACK_HEAL


def spawn_positions(grid_size):
    """Return ((x1,y1), (x2,y2)) spawn positions — must be rotationally symmetric."""
    m = SPAWN_MARGIN
    return ((m, m), (grid_size - 1 - m, grid_size - 1 - m))
