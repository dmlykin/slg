"""Bootstrap: window, fixed-timestep loop (60 Hz sim + per-frame render), input."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pygame

from slg.audio import AudioSystem
from slg.core.level import LevelSpec
from slg.core.menu import (
    ACTION_NEW_GAME,
    ACTION_NONE,
    ACTION_QUIT,
    MainMenu,
)
from slg.core.player import InputIntents
from slg.core.progress import Progress, save_exists
from slg.core.session import Session
from slg.render.background import Background
from slg.render.camera import SCREEN_H, SCREEN_W
from slg.render.menu import MenuRenderer
from slg.render.renderer import Renderer
from slg.render.terrain import TerrainRenderer

# In a PyInstaller bundle the entry script is top-level, so __file__ points at
# the bundle root: data lands at <_MEIPASS>/slg/data (see --add-data in CI).
if hasattr(sys, "_MEIPASS"):
    DATA_DIR = Path(sys._MEIPASS) / "slg" / "data"
else:
    DATA_DIR = Path(__file__).resolve().parent / "data"
LEVEL_KEYS = ["hub", "swamp", "glass", "well", "end"]
LEVELS = {key: DATA_DIR / f"level_0{i}.json" for i, key in enumerate(LEVEL_KEYS)}

VICTORY_TEXT = {
    "swamp": ("СЕРДЦЕ УМОЛКЛО", "Мир дышит. Пока что."),
    "glass": ("СТЕКЛО МОЛЧИТ", "Пустыня остыла. Близнецы разбиты."),
    "well": ("КОЛОДЕЦ УМОЛК", "Спуск окончен."),
    "end": ("НИЧТО ОТСТУПИЛО", "Мир обрёл плотность. Возвращайся."),
}
VICTORY_HINT = "E — вернуться"
HUB_FINALE_TEXT = ("СНЯТИЕ ТЯГОТ", "Все тяготы сняты. КОНЕЦ ДЕМО.",
                   "E — остаться в мире")
HUB_GATE_TEXT = ("ПУТЬ К КОНЦУ ОТКРЫТ",
                 "Все тяготы сняты. У правого края святилища ждёт разлом.",
                 "E — идти")
HUB_SAVED_TEXT = ("ВСЕ ТЯГОТЫ СНЯТЫ",
                  "Мир обрёл плотность. Ему больше не нужны ни Старое начало, ни Конец.",
                  "E — остаться в мире")
HUB_KEY = "hub"


def _new_intents() -> InputIntents:
    return InputIntents()


def _consume_one_shots(intents: InputIntents) -> None:
    intents.jump_pressed = False
    intents.roll_pressed = False
    intents.light_pressed = False
    intents.heavy_pressed = False
    intents.heal_pressed = False
    intents.interact_pressed = False


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="slg", description="Gibnushchiy mir")
    parser.add_argument("--level", type=int, default=None, metavar="N",
                        help=f"start at level N (0..{len(LEVEL_KEYS) - 1}), skipping the menu; 0 is the hub")
    parser.add_argument("--debug", action="store_true",
                        help="PageDown/PageUp switch levels at any time")
    parser.add_argument("--edit", action="store_true",
                        help="open the in-game level editor for the chosen level")
    return parser.parse_args(argv)


def _clamp_level(index: int) -> int:
    return max(0, min(len(LEVEL_KEYS) - 1, index))


def load_level(index: int, progress: Progress,
               bake_cache: dict[str, tuple[Background, TerrainRenderer]] | None = None,
               ) -> tuple[Session, Renderer, AudioSystem]:
    index = _clamp_level(index)
    key = LEVEL_KEYS[index]
    spec = LevelSpec.load(LEVELS[key])
    session = Session(spec=spec, progress=progress, level_key=key)
    finale_text = HUB_SAVED_TEXT if progress.is_defeated("end") else HUB_GATE_TEXT
    if key == HUB_KEY:
        title, subtitle, hint = finale_text
    else:
        title, subtitle = VICTORY_TEXT[key]
        hint = VICTORY_HINT
    baked = bake_cache.get(key) if bake_cache is not None else None
    renderer = Renderer(session, victory_title=title, victory_subtitle=subtitle,
                        victory_hint=hint, finale_title=finale_text[0],
                        finale_subtitle=finale_text[1],
                        finale_hint=finale_text[2],
                        background=baked[0] if baked else None,
                        terrain=baked[1] if baked else None)
    if bake_cache is not None and baked is None:
        bake_cache[key] = (renderer.background, renderer.terrain)
    audio = AudioSystem(session.bus, theme=spec.theme)
    pygame.display.set_caption(f"Гибнущий мир — {spec.name}")
    return session, renderer, audio


def advance_fixed_steps(session: Session, intents: InputIntents,
                        accumulator: float) -> tuple[float, bool]:
    """Run whole fixed steps; consume one-shot presses after the first live step.

    Returns (remaining_accumulator, stepped). Hit-stop steps keep one-shots
    buffered so a press during impact freeze still fires on the next live step.
    """
    fixed_dt = session.cfg.physics.fixed_dt
    stepped = False
    while accumulator >= fixed_dt:
        frozen = session.hit_pause_timer > 0.0
        session.update(fixed_dt, intents)
        if not frozen:
            _consume_one_shots(intents)
            stepped = True
        accumulator -= fixed_dt
    return accumulator, stepped


def _run_menu(screen: pygame.Surface, clock: pygame.time.Clock,
              renderer: MenuRenderer, menu: MainMenu,
              progress: Progress) -> tuple[str, Progress]:
    """Run the main-menu loop until an action is chosen or the window closes."""
    start_ticks = pygame.time.get_ticks()
    while True:
        clock.tick(60)
        action = ACTION_NONE
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return ACTION_QUIT, progress
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_w):
                    menu.move(-1)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    menu.move(1)
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER,
                                   pygame.K_SPACE, pygame.K_e):
                    action = menu.activate()
                elif event.key == pygame.K_ESCAPE:
                    menu.back()
            elif event.type == pygame.MOUSEMOTION:
                if menu.confirming is not None:
                    choice = renderer.confirm_at(event.pos)
                    if choice is not None:
                        menu.confirm_selected = choice
                else:
                    item = renderer.item_at(event.pos)
                    if item is not None:
                        menu.hover(item)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if menu.confirming is not None:
                    choice = renderer.confirm_at(event.pos)
                    if choice is not None:
                        menu.confirm_selected = choice
                        action = menu.activate()
                else:
                    item = renderer.item_at(event.pos)
                    if item is not None:
                        menu.hover(item)
                        action = menu.activate()
            if action != ACTION_NONE:
                break
        if action != ACTION_NONE:
            if action == ACTION_NEW_GAME:
                progress = Progress()
            return action, progress

        elapsed = (pygame.time.get_ticks() - start_ticks) / 1000.0
        renderer.draw(screen, menu, progress, elapsed)
        pygame.display.flip()


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    start_index = _clamp_level(args.level) if args.level is not None else None
    if args.edit:
        from slg.editor import run_editor

        return run_editor(LEVELS[LEVEL_KEYS[start_index or 0]])
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    clock = pygame.time.Clock()

    progress = Progress.load()
    if start_index is None:
        menu = MainMenu(has_save=save_exists())
        action, progress = _run_menu(screen, clock, MenuRenderer(), menu, progress)
        if action == ACTION_QUIT:
            pygame.quit()
            return 0
        start_index = 0
    level_index = start_index
    travel_requests: list[str] = []
    bake_cache: dict[str, tuple[Background, TerrainRenderer]] = {}

    def wire(session: Session, key: str) -> None:
        """Each Session owns a fresh EventBus — subscribe after every load."""
        session.bus.subscribe("travel",
                              lambda target: travel_requests.append(target))

        def on_victory() -> None:
            nonlocal progress
            progress = (progress.mark_defeated(key)
                        .with_substance(session.player.substance))
            progress.save()

        session.bus.subscribe("victory", on_victory)

        def on_substance_relieved(amount: float) -> None:
            nonlocal progress
            progress = (progress.with_deposit(amount)
                        .with_substance(session.player.substance))
            progress.save()

        session.bus.subscribe("substance_relieved", on_substance_relieved)

        def on_manifestation_completed(manifestation, substance: float) -> None:
            nonlocal progress
            progress = (progress.mark_manifested(manifestation.id)
                        .with_substance(substance))
            progress.save()

        session.bus.subscribe("manifestation_completed", on_manifestation_completed)

    session, renderer, audio = load_level(level_index, progress, bake_cache)
    wire(session, LEVEL_KEYS[level_index])
    audio.set_ambient(True)
    ambient_on = True

    intents = _new_intents()
    paused = False
    accumulator = 0.0

    running = True
    while running:
        frame_time = clock.tick(60) / 1000.0

        switch_to: int | None = None
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    paused = not paused
                elif event.key == pygame.K_m:
                    ambient_on = not ambient_on
                    audio.set_ambient(ambient_on)
                elif args.debug and event.key in (pygame.K_PAGEDOWN, pygame.K_PAGEUP):
                    step = 1 if event.key == pygame.K_PAGEDOWN else -1
                    switch_to = _clamp_level(level_index + step)
                elif session.victory and event.key == pygame.K_e:
                    switch_to = LEVEL_KEYS.index(HUB_KEY)
                elif not paused and not session.victory:
                    if event.key == pygame.K_SPACE:
                        intents.jump_pressed = True
                    elif event.key == pygame.K_j:
                        intents.light_pressed = True
                    elif event.key == pygame.K_k:
                        intents.heavy_pressed = True
                    elif event.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_l):
                        intents.roll_pressed = True
                    elif event.key == pygame.K_q:
                        intents.heal_pressed = True
                    elif event.key == pygame.K_e:
                        intents.interact_pressed = True

        if switch_to is None and travel_requests:
            target = travel_requests.pop(0)
            if target in LEVELS:
                switch_to = LEVEL_KEYS.index(target)
            else:
                print(f"unknown travel target: {target}", file=sys.stderr)
        travel_requests.clear()

        if switch_to is not None and switch_to != level_index:
            # the anchor carries over: portal, defeat and post-victory travel
            progress = progress.with_substance(session.player.substance)
            progress.save()
            level_index = switch_to
            session, renderer, audio = load_level(level_index, progress, bake_cache)
            wire(session, LEVEL_KEYS[level_index])
            audio.set_ambient(ambient_on)
            intents = _new_intents()
            accumulator = 0.0
            paused = False

        if not paused and not session.victory:
            keys = pygame.key.get_pressed()
            intents.move = (1 if keys[pygame.K_d] else 0) - (1 if keys[pygame.K_a] else 0)
            intents.jump_held = bool(keys[pygame.K_SPACE])
            intents.block_held = bool(keys[pygame.K_i])

            accumulator += min(frame_time, 0.25)
            accumulator, _stepped = advance_fixed_steps(session, intents, accumulator)
            renderer.update(frame_time)

        renderer.draw(screen, paused)
        pygame.display.flip()

    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
