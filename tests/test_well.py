"""Well descent: the alternating ledges must be passable without softlocks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from slg.core.level import LevelSpec
from slg.core.physics import aabb_overlap
from slg.core.player import InputIntents
from slg.core.session import Session
from tests.conftest import run_frames

DATA_LEVEL = Path(__file__).resolve().parents[1] / "src" / "slg" / "data" / "level_03.json"


def _descent_spec() -> LevelSpec:
    """Shipped well without enemies/boss/arena trigger — pure geometry check."""
    data = json.loads(DATA_LEVEL.read_text(encoding="utf-8"))
    data["enemies"] = []
    data["bosses"] = []
    data.pop("boss_trigger", None)
    data.pop("boss_gate", None)
    return LevelSpec.from_dict(data)


def _ground_ahead(session, x, y, half_w, half_h, direction, dist=40):
    probe_x = x + direction * (half_w + dist)
    probe_y = y + half_h + 12
    return any(
        aabb_overlap(probe_x - 1, probe_y - 1, 2, 2, pl.x, pl.y, pl.width, pl.height)
        for pl in session.world.platforms
    )


def test_level_03_can_descend():
    session = Session(spec=_descent_spec())
    dt = session.cfg.physics.fixed_dt
    p = session.player
    direction = 1
    last_ground_y: float | None = None
    jump_hold = 0.0
    reached = False
    for _ in range(int(60.0 / dt)):
        e = p.entity
        assert p.state != "dead", f"died descending at x={e.x:.0f} y={e.y:.0f}"
        if e.on_ground:
            if last_ground_y is not None and abs(e.y - last_ground_y) > 50.0:
                direction *= -1
            last_ground_y = e.y
        if jump_hold > 0.0:
            jump_hold -= dt
        jump = False
        if e.on_ground and not _ground_ahead(
                session, e.x, e.y, e.half_w, e.half_h, direction):
            jump = True
            jump_hold = 0.45
        session.update(dt, InputIntents(
            move=direction,
            jump_pressed=jump,
            jump_held=jump or jump_hold > 0.0,
        ))
        if p.entity.on_ground and p.entity.y > 4600.0:
            reached = True
            break
    assert reached, f"stuck at x={p.entity.x:.0f} y={p.entity.y:.0f}"


def _lower_route_spec() -> LevelSpec:
    """Shipped well without enemies so the walk to the arena is deterministic."""
    data = json.loads(DATA_LEVEL.read_text(encoding="utf-8"))
    data["enemies"] = []
    return LevelSpec.from_dict(data)


def test_level_03_enemies_falling_from_upper_ledges_die_above_the_gallery():
    session = Session(spec=LevelSpec.load(DATA_LEVEL))
    spitter = next(
        e for e in session.enemies
        if e.entity.kind == "spitter" and e.entity.y > 3000
    )
    orb = next(e for e in session.enemies if e.entity.kind == "orb")
    spitter.entity.x, spitter.entity.y = 1700.0, 4180.0
    orb.entity.x, orb.entity.y = 1000.0, 4180.0
    orb.state = "fall"
    run_frames(session, 0.5)
    assert not spitter.entity.alive
    assert not orb.entity.alive
    assert spitter.entity.y < 4650.0
    assert orb.entity.y < 4650.0
    assert session.boss.state == "dormant"


def test_level_03_lower_floor_leads_to_gallery_checkpoint_and_arena():
    session = Session(spec=_lower_route_spec())
    assert session.spec.manifestation is None
    p = session.player
    p.respawn_at(200.0, 4622.0)
    run_frames(session, 0.1)

    run_frames(session, 3.4, InputIntents(move=1))
    assert p.state != "dead"
    assert p.entity.x >= 1000.0
    assert p.entity.y == pytest.approx(4622.0, abs=2.0)
    assert session.boss.state == "dormant"

    session.update(session.cfg.physics.fixed_dt, InputIntents(interact_pressed=True))
    assert "well_04" in session.activated_checkpoints
    assert session.current_checkpoint == (1080.0, 4610.0)

    run_frames(session, 2.4, InputIntents(move=1))
    assert p.state != "dead"
    assert p.entity.y > 4900.0
    assert session.boss_gate_active
    assert session.boss.state != "dormant"
