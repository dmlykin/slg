"""Enemies: melee «crawler», ranged «spitter», ambush «shard», plus projectiles.

All share the pattern: idle -> aggro -> telegraph -> attack -> recover,
with a poise/stagger meter that player hits can fill.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from slg.core.combat import Damageable, Poise
from slg.core.config import (
    Config,
    CrawlerConfig,
    OrbConfig,
    PhysicsConfig,
    ShardConfig,
    SpitterConfig,
)
from slg.core.events import EventBus
from slg.core.physics import (
    aabb_overlap,
    apply_gravity,
    clamp_to_bounds,
    move_and_collide,
)
from slg.core.world import Entity, World


def _ground_ahead(entity: Entity, world: World, direction: int,
                  cfg: PhysicsConfig | None = None) -> bool:
    """Is there floor a bit ahead-below? Prevents patrolling off ledges."""
    phys = cfg if cfg is not None else PhysicsConfig()
    probe_x = entity.x + direction * (entity.half_w + phys.ledge_probe_forward)
    probe_y = entity.bottom + phys.ledge_probe_down
    return any(
        aabb_overlap(probe_x - 1.0, probe_y - 1.0, 2.0, 2.0,
                     p.left, p.top, p.width, p.height)
        for p in world.platforms
    )


@dataclass
class Projectile:
    x: float
    y: float
    z: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    radius: float = 8.0
    damage: int = 10
    life: float = 4.0
    alive: bool = True
    from_player: bool = False
    erases_density: float = 0.0

    def aabb(self) -> tuple[float, float, float, float]:
        r = self.radius
        return (self.x - r, self.y - r, r * 2.0, r * 2.0)


class Enemy:
    """Shared bones: hp, poise, taking hits, gravity, ledge-safe walking."""

    def __init__(self, entity: Entity, cfg: Config, bus: EventBus,
                 poise_max: float, poise_regen: float, stagger_time: float) -> None:
        self.entity = entity
        self.cfg = cfg
        self.bus = bus
        self.state = "patrol"
        self.state_timer = 0.0
        self.attack_cooldown = 0.0
        self.poise = Poise(poise_max, poise_regen, stagger_time)
        self.damageable = Damageable(entity)
        self.spawn_x = entity.x

    @property
    def staggered(self) -> bool:
        return self.poise.staggered

    def take_hit(self, damage: int, stagger_damage: float, knockback: float,
                 source: Entity | None = None) -> bool:
        if not self.entity.alive or self.damageable.invulnerable:
            return False
        if not self.damageable.try_take_hit(damage, knockback, source):
            return False
        self.bus.publish("entity_damaged", entity=self.entity, amount=damage, source=source)
        if not self.entity.alive:
            self.bus.publish("entity_died", entity=self.entity)
            return True
        if self.poise.take_stagger_damage(stagger_damage):
            self.state = "stagger"
            self.state_timer = 0.0
            self.bus.publish("telegraph", entity=self.entity, kind="stagger",
                             duration=self.poise.stagger_time)
        return True

    def _tick(self, dt: float) -> None:
        self.state_timer += dt
        self.poise.update(dt)
        self.attack_cooldown = max(0.0, self.attack_cooldown - dt)

    def _physics(self, dt: float, world: World) -> None:
        apply_gravity(self.entity, self.cfg.physics, dt)
        move_and_collide(self.entity, world, dt)
        clamp_to_bounds(self.entity, world)

    def _update_stagger(self, dt: float, world: World) -> None:
        self.entity.vx *= self.cfg.combat.enemy_stagger_friction
        self._physics(dt, world)
        if not self.poise.staggered:
            self.state = "aggro"
            self.state_timer = 0.0


class Crawler(Enemy):
    """Melee: patrols, chases, telegraphs a lunge-bite, strikes, recovers."""

    def __init__(self, entity: Entity, cfg: Config, bus: EventBus) -> None:
        c: CrawlerConfig = cfg.crawler
        entity.hp = entity.max_hp = c.max_hp
        entity.width, entity.height = c.width, c.height
        entity.kind = "crawler"
        super().__init__(entity, cfg, bus, c.poise, c.poise_regen, c.stagger_time)
        self.c = c
        self._struck = False

    def update(self, dt: float, player, world: World) -> None:
        e = self.entity
        c = self.c
        self._tick(dt)

        if self.state == "stagger":
            self._update_stagger(dt, world)
            return
        if not player.entity.alive:
            self._patrol(dt, world)
            return

        px, py = player.entity.x, player.entity.y
        dist = abs(px - e.x)
        dy = abs(py - e.y)

        if self.state == "patrol":
            self._patrol(dt, world)
            if dist < c.aggro_range and dy < c.aggro_vertical:
                self.state = "aggro"
                self.state_timer = 0.0
        elif self.state == "aggro":
            e.facing = 1 if px >= e.x else -1
            if dist <= c.attack_range and self.attack_cooldown <= 0.0:
                self.state = "telegraph"
                self.state_timer = 0.0
                self.bus.publish("telegraph", entity=e, kind="crawler_bite",
                                 duration=c.telegraph)
            elif dist > c.attack_range * c.approach_stop_mult:
                if _ground_ahead(e, world, e.facing, self.cfg.physics):
                    e.vx = e.facing * c.chase_speed
                else:
                    e.vx = 0.0
            else:
                e.vx *= c.recover_friction
            self._physics(dt, world)
        elif self.state == "telegraph":
            # bite direction is committed when the telegraph starts
            e.vx *= c.telegraph_friction
            self._physics(dt, world)
            if self.state_timer >= c.telegraph:
                self.state = "strike"
                self.state_timer = 0.0
                self._struck = False
        elif self.state == "strike":
            e.vx = e.facing * c.chase_speed * c.strike_speed_mult
            if not self._struck and self.state_timer >= c.strike_active * c.strike_hit_at:
                self._struck = True
                self._try_bite(player)
            if self.state_timer >= c.strike_active:
                self.state = "recover"
                self.state_timer = 0.0
            self._physics(dt, world)
        elif self.state == "recover":
            e.vx *= c.recover_friction
            self._physics(dt, world)
            if self.state_timer >= c.recover:
                self.state = "aggro"
                self.state_timer = 0.0
                self.attack_cooldown = c.recover_cooldown

    def _try_bite(self, player) -> None:
        c = self.c
        e = self.entity
        left = e.x if e.facing == 1 else e.x - c.attack_range
        top = e.y - c.height * c.bite_top_mult
        p_left, p_top, p_w, p_h = player.entity.aabb()
        if aabb_overlap(left, top, c.attack_range, c.height * c.bite_height_mult,
                        p_left, p_top, p_w, p_h):
            player.take_hit(c.damage, c.knockback, e)

    def _patrol(self, dt: float, world: World) -> None:
        e = self.entity
        c = self.c
        if (not _ground_ahead(e, world, e.facing, self.cfg.physics)
                or abs(e.x - self.spawn_x) >= c.patrol_range):
            e.facing *= -1
        if _ground_ahead(e, world, e.facing, self.cfg.physics):
            e.vx = e.facing * c.patrol_speed
        else:
            e.vx = 0.0
        self._physics(dt, world)


class Spitter(Enemy):
    """Ranged: holds a band of distance, telegraphs, lobs a spore projectile."""

    def __init__(self, entity: Entity, cfg: Config, bus: EventBus) -> None:
        s: SpitterConfig = cfg.spitter
        entity.hp = entity.max_hp = s.max_hp
        entity.width, entity.height = s.width, s.height
        entity.kind = "spitter"
        super().__init__(entity, cfg, bus, s.poise, s.poise_regen, s.stagger_time)
        self.s = s

    def update(self, dt: float, player, world: World) -> None:
        e = self.entity
        s = self.s
        self._tick(dt)

        if self.state == "stagger":
            self._update_stagger(dt, world)
            return
        if not player.entity.alive:
            e.vx *= s.idle_friction
            self._physics(dt, world)
            return

        px = player.entity.x
        dist = abs(px - e.x)
        e.facing = 1 if px >= e.x else -1

        if self.state == "patrol":
            e.vx *= s.idle_friction
            self._physics(dt, world)
            if dist < s.aggro_range:
                self.state = "aggro"
                self.state_timer = 0.0
        elif self.state == "aggro":
            if dist < s.keep_min:
                e.vx = -e.facing * s.hop_speed
            elif dist > s.keep_max:
                if _ground_ahead(e, world, e.facing, self.cfg.physics):
                    e.vx = e.facing * s.hop_speed * s.approach_speed_mult
                else:
                    e.vx = 0.0
            else:
                e.vx *= s.idle_friction
                if self.attack_cooldown <= 0.0:
                    self.state = "telegraph"
                    self.state_timer = 0.0
                    self.bus.publish("telegraph", entity=e, kind="spitter_spit",
                                     duration=s.telegraph)
            self._physics(dt, world)
        elif self.state == "telegraph":
            e.vx *= s.telegraph_friction
            self._physics(dt, world)
            if self.state_timer >= s.telegraph:
                self._spit(player)
                self.state = "recover"
                self.state_timer = 0.0
        elif self.state == "recover":
            e.vx *= s.recover_friction
            self._physics(dt, world)
            if self.state_timer >= s.recover:
                self.state = "aggro"
                self.state_timer = 0.0
                self.attack_cooldown = s.recover_cooldown

    def _spit(self, player) -> None:
        s = self.s
        e = self.entity
        target = player.entity
        dx = target.x - e.x
        dy = target.y - e.y
        t = max(s.projectile_min_time, abs(dx) / s.projectile_speed)
        vx = dx / t
        vy = dy / t - 0.5 * self.cfg.physics.gravity * t
        self.bus.publish(
            "projectile_spawned",
            projectile=Projectile(
                x=e.x + e.facing * e.half_w * s.spawn_forward_mult,
                y=e.y - e.half_h * s.spawn_lift_mult,
                vx=vx, vy=vy, radius=s.projectile_radius, damage=s.projectile_damage,
                life=self.cfg.combat.projectile_life,
            ),
        )


class Shard(Enemy):
    """Ambush: sleeps as a decorative shard, glints, then dashes through you."""

    def __init__(self, entity: Entity, cfg: Config, bus: EventBus) -> None:
        s: ShardConfig = cfg.shard
        entity.hp = entity.max_hp = s.max_hp
        entity.width, entity.height = s.width, s.height
        entity.kind = "shard"
        super().__init__(entity, cfg, bus, s.poise, s.poise_regen, s.stagger_time)
        self.s = s
        self.state = "dormant"
        self.state_timer = 0.0
        self._struck = False

    def take_hit(self, damage: int, stagger_damage: float, knockback: float,
                 source: Entity | None = None) -> bool:
        landed = super().take_hit(damage, stagger_damage, knockback, source)
        if landed and self.entity.alive and self.state == "dormant":
            self.state = "aggro"
            self.state_timer = 0.0
        return landed

    def update(self, dt: float, player, world: World) -> None:
        e = self.entity
        s = self.s
        self._tick(dt)

        if self.state == "stagger":
            self._update_stagger(dt, world)
            return

        if self.state == "dormant":
            e.vx = 0.0
            self._physics(dt, world)
            if (player.entity.alive
                    and abs(player.entity.x - e.x) < s.wake_radius
                    and abs(player.entity.y - e.y) < s.wake_vertical):
                self._wake(player)
            return

        if not player.entity.alive:
            e.vx *= s.idle_friction
            self._physics(dt, world)
            return

        px = player.entity.x
        dist = abs(px - e.x)

        if self.state == "telegraph":
            e.vx *= s.telegraph_friction
            e.facing = 1 if px >= e.x else -1
            self._physics(dt, world)
            if self.state_timer >= s.telegraph:
                self.state = "lunge"
                self.state_timer = 0.0
                self._struck = False
        elif self.state == "lunge":
            # hover-dash: no gravity during the dash so it streaks through you
            e.vx = e.facing * s.lunge_speed
            move_and_collide(e, world, dt)
            clamp_to_bounds(e, world)
            if not self._struck:
                p_left, p_top, p_w, p_h = player.entity.aabb()
                if aabb_overlap(e.left, e.top, e.width, e.height,
                                p_left, p_top, p_w, p_h):
                    self._struck = True
                    player.take_hit(s.lunge_damage, s.lunge_knockback, e)
            if self.state_timer >= s.lunge_time:
                self.state = "recover"
                self.state_timer = 0.0
        elif self.state == "recover":
            e.vx *= s.recover_friction
            self._physics(dt, world)
            if self.state_timer >= s.recover:
                self.state = "aggro"
                self.state_timer = 0.0
                self.attack_cooldown = s.relunge_cooldown
        elif self.state == "aggro":
            e.facing = 1 if px >= e.x else -1
            if _ground_ahead(e, world, e.facing, self.cfg.physics):
                e.vx = e.facing * s.drift_speed
            else:
                e.vx = 0.0
            self._physics(dt, world)
            if dist < s.wake_radius * s.relunge_range_mult and self.attack_cooldown <= 0.0:
                self._wake(player)

    def _wake(self, player) -> None:
        e = self.entity
        e.facing = 1 if player.entity.x >= e.x else -1
        self.state = "telegraph"
        self.state_timer = 0.0
        self.bus.publish("telegraph", entity=e, kind="shard_lunge",
                         duration=self.s.telegraph)


class Orb(Enemy):
    """Ball lightning: a floating, unkillable hazard of the well.

    It hovers above its ledge and homes in on the player, damaging on contact.
    Player attacks pass through it. When its ledge runs out it falls; landing
    on the lowest platform (the boss arena) shatters it.
    """

    def __init__(self, entity: Entity, cfg: Config, bus: EventBus) -> None:
        o: OrbConfig = cfg.orb
        entity.hp = entity.max_hp = 1
        entity.width, entity.height = o.width, o.height
        entity.kind = "orb"
        super().__init__(entity, cfg, bus, 0.0, 0.0, 0.0)
        self.o = o
        self.state = "float"
        self.state_timer = 0.0
        self.base_y = entity.y
        self.contact_cooldown = 0.0
        self._phase = entity.x * 0.017

    def take_hit(self, damage: int, stagger_damage: float, knockback: float,
                 source: Entity | None = None) -> bool:
        # Ball lightning has no body to cut: it can only be dodged.
        return False

    # ------------------------------------------------------------------ helpers

    def _support_top(self, world: World, x: float) -> float | None:
        """Platform top under `x` reachable by the current hover, if any."""
        e = self.entity
        o = self.o
        for p in world.platforms:
            if (p.left <= x <= p.right
                    and e.bottom - o.support_step_tolerance <= p.top
                    <= e.bottom + o.support_max_drop):
                return p.top
        return None

    @staticmethod
    def _arena_top(world: World) -> float | None:
        tops = [p.top for p in world.platforms]
        return max(tops) if tops else None

    def _shatter(self) -> None:
        e = self.entity
        if not e.alive:
            return
        e.alive = False
        e.vx = e.vy = 0.0
        self.state = "dead"
        self.bus.publish("entity_died", entity=e)

    def _touch_player(self, player) -> None:
        e = self.entity
        if (self.contact_cooldown > 0.0 or not player.entity.alive
                or player.state == "dead"):
            return
        p_left, p_top, p_w, p_h = player.entity.aabb()
        if (aabb_overlap(e.left, e.top, e.width, e.height, p_left, p_top, p_w, p_h)
                and player.take_hit(self.o.contact_damage, self.o.contact_knockback, e)):
            self.contact_cooldown = self.o.contact_cooldown

    # ------------------------------------------------------------------ update

    def update(self, dt: float, player, world: World) -> None:
        if not self.entity.alive:
            return
        self._tick(dt)
        self.contact_cooldown = max(0.0, self.contact_cooldown - dt)

        if self.state == "float":
            self._update_float(dt, player, world)
        elif self.state == "fall":
            self._update_fall(dt, world)

        if self.entity.alive:
            self._touch_player(player)

    def _update_float(self, dt: float, player, world: World) -> None:
        e = self.entity
        o = self.o
        if self._support_top(world, e.x) is None:
            self.state = "fall"
            self.base_y = e.y
            return

        px = player.entity.x
        py = player.entity.y
        hunting = (player.entity.alive
                   and abs(px - e.x) < o.aggro_range
                   and abs(py - e.y) < o.aggro_vertical)
        if hunting:
            e.facing = 1 if px >= e.x else -1
            speed = o.chase_speed
        else:
            if self._support_top(world, e.x + e.facing * (e.half_w + o.support_probe_ahead)) is None:
                e.facing *= -1
            speed = o.float_speed

        e.vx = e.facing * speed
        e.x += e.vx * dt
        clamp_to_bounds(e, world)

        bob = math.sin(world.time * o.bob_rate + self._phase) * o.bob_amplitude
        target_y = self.base_y - o.hover_lift + bob
        e.y += (target_y - e.y) * min(1.0, o.hover_lerp * dt)

    def _update_fall(self, dt: float, world: World) -> None:
        e = self.entity
        apply_gravity(e, self.cfg.physics, dt)
        move_and_collide(e, world, dt)
        clamp_to_bounds(e, world)
        if not e.on_ground:
            return
        arena_top = self._arena_top(world)
        if arena_top is not None and e.bottom >= arena_top - 1.0:
            self._shatter()
            return
        # landed on an intermediate ledge: resume hovering there and hunt again
        self.base_y = e.y
        self.state = "float"
        e.vx = 0.0
