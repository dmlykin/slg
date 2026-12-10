"""Main-loop helpers: fixed-step input buffering, bake cache, relief persistence."""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402
import pytest  # noqa: E402

from slg import main as main_mod  # noqa: E402
from slg.core.player import InputIntents  # noqa: E402
from slg.core.progress import Progress  # noqa: E402
from slg.core.session import Session  # noqa: E402
from tests.conftest import make_spec  # noqa: E402


def test_short_frame_keeps_one_shot_until_a_step_runs():
    session = Session(spec=make_spec(enemies=[], boss=None, boss_trigger=None, boss_gate=None))
    session.player.respawn_at(100.0, 172.0)
    session.update(session.cfg.physics.fixed_dt, InputIntents())
    intents = InputIntents(jump_pressed=True, jump_held=True)
    dt = session.cfg.physics.fixed_dt

    acc, stepped = main_mod.advance_fixed_steps(session, intents, dt * 0.5)
    assert not stepped
    assert intents.jump_pressed is True
    assert acc == pytest.approx(dt * 0.5)

    y_before = session.player.entity.y
    acc, stepped = main_mod.advance_fixed_steps(session, intents, acc + dt * 0.6)
    assert stepped
    assert intents.jump_pressed is False
    assert session.player.entity.y < y_before


def test_hit_pause_buffers_one_shot_until_simulation_resumes():
    session = Session(spec=make_spec(enemies=[], boss=None, boss_trigger=None, boss_gate=None))
    session.hit_pause_timer = 2.0 * session.cfg.physics.fixed_dt
    intents = InputIntents(light_pressed=True)
    dt = session.cfg.physics.fixed_dt

    _acc, stepped = main_mod.advance_fixed_steps(session, intents, dt)
    assert not stepped
    assert intents.light_pressed is True

    _acc, stepped = main_mod.advance_fixed_steps(session, intents, dt * 3)
    assert stepped
    assert intents.light_pressed is False
    assert session.player.state == "attack_l"


def test_load_level_reuses_baked_background():
    pygame.init()
    try:
        cache = {}
        s1, r1, _a1 = main_mod.load_level(0, Progress(), cache)
        s2, r2, _a2 = main_mod.load_level(0, Progress(), cache)
        assert s1 is not s2
        assert r1.background is r2.background
        assert r1.terrain is r2.terrain
    finally:
        pygame.quit()


def test_relief_ritual_saves_reduced_substance_and_deposit(tmp_path, monkeypatch):
    prog_path = tmp_path / "progress.json"
    monkeypatch.setenv("SLG_PROGRESS_PATH", str(prog_path))
    Progress(substance=120.0).save(prog_path)

    real_load_level = main_mod.load_level

    def load_at_relief(index, progress, bake_cache=None):
        session, renderer, audio = real_load_level(index, progress, bake_cache)
        relief = session.spec.relief
        if relief is not None:
            session.player.respawn_at(relief.x, relief.y - 28.0)
        return session, renderer, audio

    monkeypatch.setattr(main_mod, "load_level", load_at_relief)

    frames = [
        [],
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e)],
        [],
        [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_e)],
        [pygame.event.Event(pygame.QUIT)],
    ]
    calls = {"n": 0}

    def fake_get():
        frame = frames[min(calls["n"], len(frames) - 1)]
        calls["n"] += 1
        return frame

    monkeypatch.setattr(main_mod.pygame.event, "get", fake_get)
    try:
        assert main_mod.main(["--level", "0"]) == 0
    finally:
        pygame.quit()

    saved = Progress.load(prog_path)
    assert saved.substance == pytest.approx(70.0)
    assert saved.deposited == pytest.approx(50.0)
