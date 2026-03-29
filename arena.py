"""
arena.py — Game engine for the grid arena deathmatch.

Pure game logic, no rendering. Importable by bots for MCTS simulation.
"""

from enum import IntEnum
from dataclasses import dataclass
from collections import deque
import random
import rules


class Action(IntEnum):
    NONE = 0
    MOVE_UP = 1
    MOVE_DOWN = 2
    MOVE_LEFT = 3
    MOVE_RIGHT = 4
    SHOOT_UP = 5
    SHOOT_DOWN = 6
    SHOOT_LEFT = 7
    SHOOT_RIGHT = 8


MOVE_ACTIONS = {Action.MOVE_UP, Action.MOVE_DOWN, Action.MOVE_LEFT, Action.MOVE_RIGHT}
SHOOT_ACTIONS = {Action.SHOOT_UP, Action.SHOOT_DOWN, Action.SHOOT_LEFT, Action.SHOOT_RIGHT}

DIRECTION = {
    Action.MOVE_UP: (0, -1),
    Action.MOVE_DOWN: (0, 1),
    Action.MOVE_LEFT: (-1, 0),
    Action.MOVE_RIGHT: (1, 0),
    Action.SHOOT_UP: (0, -1),
    Action.SHOOT_DOWN: (0, 1),
    Action.SHOOT_LEFT: (-1, 0),
    Action.SHOOT_RIGHT: (1, 0),
}


@dataclass
class Player:
    x: int
    y: int
    hp: int
    facing_x: int = 1
    facing_y: int = 0
    cooldown: int = 0
    id: int = 0


@dataclass
class Projectile:
    x: int
    y: int
    dx: int
    dy: int
    owner: int
    damage: int
    remaining: int  # tiles left before expiry


@dataclass
class Pickup:
    x: int
    y: int
    active: bool = True
    respawn_timer: int = 0


class GameState:
    __slots__ = ("grid", "players", "projectiles", "pickups",
                 "tick", "game_over", "winner", "events")

    def __init__(self, grid, players, projectiles, pickups,
                 tick=0, game_over=False, winner=None):
        self.grid = grid
        self.players = players
        self.projectiles = projectiles
        self.pickups = pickups
        self.tick = tick
        self.game_over = game_over
        self.winner = winner
        self.events = []  # per-tick events for metrics: ("hit", pid), ("pickup", pid), ("near_miss", pid)

    def copy(self):
        return GameState(
            grid=self.grid,  # immutable during game — safe to share
            players=[Player(p.x, p.y, p.hp, p.facing_x, p.facing_y, p.cooldown, p.id)
                     for p in self.players],
            projectiles=[Projectile(p.x, p.y, p.dx, p.dy, p.owner, p.damage, p.remaining)
                         for p in self.projectiles],
            pickups=[Pickup(p.x, p.y, p.active, p.respawn_timer)
                     for p in self.pickups],
            tick=self.tick,
            game_over=self.game_over,
            winner=self.winner,
        )


# ── Grid generation ──────────────────────────────────────────────

def _generate_grid(rng):
    size = rules.GRID_SIZE
    grid = [[0] * size for _ in range(size)]

    # Walls with 180-degree rotational symmetry
    for y in range(size):
        for x in range(size):
            if y < size // 2 or (y == size // 2 and x < size // 2):
                if rng.random() < rules.WALL_DENSITY:
                    grid[y][x] = 1
                    grid[size - 1 - y][size - 1 - x] = 1

    # Clear 3×3 area around each spawn
    p1, p2 = rules.spawn_positions(size)
    for pos in (p1, p2):
        for dy in range(-1, 2):
            for dx in range(-1, 2):
                nx, ny = pos[0] + dx, pos[1] + dy
                if 0 <= nx < size and 0 <= ny < size:
                    grid[ny][nx] = 0

    # Ensure spawns are connected
    if not _connected(grid, p1, p2):
        _carve_path(grid, p1, p2)

    return grid


def _connected(grid, start, end):
    size = len(grid)
    visited = {start}
    q = deque([start])
    while q:
        x, y = q.popleft()
        if (x, y) == end:
            return True
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < size and 0 <= ny < size and (nx, ny) not in visited and grid[ny][nx] == 0:
                visited.add((nx, ny))
                q.append((nx, ny))
    return False


def _carve_path(grid, start, end):
    x, y = start
    ex, ey = end
    while (x, y) != (ex, ey):
        grid[y][x] = 0
        if x < ex:
            x += 1
        elif x > ex:
            x -= 1
        elif y < ey:
            y += 1
        elif y > ey:
            y -= 1
    grid[ey][ex] = 0


# ── Initial state ────────────────────────────────────────────────

def create_initial_state(seed=None):
    rng = random.Random(seed)
    grid = _generate_grid(rng)
    p1, p2 = rules.spawn_positions(rules.GRID_SIZE)

    players = [
        Player(x=p1[0], y=p1[1], hp=rules.MAX_HP, id=0),
        Player(x=p2[0], y=p2[1], hp=rules.MAX_HP, id=1),
    ]

    # Place health packs on empty tiles away from spawns
    spawn_set = {p1, p2}
    candidates = []
    for y in range(rules.GRID_SIZE):
        for x in range(rules.GRID_SIZE):
            if grid[y][x] == 0 and (x, y) not in spawn_set:
                d = min(abs(x - p1[0]) + abs(y - p1[1]),
                        abs(x - p2[0]) + abs(y - p2[1]))
                if d >= 3:
                    candidates.append((x, y))
    rng.shuffle(candidates)
    pickups = [Pickup(x=cx, y=cy) for cx, cy in candidates[:rules.HEALTH_PACK_COUNT]]

    return GameState(grid=grid, players=players, projectiles=[], pickups=pickups)


# ── Step function (the heart of the engine) ──────────────────────

def step_state(state, actions):
    """Advance state by one tick. Mutates state in place. Returns state."""
    if state.game_over:
        return state

    state.tick += 1
    state.events = []
    size = rules.GRID_SIZE

    # ── 1. Resolve movement (simultaneous) ──
    targets = {}
    for pid in (0, 1):
        action = actions.get(pid, Action.NONE)
        p = state.players[pid]
        if action in MOVE_ACTIONS:
            dx, dy = DIRECTION[action]
            p.facing_x, p.facing_y = dx, dy
            nx, ny = p.x + dx, p.y + dy
            if 0 <= nx < size and 0 <= ny < size and state.grid[ny][nx] == 0:
                targets[pid] = (nx, ny)

    # Collision: both moving to same tile → neither moves
    if len(targets) == 2 and targets[0] == targets[1]:
        targets.clear()
    else:
        # Prevent moving onto the other player's final position
        for pid in list(targets):
            other = 1 - pid
            other_pos = targets.get(other, (state.players[other].x, state.players[other].y))
            if targets[pid] == other_pos:
                del targets[pid]

    # Prevent swapping positions (BUG-6 fix)
    if (0 in targets and 1 in targets
            and targets[0] == (state.players[1].x, state.players[1].y)
            and targets[1] == (state.players[0].x, state.players[0].y)):
        targets.clear()

    for pid, (nx, ny) in targets.items():
        state.players[pid].x = nx
        state.players[pid].y = ny

    # ── 2. Resolve shooting ──
    for pid in (0, 1):
        action = actions.get(pid, Action.NONE)
        p = state.players[pid]
        if action in SHOOT_ACTIONS:
            dx, dy = DIRECTION[action]
            p.facing_x, p.facing_y = dx, dy
            if p.cooldown <= 0:
                state.projectiles.append(Projectile(
                    x=p.x, y=p.y, dx=dx, dy=dy,
                    owner=pid, damage=rules.ATTACK_DAMAGE,
                    remaining=rules.PROJECTILE_RANGE,
                ))
                p.cooldown = rules.ATTACK_COOLDOWN

    # ── 3. Move projectiles + detect hits ──
    surviving = []
    pending_hits = []  # (attacker_pid, defender_pid, base_damage)

    # Snapshot alive status so recoil from one hit can't make a player
    # intangible to a simultaneous projectile (BUG-5 fix)
    alive_at_start = {p.id: p.hp > 0 for p in state.players}

    for proj in state.projectiles:
        dead = False
        for _ in range(rules.PROJECTILE_SPEED):
            proj.x += proj.dx
            proj.y += proj.dy
            proj.remaining -= 1

            # Out of bounds or wall
            if not (0 <= proj.x < size and 0 <= proj.y < size) or state.grid[proj.y][proj.x] == 1:
                dead = True
                break

            # Hit player (use start-of-phase alive check)
            for p in state.players:
                if p.id != proj.owner and p.x == proj.x and p.y == proj.y and alive_at_start[p.id]:
                    pending_hits.append((proj.owner, p.id, proj.damage))
                    dead = True
                    break

            if dead or proj.remaining <= 0:
                break

        if not dead and proj.remaining > 0:
            surviving.append(proj)
        elif not dead:
            # Expired — check near-miss (projectile expired within 2 tiles of enemy)
            for p in state.players:
                if p.id != proj.owner:
                    dist = abs(proj.x - p.x) + abs(proj.y - p.y)
                    if dist <= 2:
                        state.events.append(("near_miss", p.id))

    state.projectiles = surviving

    # Apply all hits simultaneously (BUG-5 fix: removes P0/P1 order bias)
    for attacker_pid, defender_pid, base_damage in pending_hits:
        attacker = state.players[attacker_pid]
        defender = state.players[defender_pid]
        old_attacker_hp = attacker.hp
        dmg = rules.on_hit(attacker, defender, base_damage)
        defender.hp = max(0, defender.hp - dmg)   # BUG-4 fix: HP floor
        state.events.append(("hit", defender_pid, dmg))
        recoil = old_attacker_hp - attacker.hp
        if recoil > 0:
            state.events.append(("recoil", attacker_pid, recoil))

    # ── 4. Track near-misses for projectiles that passed close ──
    for proj in state.projectiles:
        for p in state.players:
            if p.id != proj.owner and abs(proj.x - p.x) + abs(proj.y - p.y) == 1:
                state.events.append(("near_miss", p.id))

    # ── 5. Pickups ──
    for pickup in state.pickups:
        if pickup.active:
            for p in state.players:
                if p.x == pickup.x and p.y == pickup.y and p.hp < rules.MAX_HP:
                    heal = rules.on_pickup(p, "health")
                    actual_heal = min(heal, rules.MAX_HP - p.hp)
                    p.hp = min(p.hp + heal, rules.MAX_HP)
                    pickup.active = False
                    pickup.respawn_timer = rules.PICKUP_RESPAWN_TICKS
                    state.events.append(("pickup", p.id, actual_heal))
                    break
        else:
            pickup.respawn_timer -= 1
            if pickup.respawn_timer <= 0:
                pickup.active = True

    # ── 6. Cooldowns ──
    for p in state.players:
        if p.cooldown > 0:
            p.cooldown -= 1

    # ── 7. Win condition ──
    alive = [p for p in state.players if p.hp > 0]
    if len(alive) < 2:
        state.game_over = True
        if len(alive) == 1:
            state.winner = alive[0].id
        else:
            state.winner = None  # both died same tick → draw
    elif state.tick >= rules.MAX_TICKS:
        state.game_over = True
        hp0, hp1 = state.players[0].hp, state.players[1].hp
        if hp0 > hp1:
            state.winner = 0
        elif hp1 > hp0:
            state.winner = 1
        else:
            state.winner = None

    return state


# ── Convenience wrapper ──────────────────────────────────────────

class Arena:
    """Wraps state creation + stepping for simple use."""

    def __init__(self, seed=None):
        self.state = create_initial_state(seed)

    def step(self, actions):
        return step_state(self.state, actions)

    def reset(self, seed=None):
        self.state = create_initial_state(seed)
        return self.state
