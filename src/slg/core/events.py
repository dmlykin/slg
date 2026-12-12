"""Event bus. The core publishes events; render/audio subscribe and react.

The core never calls render or audio directly.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Callable

EventHandler = Callable[..., None]

# Canonical event names emitted by the core:
#   "player_damaged"      (amount, source)
#   "entity_damaged"      (entity, amount, source)
#   "entity_died"         (entity)
#   "telegraph"           (entity, kind, duration)
#   "sharp_hit"           (entity, x, y)
#   "orb_shattered"       (x, y)
#   "attack_hit"          (attacker, victim, x, y, damage, heavy)
#   "attack_missed"       (attacker, x, y)
#   "roll"                (entity)
#   "jump"                (entity)
#   "heal"                (entity, amount)
#   "substance_gained"    (amount, substance, density)
#   "substance_relieved"  (amount)
#   "density_erased"      (amount, erased, density)
#   "manifestation_completed" (manifestation, substance)
#   "checkpoint"          (checkpoint)
#   "respawn"             ()
#   "boss_activated"      ()
#   "boss_phase"          (phase)
#   "victory"             ()
#   "projectile_spawned"  (projectile)
#   "travel"              (target)


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event: str, handler: EventHandler) -> None:
        self._handlers[event].append(handler)

    def publish(self, event: str, **payload) -> None:
        for handler in self._handlers[event]:
            handler(**payload)
