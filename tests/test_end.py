"""The End: void roll, phantom heavy, void volley, temporary density erasure."""

from __future__ import annotations

from pathlib import Path

import pytest

from slg.core.end import EndBoss, VoidZone
from slg.core.level import LevelSpec
from slg.core.player import InputIntents
from slg.core.progress import Progress
from slg.core.session import Session
from tests.conftest import run_frames

DATA = Path(__file__).resolve().parents[1] / "src" / "slg" / "data"
FLOOR = 620.0


def _make_session(cfg=None, progress: Progress | None = None) -> Session:
    data = {
        "name": "end-test",
        "theme": "end",
        "bounds": [0, -400, 2000, 1400],
        "player_spawn": [200, 592],
        "platforms": [{"x": 0, "y": FLOOR, "w": 2000, "h": 400}],
        "enemies": [],
        "bosses": [{"type": "end", "x": 1000, "y": 564}],
        "boss_trigger": {"x": 0, "y": 340, "w": 2000, "h": 280, "name": "arena"},
    }
    return Session(spec=LevelSpec.from_dict(data), cfg=cfg, progress=progress)


def _settle(session: Session) -> None:
    dt = session.cfg.physics.fixed_dt
    for _ in range(3):
        session.player.update(dt, InputIntents(), session.world)


def _nop(*_args, **_kwargs) -> None:
    return None


def _force_pattern(session: Session, pattern: str, facing: int = 1) -> EndBoss:
    boss = session.boss
    assert isinstance(boss, EndBoss)
    boss.activate()
    boss.state, boss.state_timer = "active", 0.0
    boss.pattern = pattern
    boss.entity.facing = facing
    boss._reset_pattern()
    return boss


def _full_player(session: Session, x: float = 500.0) -> None:
    session.player.set_substance(session.cfg.density.max_substance)
    session.player.respawn_at(x, 592.0)
    _settle(session)


def test_end_boss_dormant_until_trigger():
    session = _make_session()
    boss = session.boss
    assert isinstance(boss, EndBoss)
    assert boss.state == "dormant"
    session.player.respawn_at(100.0, 592.0)
    run_frames(session, 0.1)
    assert boss.state != "dormant"
    assert session.boss_gate_active or session.spec.boss_gate is None


def test_void_roll_moves_boss_and_trails_void_zones():
    session = _make_session()
    _full_player(session, 700.0)
    boss = _force_pattern(session, "void_roll", facing=-1)
    start_x = boss.entity.x
    for _ in range(20):
        boss.update(session.cfg.physics.fixed_dt, session.player, session.world, _nop)
    assert boss.entity.x < start_x - 80.0
    assert boss.void_zones
    assert all(z.y == pytest.approx(FLOOR) for z in boss.void_zones)


def test_void_roll_contact_hurts_and_erases_density():
    session = _make_session()
    _full_player(session, 500.0)
    boss = _force_pattern(session, "void_roll", facing=-1)
    boss.entity.x = 552.0
    boss.entity.y = 564.0
    hp = session.player.entity.hp
    for _ in range(20):
        boss.update(session.cfg.physics.fixed_dt, session.player, session.world, _nop)
    assert session.player.entity.hp < hp
    assert session.player.erased_substance > 0.0
    assert session.player.substance == pytest.approx(session.cfg.density.max_substance)


def test_void_zone_erases_density_temporarily_and_recovers_outside():
    session = _make_session()
    _full_player(session, 500.0)
    p = session.player
    boss = _force_pattern(session, "phantom_heavy")
    full_max_hp = p.entity.max_hp
    boss.void_zones.append(VoidZone(
        x=500.0, y=FLOOR, radius=boss.b.void_zone_radius,
        life=boss.b.void_zone_life, max_life=boss.b.void_zone_life,
    ))
    hp = p.entity.hp
    boss._update_hazards(session.cfg.physics.fixed_dt, p, session.world)
    assert p.entity.hp < hp
    assert p.erased_substance == pytest.approx(boss.b.erase_per_zone_tick)
    assert p.effective_substance < p.substance
    assert p.entity.max_hp < full_max_hp

    # step out of Nothing: the anchor reasserts itself over time
    p.respawn_at(900.0, 592.0)
    _settle(session)
    for _ in range(180):
        boss._update_hazards(session.cfg.physics.fixed_dt, p, session.world)
    assert p.erased_substance == pytest.approx(0.0)
    assert p.entity.max_hp == full_max_hp


def test_roll_iframes_protect_against_void_zone():
    session = _make_session()
    _full_player(session, 500.0)
    p = session.player
    boss = _force_pattern(session, "phantom_heavy")
    boss.void_zones.append(VoidZone(
        x=500.0, y=FLOOR, radius=boss.b.void_zone_radius,
        life=boss.b.void_zone_life, max_life=boss.b.void_zone_life,
    ))
    hp = p.entity.hp
    p.state, p.state_timer = "roll", 0.10
    boss._update_hazards(session.cfg.physics.fixed_dt, p, session.world)
    assert p.entity.hp == hp
    assert p.erased_substance == 0.0


def test_phantom_heavy_hits_front_only():
    session = _make_session()
    _full_player(session, 620.0)
    p = session.player
    boss = _force_pattern(session, "phantom_heavy", facing=1)
    boss.entity.x, boss.entity.y = 500.0, 564.0
    hp = p.entity.hp
    for _ in range(20):
        boss.update(session.cfg.physics.fixed_dt, p, session.world, _nop)
    assert p.entity.hp == hp - boss.b.slam_damage
    assert p.erased_substance == pytest.approx(boss.b.erase_per_hit)

    # behind the committed swing: safe
    p.respawn_at(380.0, 592.0)
    _settle(session)
    boss = _force_pattern(session, "phantom_heavy", facing=1)
    boss.entity.x, boss.entity.y = 500.0, 564.0
    hp2 = p.entity.hp
    for _ in range(20):
        boss.update(session.cfg.physics.fixed_dt, p, session.world, _nop)
    assert p.entity.hp == hp2
    assert p.erased_substance == 0.0


def test_void_volley_fires_erasing_projectiles():
    session = _make_session()
    _full_player(session, 1400.0)
    spawned = []
    session.bus.subscribe("projectile_spawned", lambda projectile: spawned.append(projectile))
    boss = session.boss
    boss.activate()
    boss.state, boss.state_timer, boss.pattern = "telegraph", 0.0, "void_volley"
    run_frames(session, 1.2)
    assert len(spawned) >= boss.b.volley_count
    assert all(p.erases_density == boss.b.erase_per_shot for p in spawned)


def test_void_projectile_hit_erases_density():
    session = _make_session()
    _full_player(session, 500.0)
    p = session.player
    from slg.core.enemies import Projectile

    session._publish_projectile(Projectile(
        x=p.entity.x, y=p.entity.y, vx=0.0, vy=0.0, radius=10.0,
        damage=12, life=2.0, erases_density=15.0,
    ))
    hp = p.entity.hp
    session._update_projectiles(session.cfg.physics.fixed_dt)
    assert p.entity.hp < hp
    assert p.erased_substance == pytest.approx(15.0)


def test_phase_two_and_density_mirror():
    session = _make_session()
    boss = session.boss
    boss.apply_mirror(1.0)
    assert boss.entity.max_hp > boss.b.max_hp

    boss_light = EndBoss(session.world.spawn(x=800, y=564), session.cfg, session.bus)
    boss_light.apply_mirror(0.0)
    assert boss_light.entity.max_hp == boss_light.b.max_hp
    assert boss_light._speed_mult() > 1.0

    boss.activate()
    boss.entity.hp = int(boss.entity.max_hp * boss.b.phase2_at) + 1
    boss.take_hit(5, 0.0, 0.0)
    assert boss.phase == 2
    assert boss.state == "roar"


def test_death_clears_void_and_restores_player_density():
    session = _make_session()
    _full_player(session, 500.0)
    p = session.player
    boss = _force_pattern(session, "phantom_heavy")
    boss.void_zones.append(VoidZone(
        x=500.0, y=FLOOR, radius=boss.b.void_zone_radius,
        life=boss.b.void_zone_life, max_life=boss.b.void_zone_life,
    ))
    boss._update_hazards(session.cfg.physics.fixed_dt, p, session.world)
    assert p.erased_substance > 0.0
    boss.entity.hp = 1
    boss.take_hit(50, 0.0, 0.0)
    boss.update(session.cfg.physics.fixed_dt, p, session.world, _nop)
    assert boss.state == "dead"
    assert not boss.void_zones
    assert p.erased_substance == 0.0


def test_respawn_restores_density_and_resets_boss():
    session = _make_session()
    _full_player(session, 500.0)
    p = session.player
    boss = session.boss
    boss.activate()
    boss.void_zones.append(VoidZone(
        x=500.0, y=FLOOR, radius=boss.b.void_zone_radius,
        life=boss.b.void_zone_life, max_life=boss.b.void_zone_life,
    ))
    boss._update_hazards(session.cfg.physics.fixed_dt, p, session.world)
    p.damageable.iframes_timer = 0.0
    p.take_hit(999, 0.0)
    assert p.state == "dead"
    run_frames(session, 2.0)
    assert p.state == "idle"
    assert p.erased_substance == 0.0
    assert session.boss.state in ("dormant", "roar")
    assert session.boss.entity.hp == session.boss.entity.max_hp
    assert not session.boss.void_zones


def test_erasure_never_touches_saved_progress():
    progress = Progress(substance=120.0)
    session = _make_session(progress=progress)
    p = session.player
    p.erase_substance(80.0)
    assert p.effective_substance == pytest.approx(40.0)
    assert p.substance == pytest.approx(120.0)
    assert progress.substance == pytest.approx(120.0)


def test_shipped_level_04_loads_and_end_victory_marks_progress():
    from slg.main import LEVEL_KEYS, LEVELS, VICTORY_TEXT

    assert LEVEL_KEYS[-1] == "end"
    assert LEVELS["end"].name == "level_04.json"
    assert "end" in VICTORY_TEXT

    session = Session(spec=LevelSpec.load(DATA / "level_04.json"))
    boss = session.boss
    assert isinstance(boss, EndBoss)
    assert boss.state == "dormant"
    session.player.respawn_at(1900.0, 592.0)
    run_frames(session, 0.2)
    assert boss.state != "dormant"
    boss.entity.hp = 1
    boss.take_hit(50, 0.0, 0.0)
    run_frames(session, 0.1)
    assert session.victory
    assert not session.boss_gate_active
    assert not boss.void_zones
