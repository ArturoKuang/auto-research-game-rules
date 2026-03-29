#!/usr/bin/env python3
"""
play.py — Human-playable entry point for the grid arena deathmatch.

Usage:
    python play.py                  # play vs greedy bot
    python play.py --vs random      # play vs random bot
    python play.py --vs mcts        # play vs MCTS bot
    python play.py --watch           # watch greedy vs mcts
    python play.py --watch --p1 random --p2 greedy
"""

import argparse
import sys
import random

import pygame

import rules
from arena import Arena, Action, step_state
from bots import BOTS, RandomBot, GreedyBot, MCTSBot
from renderer import Renderer, get_human_action


def play_human_vs_bot(bot_name="greedy", seed=None):
    """Human (P1, blue) vs bot (P2, red)."""
    arena = Arena(seed=seed)
    bot = BOTS[bot_name]()
    renderer = Renderer()

    print(f"Playing vs {bot_name} bot. WASD=move, Arrows=shoot, R=restart, ESC=quit")

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                if event.key == pygame.K_r:
                    arena.reset(seed=random.randint(0, 99999))

        if not arena.state.game_over:
            human_action = get_human_action()
            bot_action = bot.get_action(arena.state, 1)
            actions = {0: human_action, 1: bot_action}

            old_hps = [p.hp for p in arena.state.players]
            arena.step(actions)

            # Flash on hit
            for p in arena.state.players:
                if p.hp < old_hps[p.id]:
                    renderer.notify_hit(p.id)

        renderer.draw(arena.state)
        renderer.tick()

    pygame.quit()


def watch_bots(p1_name="greedy", p2_name="mcts", seed=None):
    """Watch two bots play. Press Space to pause, R to restart."""
    arena = Arena(seed=seed)
    bot1 = BOTS[p1_name]()
    bot2 = BOTS[p2_name]()
    renderer = Renderer(watch_mode=True, p1_name=p1_name, p2_name=p2_name)

    print(f"Watching {p1_name} (blue) vs {p2_name} (red). Space=pause, R=restart, ESC=quit")

    paused = False
    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                if event.key == pygame.K_SPACE:
                    paused = not paused
                if event.key == pygame.K_r:
                    arena.reset(seed=random.randint(0, 99999))
                    paused = False

        if not paused and not arena.state.game_over:
            a1 = bot1.get_action(arena.state, 0)
            a2 = bot2.get_action(arena.state, 1)
            actions = {0: a1, 1: a2}

            old_hps = [p.hp for p in arena.state.players]
            arena.step(actions)

            for p in arena.state.players:
                if p.hp < old_hps[p.id]:
                    renderer.notify_hit(p.id)

        renderer.draw(arena.state)
        renderer.tick()

    pygame.quit()


def main():
    parser = argparse.ArgumentParser(description="Grid Arena Deathmatch")
    parser.add_argument("--watch", action="store_true", help="Watch bots play")
    parser.add_argument("--vs", default="greedy", choices=BOTS.keys(),
                        help="Bot to play against (default: greedy)")
    parser.add_argument("--p1", default="greedy", choices=BOTS.keys(),
                        help="Bot for P1 in watch mode")
    parser.add_argument("--p2", default="mcts", choices=BOTS.keys(),
                        help="Bot for P2 in watch mode")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for map")
    args = parser.parse_args()

    if args.watch:
        watch_bots(args.p1, args.p2, seed=args.seed)
    else:
        play_human_vs_bot(args.vs, seed=args.seed)


if __name__ == "__main__":
    main()
