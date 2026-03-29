"""
renderer.py — Pygame rendering and input handling for the grid arena.
"""

import pygame
import rules
from arena import Action, SHOOT_ACTIONS

# ── Colors ────────────────────────────────────────────────────────
BG = (20, 20, 25)
GRID_LINE = (40, 40, 45)
WALL_COLOR = (80, 80, 90)
FLOOR_COLOR = (30, 30, 35)
P1_COLOR = (70, 130, 255)
P2_COLOR = (255, 70, 70)
PROJ_COLOR = (255, 220, 60)
PICKUP_COLOR = (60, 220, 80)
PICKUP_INACTIVE = (40, 60, 40)
HP_BG = (50, 50, 55)
HP_GREEN = (80, 200, 80)
HP_RED = (200, 60, 60)
TEXT_COLOR = (200, 200, 200)
SIDEBAR_BG = (25, 25, 30)
HIT_FLASH = (255, 255, 200)

CELL = 40  # pixels per grid cell
SIDEBAR_W = 220


class Renderer:
    def __init__(self, watch_mode=False, p1_name=None, p2_name=None):
        pygame.init()
        self.grid_px = rules.GRID_SIZE * CELL
        self.width = self.grid_px + SIDEBAR_W
        self.height = self.grid_px
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("Grid Arena Deathmatch")
        self.font = pygame.font.SysFont("monospace", 16)
        self.font_big = pygame.font.SysFont("monospace", 22, bold=True)
        self.clock = pygame.time.Clock()
        self.hit_timers = {0: 0, 1: 0}  # flash on hit
        self.watch_mode = watch_mode
        self.p1_name = p1_name or "P1"
        self.p2_name = p2_name or "P2"

    def draw(self, state):
        self.screen.fill(BG)
        self._draw_grid(state)
        self._draw_pickups(state)
        self._draw_projectiles(state)
        self._draw_players(state)
        self._draw_sidebar(state)
        pygame.display.flip()

    def _draw_grid(self, state):
        for y in range(rules.GRID_SIZE):
            for x in range(rules.GRID_SIZE):
                rect = pygame.Rect(x * CELL, y * CELL, CELL, CELL)
                color = WALL_COLOR if state.grid[y][x] == 1 else FLOOR_COLOR
                pygame.draw.rect(self.screen, color, rect)
                pygame.draw.rect(self.screen, GRID_LINE, rect, 1)

    def _draw_players(self, state):
        for p in state.players:
            color = P1_COLOR if p.id == 0 else P2_COLOR

            # Flash on recent hit
            if self.hit_timers[p.id] > 0:
                color = HIT_FLASH
                self.hit_timers[p.id] -= 1

            cx = p.x * CELL + CELL // 2
            cy = p.y * CELL + CELL // 2
            radius = CELL // 2 - 4

            # Body
            pygame.draw.circle(self.screen, color, (cx, cy), radius)

            # Facing indicator (small triangle)
            fx, fy = p.facing_x, p.facing_y
            tip_x = cx + fx * (radius + 4)
            tip_y = cy + fy * (radius + 4)
            pygame.draw.circle(self.screen, (255, 255, 255), (int(tip_x), int(tip_y)), 3)

            # HP bar above player
            bar_w = CELL - 4
            bar_h = 5
            bar_x = p.x * CELL + 2
            bar_y = p.y * CELL - 8
            hp_frac = max(0, p.hp / rules.MAX_HP)
            pygame.draw.rect(self.screen, HP_BG, (bar_x, bar_y, bar_w, bar_h))
            hp_color = HP_GREEN if hp_frac > 0.3 else HP_RED
            pygame.draw.rect(self.screen, hp_color, (bar_x, bar_y, int(bar_w * hp_frac), bar_h))

            # Cooldown indicator
            if p.cooldown > 0:
                cd_text = self.font.render(f"{p.cooldown}", True, (180, 180, 60))
                self.screen.blit(cd_text, (cx - 4, cy + radius + 2))

    def _draw_projectiles(self, state):
        for proj in state.projectiles:
            cx = proj.x * CELL + CELL // 2
            cy = proj.y * CELL + CELL // 2
            pygame.draw.circle(self.screen, PROJ_COLOR, (cx, cy), 5)
            # Trail
            tx = cx - proj.dx * 6
            ty = cy - proj.dy * 6
            pygame.draw.line(self.screen, (180, 160, 40), (cx, cy), (tx, ty), 2)

    def _draw_pickups(self, state):
        for pickup in state.pickups:
            cx = pickup.x * CELL + CELL // 2
            cy = pickup.y * CELL + CELL // 2
            if pickup.active:
                pygame.draw.rect(self.screen, PICKUP_COLOR,
                                 (cx - 6, cy - 6, 12, 12), border_radius=2)
                # Cross
                pygame.draw.line(self.screen, (255, 255, 255), (cx - 3, cy), (cx + 3, cy), 2)
                pygame.draw.line(self.screen, (255, 255, 255), (cx, cy - 3), (cx, cy + 3), 2)
            else:
                pygame.draw.rect(self.screen, PICKUP_INACTIVE,
                                 (cx - 6, cy - 6, 12, 12), border_radius=2)

    def _draw_sidebar(self, state):
        sx = self.grid_px
        pygame.draw.rect(self.screen, SIDEBAR_BG, (sx, 0, SIDEBAR_W, self.height))
        pygame.draw.line(self.screen, GRID_LINE, (sx, 0), (sx, self.height), 2)

        y = 20

        # Title
        title = self.font_big.render("ARENA", True, TEXT_COLOR)
        self.screen.blit(title, (sx + 20, y))
        y += 40

        # Tick
        tick_text = self.font.render(f"Tick: {state.tick}/{rules.MAX_TICKS}", True, TEXT_COLOR)
        self.screen.blit(tick_text, (sx + 20, y))
        y += 35

        # Player stats
        for p in state.players:
            color = P1_COLOR if p.id == 0 else P2_COLOR
            if self.watch_mode:
                label = self.p1_name.upper() if p.id == 0 else self.p2_name.upper()
            else:
                label = "YOU" if p.id == 0 else "BOT"
            name = self.font_big.render(f"P{p.id + 1} ({label})", True, color)
            self.screen.blit(name, (sx + 20, y))
            y += 28

            hp_text = self.font.render(f"HP: {max(0, p.hp)}/{rules.MAX_HP}", True, TEXT_COLOR)
            self.screen.blit(hp_text, (sx + 30, y))
            y += 22

            # HP bar
            bar_w = SIDEBAR_W - 60
            bar_h = 12
            hp_frac = max(0, p.hp / rules.MAX_HP)
            pygame.draw.rect(self.screen, HP_BG, (sx + 30, y, bar_w, bar_h))
            hp_color = HP_GREEN if hp_frac > 0.3 else HP_RED
            pygame.draw.rect(self.screen, hp_color, (sx + 30, y, int(bar_w * hp_frac), bar_h))
            y += 25

            cd_text = self.font.render(f"Cooldown: {p.cooldown}", True, TEXT_COLOR)
            self.screen.blit(cd_text, (sx + 30, y))
            y += 35

        # Controls
        y += 20
        pygame.draw.line(self.screen, GRID_LINE, (sx + 10, y), (sx + SIDEBAR_W - 10, y))
        y += 15
        controls = [
            "Controls:",
            "WASD  - Move",
            "Arrows- Shoot",
            "R     - Restart",
            "ESC   - Quit",
        ]
        for line in controls:
            t = self.font.render(line, True, (140, 140, 140))
            self.screen.blit(t, (sx + 20, y))
            y += 20

        # Game over
        if state.game_over:
            y += 30
            # Show timeout indicator (BUG-1 fix)
            if state.tick >= rules.MAX_TICKS:
                timeout_text = self.font_big.render("TIMEOUT!", True, (255, 180, 60))
                self.screen.blit(timeout_text, (sx + 20, y))
                y += 28
            if state.winner is not None:
                if self.watch_mode:
                    winner_name = self.p1_name.upper() if state.winner == 0 else self.p2_name.upper()
                    w_label = f"{winner_name} WINS!"
                else:
                    w_label = "YOU WIN!" if state.winner == 0 else "BOT WINS!"
                w_color = P1_COLOR if state.winner == 0 else P2_COLOR
            else:
                w_label = "DRAW!"
                w_color = TEXT_COLOR
            result = self.font_big.render(w_label, True, w_color)
            self.screen.blit(result, (sx + 20, y))
            y += 30
            restart = self.font.render("Press R to restart", True, (140, 140, 140))
            self.screen.blit(restart, (sx + 20, y))

    def notify_hit(self, player_id):
        self.hit_timers[player_id] = 4

    def tick(self):
        self.clock.tick(rules.TICK_RATE)


def get_human_action():
    """Read keyboard state and return an Action for the human player."""
    keys = pygame.key.get_pressed()

    # Shooting takes priority (arrow keys)
    if keys[pygame.K_UP]:
        return Action.SHOOT_UP
    if keys[pygame.K_DOWN]:
        return Action.SHOOT_DOWN
    if keys[pygame.K_LEFT]:
        return Action.SHOOT_LEFT
    if keys[pygame.K_RIGHT]:
        return Action.SHOOT_RIGHT

    # Movement (WASD)
    if keys[pygame.K_w]:
        return Action.MOVE_UP
    if keys[pygame.K_s]:
        return Action.MOVE_DOWN
    if keys[pygame.K_a]:
        return Action.MOVE_LEFT
    if keys[pygame.K_d]:
        return Action.MOVE_RIGHT

    return Action.NONE
