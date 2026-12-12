"""Density manifestations: payment, geometry, persistence and shipped levels."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from slg.core.level import LevelSpec
from slg.core.player import InputIntents
from slg.core.progress import Progress
from slg.core.session import Session
from tests.conftest import make_spec, run_frames

DATA = Path(__file__).resolve().parents[1] / "src" / "slg" / "data"


def _manifestation(cost: float = 10.0) -> dict:
    return {
        "id": "test_bridge",
        "name": "Тестовый мост",
        "x": 500.0,
        "y": 172.0,
        "radius": 50.0,
        "cost": cost,
        "platforms": [{"x": 600.0, "y": 200.0, "w": 100.0, "h": 20.0}],
    }


def _press_e(session: Session) -> None:
    session.update(session.cfg.physics.fixed_dt, InputIntents(interact_pressed=True))


def test_manifestation_requires_enough_substance_and_confirmation():
    session = Session(spec=make_spec(manifestation=_manifestation()))
    m = session.spec.manifestation
    assert m is not None
    events = []
    session.bus.subscribe("manifestation_completed", lambda **payload: events.append(payload))
    player = session.player
    player.respawn_at(m.x, m.y)
    base_platforms = list(session.world.platforms)

    player.set_substance(m.cost - 1.0)
    _press_e(session)
    assert not session.manifestation_armed
    assert not session.manifestation_completed
    assert player.substance == pytest.approx(m.cost - 1.0)

    player.gain_substance(2.0)
    _press_e(session)
    assert session.manifestation_armed
    assert not session.manifestation_completed
    assert player.substance == pytest.approx(m.cost + 1.0)

    _press_e(session)
    assert session.manifestation_completed
    assert not session.manifestation_armed
    assert player.substance == pytest.approx(1.0)
    assert m.platforms[0] in session.world.platforms
    assert len(session.world.platforms) == len(base_platforms) + 1
    assert len(events) == 1
    assert events[0]["manifestation"] is m
    assert events[0]["substance"] == pytest.approx(1.0)

    _press_e(session)
    assert player.substance == pytest.approx(1.0)
    assert len(events) == 1


def test_manifestation_confirmation_cancels_on_leaving_zone():
    session = Session(spec=make_spec(manifestation=_manifestation()))
    m = session.spec.manifestation
    assert m is not None
    session.player.set_substance(m.cost)
    session.player.respawn_at(m.x, m.y)
    _press_e(session)
    assert session.manifestation_armed

    session.player.respawn_at(m.x + 200.0, m.y)
    run_frames(session, 0.05)
    assert not session.manifestation_armed
    assert not session.manifestation_completed


def test_manifested_geometry_survives_death_without_duplication():
    session = Session(spec=make_spec(manifestation=_manifestation()))
    m = session.spec.manifestation
    assert m is not None
    session.player.set_substance(m.cost)
    session.player.respawn_at(m.x, m.y)
    _press_e(session)
    _press_e(session)
    remaining = session.player.substance

    session.player.take_hit(999, 0.0)
    run_frames(session, 2.0)
    assert session.player.state == "idle"
    assert session.manifestation_completed
    assert session.player.substance == pytest.approx(remaining)
    assert sum(p is m.platforms[0] for p in session.world.platforms) == 1


def test_saved_manifestation_is_restored_without_payment():
    spec = make_spec(manifestation=_manifestation())
    progress = Progress().mark_manifested("test_bridge").with_substance(25.0)
    session = Session(spec=spec, progress=progress)
    m = spec.manifestation
    assert m is not None
    assert session.manifestation_completed
    assert m.platforms[0] in session.world.platforms

    session.player.respawn_at(m.x, m.y)
    _press_e(session)
    assert session.player.substance == pytest.approx(25.0)
    assert sum(p is m.platforms[0] for p in session.world.platforms) == 1


@pytest.mark.parametrize("filename", ["level_01.json", "level_02.json", "level_03.json"])
def test_shipped_manifestations_materialize_and_open_route(filename: str):
    spec = LevelSpec.load(DATA / filename)
    m = spec.manifestation
    assert m is not None
    session = Session(spec=spec)
    assert not session.manifestation_completed
    assert all(p not in session.world.platforms for p in m.platforms)

    session.player.set_substance(m.cost)
    session.player.respawn_at(m.x, m.y)
    _press_e(session)
    _press_e(session)

    assert session.manifestation_completed
    assert session.player.substance == pytest.approx(0.0)
    assert all(p in session.world.platforms for p in m.platforms)


@pytest.mark.parametrize("filename,left_right", [
    ("level_01.json", (2750.0, 2990.0)),
    ("level_02.json", (3660.0, 3900.0)),
    ("level_03.json", (300.0, 540.0)),
])
def test_shipped_manifestation_covers_an_unjumpable_gap(filename: str,
                                                        left_right: tuple[float, float]):
    spec = LevelSpec.load(DATA / filename)
    m = spec.manifestation
    assert m is not None and len(m.platforms) == 1
    bridge = m.platforms[0]
    left, right = left_right
    assert right - left > 220.0
    assert bridge.x == pytest.approx(left)
    assert bridge.right == pytest.approx(right)


def test_swamp_gap_blocks_before_manifestation_and_opens_after_it():
    data = json.loads((DATA / "level_01.json").read_text(encoding="utf-8"))
    data["enemies"] = []
    data.pop("boss")
    data.pop("boss_trigger")
    data.pop("boss_gate")
    spec = LevelSpec.from_dict(data)
    m = spec.manifestation
    assert m is not None

    for manifested, expected_x in ((False, 2800.0), (True, 3100.0)):
        progress = Progress().mark_manifested(m.id) if manifested else Progress()
        session = Session(spec=spec, progress=progress)
        p = session.player
        p.respawn_at(2650.0, 532.0)
        run_frames(session, 0.1)
        if not manifested:
            run_frames(session, 1.5, InputIntents(move=1))
            assert p.entity.x < expected_x or p.state == "dead"
        else:
            run_frames(session, 2.0, InputIntents(move=1))
            assert p.state != "dead"
            assert p.entity.x > expected_x
