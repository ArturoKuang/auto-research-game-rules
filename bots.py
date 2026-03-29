"""
bots.py — Three tiers of game-playing agents for evaluation.

RandomBot  — uniform random legal actions
GreedyBot  — heuristic rules (shoot if aligned, chase enemy, grab health)
MCTSBot    — Monte Carlo tree search with random rollouts
"""

import math
import random
from collections import deque

import rules
from arena import (Action, MOVE_ACTIONS, SHOOT_ACTIONS, DIRECTION,
                   GameState, step_state)


# ── Random Bot ───────────────────────────────────────────────────

class RandomBot:
    def get_action(self, state, player_id):
        return random.choice(list(Action))


# ── Greedy Bot ───────────────────────────────────────────────────

class GreedyBot:
    """Simple heuristic bot: shoot when aligned, flee when low, chase otherwise."""

    def __init__(self, noise=0.1):
        self.noise = noise  # probability of random action (avoids deterministic loops)

    def get_action(self, state, player_id):
        if random.random() < self.noise:
            return random.choice(list(Action))

        me = state.players[player_id]
        enemy = state.players[1 - player_id]

        # Dodge incoming projectile if one is about to hit us
        dodge = self._dodge_projectile(state, me)
        if dodge is not None:
            return dodge

        # Shoot if we can and cooldown is ready
        if me.cooldown <= 0:
            shot = self._try_shoot(state, me, enemy)
            if shot is not None:
                return shot

        # Move toward health pack if HP is low
        if me.hp < rules.MAX_HP * 0.5:
            nearest = self._nearest_pickup(state, me)
            if nearest is not None:
                move = self._move_toward(state, me, nearest.x, nearest.y)
                if move is not None:
                    return move

        # Move toward enemy
        move = self._move_toward(state, me, enemy.x, enemy.y)
        if move is not None:
            return move

        return Action.NONE

    def _try_shoot(self, state, me, enemy):
        """Return shoot action if player is axis-aligned with enemy and has clear line."""
        if me.x == enemy.x:
            dy = 1 if enemy.y > me.y else -1
            dist = abs(enemy.y - me.y)
            if dist <= rules.PROJECTILE_RANGE and self._clear_line(state, me.x, me.y, 0, dy, dist):
                return Action.SHOOT_DOWN if dy > 0 else Action.SHOOT_UP
        if me.y == enemy.y:
            dx = 1 if enemy.x > me.x else -1
            dist = abs(enemy.x - me.x)
            if dist <= rules.PROJECTILE_RANGE and self._clear_line(state, me.x, me.y, dx, 0, dist):
                return Action.SHOOT_RIGHT if dx > 0 else Action.SHOOT_LEFT
        return None

    @staticmethod
    def _clear_line(state, sx, sy, dx, dy, dist):
        for i in range(1, dist):
            if state.grid[sy + i * dy][sx + i * dx] == 1:
                return False
        return True

    def _dodge_projectile(self, state, me):
        """If a projectile will hit us within 2 ticks, move perpendicular."""
        for proj in state.projectiles:
            if proj.owner == me.id:
                continue
            # Check if projectile is heading toward us
            for steps in range(1, rules.PROJECTILE_SPEED * 2 + 1):
                px = proj.x + proj.dx * steps
                py = proj.y + proj.dy * steps
                if px == me.x and py == me.y:
                    # Dodge perpendicular
                    perp_dirs = []
                    if proj.dx != 0:  # horizontal projectile → dodge vertically
                        perp_dirs = [Action.MOVE_UP, Action.MOVE_DOWN]
                    else:  # vertical projectile → dodge horizontally
                        perp_dirs = [Action.MOVE_LEFT, Action.MOVE_RIGHT]
                    random.shuffle(perp_dirs)
                    for d in perp_dirs:
                        ddx, ddy = DIRECTION[d]
                        nx, ny = me.x + ddx, me.y + ddy
                        if (0 <= nx < rules.GRID_SIZE and 0 <= ny < rules.GRID_SIZE
                                and state.grid[ny][nx] == 0):
                            return d
                    break
        return None

    def _nearest_pickup(self, state, me):
        best, best_dist = None, float("inf")
        for pickup in state.pickups:
            if pickup.active:
                d = abs(pickup.x - me.x) + abs(pickup.y - me.y)
                if d < best_dist:
                    best_dist = d
                    best = pickup
        return best

    def _move_toward(self, state, me, tx, ty):
        """BFS shortest path, return the first-step action."""
        path = self._bfs(state, (me.x, me.y), (tx, ty), me.id)
        if path and len(path) > 1:
            dx = path[1][0] - path[0][0]
            dy = path[1][1] - path[0][1]
            for action in MOVE_ACTIONS:
                if DIRECTION[action] == (dx, dy):
                    return action
        return None

    @staticmethod
    def _bfs(state, start, end, my_id):
        size = rules.GRID_SIZE
        other = state.players[1 - my_id]
        # Don't block the destination tile (we need to pathfind TO the enemy)
        blocked = set()
        if (other.x, other.y) != end:
            blocked.add((other.x, other.y))
        visited = {start: None}
        q = deque([start])
        while q:
            x, y = q.popleft()
            if (x, y) == end:
                path = []
                pos = end
                while pos is not None:
                    path.append(pos)
                    pos = visited[pos]
                return path[::-1]
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                nx, ny = x + dx, y + dy
                if (0 <= nx < size and 0 <= ny < size
                        and (nx, ny) not in visited
                        and state.grid[ny][nx] == 0
                        and (nx, ny) not in blocked):
                    visited[(nx, ny)] = (x, y)
                    q.append((nx, ny))
        return None


# ── MCTS Bot (flat Monte Carlo with greedy rollouts) ─────────────

class MCTSBot:
    """Evaluates each root action via Monte Carlo simulation with fast greedy rollouts."""

    def __init__(self, simulations=180, rollout_depth=40):
        self.simulations = simulations
        self.rollout_depth = rollout_depth
        self._actions = list(Action)

    def get_action(self, state, player_id):
        best_action = Action.NONE
        best_value = -float("inf")
        sims_per_action = max(2, self.simulations // len(self._actions))

        for action in self._actions:
            total = 0.0
            for _ in range(sims_per_action):
                sim = state.copy()
                opp = self._fast_greedy(sim, 1 - player_id)
                step_state(sim, {player_id: action, 1 - player_id: opp})

                for _ in range(self.rollout_depth):
                    if sim.game_over:
                        break
                    a_me = self._fast_greedy(sim, player_id)
                    a_opp = self._fast_greedy(sim, 1 - player_id)
                    step_state(sim, {player_id: a_me, 1 - player_id: a_opp})

                total += self._evaluate(sim, player_id)

            avg = total / sims_per_action
            if avg > best_value:
                best_value = avg
                best_action = action

        return best_action

    # ── fast greedy (no BFS, used in rollouts) ──

    @staticmethod
    def _fast_greedy(state, pid):
        me = state.players[pid]
        enemy = state.players[1 - pid]

        if random.random() < 0.25:
            return random.choice(list(Action))

        # Shoot if axis-aligned and in range
        if me.cooldown <= 0:
            if me.x == enemy.x:
                dy = 1 if enemy.y > me.y else -1
                dist = abs(enemy.y - me.y)
                if dist <= rules.PROJECTILE_RANGE:
                    # Quick wall check
                    clear = all(state.grid[me.y + i * dy][me.x] == 0 for i in range(1, dist))
                    if clear:
                        return Action.SHOOT_DOWN if dy > 0 else Action.SHOOT_UP
            if me.y == enemy.y:
                dx = 1 if enemy.x > me.x else -1
                dist = abs(enemy.x - me.x)
                if dist <= rules.PROJECTILE_RANGE:
                    clear = all(state.grid[me.y][me.x + i * dx] == 0 for i in range(1, dist))
                    if clear:
                        return Action.SHOOT_RIGHT if dx > 0 else Action.SHOOT_LEFT

        # Move toward enemy (Manhattan, no BFS)
        size = rules.GRID_SIZE
        dx = 1 if enemy.x > me.x else (-1 if enemy.x < me.x else 0)
        dy = 1 if enemy.y > me.y else (-1 if enemy.y < me.y else 0)

        # Try primary axis first (whichever is further)
        if abs(enemy.x - me.x) >= abs(enemy.y - me.y):
            order = [(dx, 0), (0, dy)]
        else:
            order = [(0, dy), (dx, 0)]

        for ddx, ddy in order:
            if ddx == 0 and ddy == 0:
                continue
            nx, ny = me.x + ddx, me.y + ddy
            if 0 <= nx < size and 0 <= ny < size and state.grid[ny][nx] == 0:
                if ddx == 1:  return Action.MOVE_RIGHT
                if ddx == -1: return Action.MOVE_LEFT
                if ddy == 1:  return Action.MOVE_DOWN
                if ddy == -1: return Action.MOVE_UP

        return random.choice(list(Action))

    @staticmethod
    def _evaluate(state, player_id):
        if state.game_over:
            if state.winner == player_id:
                return 1.0
            elif state.winner is None:
                return 0.3
            else:
                return 0.0
        me = state.players[player_id]
        opp = state.players[1 - player_id]
        hp_score = me.hp / (me.hp + opp.hp + 1e-6)
        dist = abs(me.x - opp.x) + abs(me.y - opp.y)
        dist_score = 1.0 - dist / (2 * rules.GRID_SIZE)
        return 0.7 * hp_score + 0.3 * dist_score


# ── Bot registry ─────────────────────────────────────────────────

BOTS = {
    "random": RandomBot,
    "greedy": GreedyBot,
    "mcts": MCTSBot,
}
