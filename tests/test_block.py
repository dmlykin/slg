"""Sword block: frontal hits are blunted for stamina; rear hits and low stamina are not."""

from __future__ import annotations

from slg.core.player import InputIntents
from slg.core.session import Session
from tests.conftest import make_spec, run_frames


def _blocking_intents() -> InputIntents:
    return InputIntents(block_held=True)


def _settle(session) -> None:
    """Let the player land on the platform and refresh blocking."""
    run_frames(session, 0.5)


def test_frontal_hit_is_blocked(session):
    _settle(session)
    player = session.player
    e = player.entity
    e.facing = 1
    hp_before = e.hp
    stamina_before = player.stamina.value
    intents = _blocking_intents()
    run_frames(session, 0.1, intents)
    assert player.blocking
    source = session.enemies[0].entity if session.enemies else None
    source.x = e.x + 50  # in front of facing=1
    landed = player.take_hit(40, 300.0, source)
    assert landed
    c = session.cfg.combat
    assert e.hp == hp_before - round(40 * c.block_damage_mult)
    assert player.state != "hurt"      # block absorbs the stagger
    assert player.stamina.value == stamina_before - c.block_stamina_cost


def test_rear_hit_ignores_block(session):
    _settle(session)
    player = session.player
    e = player.entity
    e.facing = 1
    hp_before = e.hp
    intents = _blocking_intents()
    run_frames(session, 0.1, intents)
    assert player.blocking
    source = session.enemies[0].entity if session.enemies else None
    source.x = e.x - 50  # behind
    player.take_hit(40, 300.0, source)
    assert e.hp == hp_before - 40
    assert player.state == "hurt"


def test_block_needs_stamina(session):
    _settle(session)
    player = session.player
    e = player.entity
    e.facing = 1
    player.stamina.value = 5.0  # below block_stamina_cost
    intents = _blocking_intents()
    run_frames(session, 0.1, intents)
    source = session.enemies[0].entity if session.enemies else None
    source.x = e.x + 50
    player.take_hit(40, 300.0, source)
    assert e.hp == e.max_hp - 40
    assert player.state == "hurt"


def test_blocking_slows_movement(spec):
    session = Session(spec=make_spec(enemies=None, boss=None, boss_trigger=None))
    _settle(session)
    player = session.player
    run_frames(session, 0.5, InputIntents(move=1))
    v_free = abs(player.entity.vx)
    run_frames(session, 0.5, InputIntents(move=1, block_held=True))
    v_block = abs(player.entity.vx)
    assert v_block < v_free
    assert v_block == player.entity.vx  # still moving right


def test_blocking_prevents_attack(spec):
    session = Session(spec=make_spec(enemies=None, boss=None, boss_trigger=None))
    _settle(session)
    player = session.player
    intents = InputIntents(light_pressed=True, block_held=True)
    run_frames(session, 0.1, intents)
    assert player.state not in ("attack_l", "attack_h")


def test_no_block_while_busy(session):
    _settle(session)
    player = session.player
    run_frames(session, 0.1, InputIntents(light_pressed=True))
    assert player.state == "attack_l"
    run_frames(session, 0.05, InputIntents(block_held=True))
    assert not player.blocking
