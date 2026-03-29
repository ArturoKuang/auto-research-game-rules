"""
rules.py — THE ONE FILE THE AGENT EDITS.

This defines all tunable game parameters and mechanic hooks for
the grid arena deathmatch. The agentic loop modifies this file,
runs evaluate.py, and keeps or discards based on the composite score.
"""

# === Grid ===
GRID_SIZE = 15
WALL_DENSITY = 0.15  # fraction of interior tiles that are walls

# === Player ===
MAX_HP = 100
MOVE_SPEED = 1  # tiles per action (always 1 for grid movement)

# === Combat ===
ATTACK_DAMAGE = 20
PROJECTILE_SPEED = 2  # tiles moved per tick
PROJECTILE_RANGE = 8  # max tiles before projectile expires
ATTACK_COOLDOWN = 5   # ticks between shots

# === Pickups ===
HEALTH_PACK_HEAL = 30
HEALTH_PACK_COUNT = 3
PICKUP_RESPAWN_TICKS = 60

# === Game ===
MAX_TICKS = 500
TICK_RATE = 10  # ticks per second (visual mode only)

# === Spawn ===
SPAWN_MARGIN = 2  # tiles from corner


# ---------- Mechanic hooks (agent can modify logic) ----------

def on_hit(attacker, defender, damage):
    """Called when a projectile hits a player. Return actual damage dealt."""
    return damage


def on_pickup(player, pickup_type):
    """Called when a player picks up an item. Return heal amount."""
    return HEALTH_PACK_HEAL


def spawn_positions(grid_size):
    """Return ((x1,y1), (x2,y2)) spawn positions — must be rotationally symmetric."""
    m = SPAWN_MARGIN
    return ((m, m), (grid_size - 1 - m, grid_size - 1 - m))
