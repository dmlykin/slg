"""Main menu: headless navigation/confirmation, save deletion, render smoke."""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from slg import main as main_mod  # noqa: E402
from slg.core.menu import (  # noqa: E402
    ACTION_CONTINUE,
    ACTION_NEW_GAME,
    ACTION_NONE,
    ACTION_QUIT,
    ITEM_NEW,
    ITEM_QUIT,
    MainMenu,
)
from slg.core.progress import Progress, save_exists  # noqa: E402
from slg.render.menu import MenuRenderer  # noqa: E402


def _key(key: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=key)


def test_menu_without_save_skips_locked_items_and_starts_new_game(tmp_path):
    path = tmp_path / "progress.json"
    menu = MainMenu(has_save=False)
    assert menu.active_item == ITEM_NEW

    assert menu.activate(path) == ACTION_NEW_GAME

    menu.move(1)
    assert menu.active_item == ITEM_QUIT
    assert menu.activate(path) == ACTION_QUIT


def test_menu_with_save_continues_or_confirms_new_game(tmp_path):
    path = tmp_path / "progress.json"
    Progress().mark_defeated("swamp").save(path)
    menu = MainMenu(has_save=True)
    assert menu.active_item == "continue"
    assert menu.activate(path) == ACTION_CONTINUE
    assert path.exists()

    menu.move(1)
    assert menu.activate(path) == ACTION_NONE
    assert menu.confirming == "new"
    assert menu.confirm_selected == 1  # Cancel is the safe default

    assert menu.activate(path) == ACTION_NONE  # confirms Cancel
    assert path.exists()
    assert menu.confirming is None

    menu.activate(path)
    menu.move(-1)
    assert menu.activate(path) == ACTION_NEW_GAME
    assert not path.exists()


def test_menu_delete_save_requires_confirmation_and_escape_cancels(tmp_path):
    path = tmp_path / "progress.json"
    Progress().mark_defeated("well").save(path)
    menu = MainMenu(has_save=True)

    menu.move(2)
    assert menu.activate(path) == ACTION_NONE
    assert menu.back() is True
    assert menu.confirming is None
    assert path.exists()

    menu.activate(path)
    assert menu.confirm_selected == 1
    menu.move(-1)
    assert menu.activate(path) == ACTION_NONE
    assert not save_exists(path)
    assert menu.has_save is False
    assert menu.active_item == ITEM_NEW
    assert menu.back() is False


def test_menu_render_smoke(tmp_path):
    pygame.init()
    try:
        screen = pygame.display.set_mode((1280, 720))
        renderer = MenuRenderer()
        renderer.draw(screen, MainMenu(has_save=False), Progress(), 0.5)
        progress = Progress(substance=42.0, deposited=10.0).mark_defeated("swamp")
        menu = MainMenu(has_save=True)
        renderer.draw(screen, menu, progress, 1.0)
        menu.activate(tmp_path / "progress.json")
        renderer.draw(screen, menu, progress, 1.5)
    finally:
        from slg.render.palette import set_theme

        set_theme("swamp")
        pygame.quit()


def test_main_opens_menu_and_runs_new_game(tmp_path, monkeypatch):
    prog_path = tmp_path / "progress.json"
    monkeypatch.setenv("SLG_PROGRESS_PATH", str(prog_path))

    real_load_level = main_mod.load_level
    seen: list[tuple[int, Progress]] = []

    def spy_load_level(index, progress, bake_cache=None):
        seen.append((index, progress))
        return real_load_level(index, progress, bake_cache)

    monkeypatch.setattr(main_mod, "load_level", spy_load_level)
    frames = [[_key(pygame.K_RETURN)], [pygame.event.Event(pygame.QUIT)]]
    calls = {"n": 0}

    def fake_get():
        frame = frames[min(calls["n"], len(frames) - 1)]
        calls["n"] += 1
        return frame

    monkeypatch.setattr(main_mod.pygame.event, "get", fake_get)
    try:
        assert main_mod.main([]) == 0
    finally:
        pygame.quit()

    assert seen and seen[0][0] == 0


def test_main_delete_save_from_menu_then_quit(tmp_path, monkeypatch):
    prog_path = tmp_path / "progress.json"
    monkeypatch.setenv("SLG_PROGRESS_PATH", str(prog_path))
    Progress().mark_defeated("swamp").save(prog_path)

    frames = [
        [_key(pygame.K_DOWN), _key(pygame.K_DOWN), _key(pygame.K_RETURN)],
        [_key(pygame.K_UP), _key(pygame.K_RETURN)],
        [pygame.event.Event(pygame.QUIT)],
    ]
    calls = {"n": 0}

    def fake_get():
        frame = frames[min(calls["n"], len(frames) - 1)]
        calls["n"] += 1
        return frame

    monkeypatch.setattr(main_mod.pygame.event, "get", fake_get)
    try:
        assert main_mod.main([]) == 0
    finally:
        pygame.quit()

    assert not prog_path.exists()
