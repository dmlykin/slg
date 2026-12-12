"""The End: a hollow double of the player wearing the Old Beginning's mask.

Its patterns mirror the player's own verbs, played back wrong:
* ``phantom_heavy`` — a slow, memorized heavy swing that leaves a void pool;
* ``void_roll`` — a dash through the player trailing pools of Nothing;
* ``void_volley`` — a fan of hollow shards that temporarily erode density.

Hazards belong to the boss (as with KeeperBoss), so a respawn recreates the
boss and leaves the arena clean. Erased density always returns on its own,
on respawn or on victory: Nothing cannot undo what gained density.
"""

from __future__ import annotations

from dataclasses import dataclass

from slg.core.boss import Boss
from slg.core.config import Config, EndConfig
from slg.core.enemies import Projectile
from slg.core.events import EventBus
from slg.core.physics import aabb_overlap
from slg.core.world import Entity, World


@dataclass
class VoidZone:
    """A patch of Nothing left on the arena floor."""

    x: float
    y: float
    radius: float
    life: float
    max_life: float
    cooldown: float = 0.0


class EndBoss(Boss):
    def __init__(self, entity: Entity, cfg: Config, bus: EventBus,
                 boss_cfg: EndConfig | None = None, kind: str = "end") -> None:
        super().__init__(entity, cfg, bus, boss_cfg or cfg.end, kind)
        self.b: EndConfig = self.b  # type: ignore[assignment]
        self.target_pos = entity.x
        self.void_zones: list[VoidZone] = []
        self._trail_timer = 0.0
        self._roll_hit = False
        self._pattern_cycle = 0

    # ------------------------------------------------------------------ damage

    def take_hit(self, damage: int, stagger_damage: float, knockback: float,
                 source: Entity | None = None) -> bool:
        landed = super().take_hit(damage, stagger_damage, knockback, source)
        if self.state == "dead":
            self._clear_hazards()
        return landed

    # ------------------------------------------------------------------ patterns

    def _sense_target(self, player) -> float:
        self.target_pos = player.entity.x
        return self.target_pos

    def _pick_pattern(self, dist: float) -> str:
        b = self.b
        self._reset_pattern()
        if dist > b.slam_range * b.far_volley_mult:
            return "void_volley"
        self._pattern_cycle += 1
        cycle = ("phantom_heavy", "void_roll", "void_volley")
        return cycle[(self._pattern_cycle - 1) % len(cycle)]

    def _reset_pattern(self) -> None:
        self._struck = False
        self._roll_hit = False
        self._trail_timer = 0.0
        self._volley_fired = 0

    def _pattern_telegraph(self) -> float:
        b = self.b
        m = self._telegraph_mult()
        if self.pattern == "phantom_heavy":
            return b.slam_telegraph * m
        if self.pattern == "void_roll":
            return b.sweep_telegraph * m
        return b.volley_telegraph * m

    def _pattern_recover(self) -> float:
        b = self.b
        if self.pattern == "phantom_heavy":
            return b.slam_recover
        if self.pattern == "void_roll":
            return b.sweep_recover
        return b.volley_recover

    # ------------------------------------------------------------------ update

    def update(self, dt: float, player, world: World, spawn_projectile) -> None:
        if self.state == "dead" or not self.entity.alive:
            self._clear_hazards()
            player.recover_erased_substance()
        else:
            self._update_hazards(dt, player, world)
        super().update(dt, player, world, spawn_projectile)

    def _to_recover(self) -> None:
        self.state = "recover"
        self.state_timer = 0.0

    def _update_active(self, dt: float, player, world: World, spawn_projectile) -> None:
        e = self.entity
        b = self.b
        if self.pattern == "phantom_heavy":
            e.vx = e.facing * b.move_speed * b.slam_speed_mult * self._speed_mult()
            if not self._struck and self.state_timer >= b.slam_active * b.slam_hit_at:
                self._struck = True
                left = e.x - b.slam_range if e.facing == -1 else e.x
                hit = self._try_hit_player(
                    player, left, e.y - b.height * 0.8, b.slam_range, b.height * 1.1,
                    self._mirror_damage(b.slam_damage), b.slam_knockback,
                )
                if hit:
                    player.erase_substance(b.erase_per_hit)
                    self._drop_zone(world, e.x + e.facing * b.slam_range * 0.5)
            if self.state_timer >= b.slam_active:
                self._to_recover()
        elif self.pattern == "void_roll":
            e.vx = e.facing * b.roll_speed * self._speed_mult()
            if not self._roll_hit:
                p_left, p_top, p_w, p_h = player.entity.aabb()
                if aabb_overlap(e.left, e.top, e.width, e.height, p_left, p_top, p_w, p_h):
                    self._roll_hit = player.take_hit(
                        self._mirror_damage(b.sweep_damage), b.sweep_knockback, e
                    )
                    if self._roll_hit:
                        player.erase_substance(b.erase_per_hit)
            self._trail_timer -= dt
            if self._trail_timer <= 0.0:
                self._trail_timer = b.roll_zone_interval
                self._drop_zone(world, e.x)
            if self.state_timer >= b.sweep_active:
                self._to_recover()
        elif self.pattern == "void_volley":
            e.vx = 0.0
            shots = b.volley_count + (b.phase2_extra_shots if self.phase == 2 else 0)
            if (self._volley_fired < shots
                    and self.state_timer >= self._volley_fired * b.volley_interval):
                self._fire_void_shot(player, spawn_projectile, self._volley_fired, shots)
                self._volley_fired += 1
            if (self._volley_fired >= shots
                    and self.state_timer >= shots * b.volley_interval + b.volley_end_delay):
                self._to_recover()
        self._physics(dt, world)

    def _fire_void_shot(self, player, spawn_projectile, index: int, total: int) -> None:
        b = self.b
        e = self.entity
        target = player.entity
        dx = target.x - e.x
        dy = target.y - e.y
        base_t = max(b.volley_min_flight_time, abs(dx) / b.volley_projectile_speed)
        spread = ((index / max(1, total - 1)) - 0.5) * b.volley_spread if total > 1 else 0.0
        t = base_t * (1.0 + spread)
        spawn_projectile(Projectile(
            x=e.x + e.facing * e.half_w * 0.6, y=e.y - e.half_h * 0.6,
            vx=dx / t, vy=dy / t - 0.5 * self.cfg.physics.gravity * t,
            radius=b.volley_projectile_radius,
            damage=self._mirror_damage(b.volley_damage),
            life=self.cfg.combat.projectile_life,
            erases_density=b.erase_per_shot,
        ))

    # ------------------------------------------------------------------ hazards

    def _drop_zone(self, world: World, x: float) -> None:
        b = self.b
        left, _top, width, _height = world.bounds
        floor = self.entity.bottom
        self.void_zones.append(VoidZone(
            x=max(left + b.void_zone_radius,
                  min(left + width - b.void_zone_radius, x)),
            y=floor, radius=b.void_zone_radius,
            life=b.void_zone_life, max_life=b.void_zone_life,
        ))

    @staticmethod
    def _player_in_zone(player, zone: VoidZone, b: EndConfig) -> bool:
        e = player.entity
        if not e.alive or player.state == "dead":
            return False
        if abs(e.x - zone.x) > zone.radius:
            return False
        return e.on_ground and abs(e.bottom - zone.y) <= b.zone_vertical_tolerance

    def _update_hazards(self, dt: float, player, world: World) -> None:
        b = self.b
        in_void = False
        for zone in list(self.void_zones):
            zone.life -= dt
            zone.cooldown = max(0.0, zone.cooldown - dt)
            if zone.life <= 0.0:
                self.void_zones.remove(zone)
                continue
            if not self._player_in_zone(player, zone, b):
                continue
            in_void = True
            if (zone.cooldown <= 0.0
                    and player.take_hit(self._mirror_damage(b.void_zone_damage),
                                        b.void_zone_knockback, self.entity)):
                player.erase_substance(b.erase_per_zone_tick)
                zone.cooldown = b.zone_hit_cooldown
        if not in_void and player.erased_substance > 0.0:
            player.recover_erased_substance(b.erase_regen * dt)

    def _clear_hazards(self) -> None:
        self.void_zones.clear()
