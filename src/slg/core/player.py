"""Player state machine: idle/run/jump/roll/attack_l/attack_h/heal/hurt/dead."""

from __future__ import annotations

from dataclasses import dataclass

from slg.core.combat import AttackState, Damageable, Stamina
from slg.core.config import Config
from slg.core.events import EventBus
from slg.core.physics import apply_gravity, clamp_to_bounds, move_and_collide
from slg.core.world import Entity, World


@dataclass
class InputIntents:
    """What the player pressed this tick (filled by the input layer)."""

    move: int = 0              # -1, 0, 1
    jump_pressed: bool = False
    jump_held: bool = False
    roll_pressed: bool = False
    light_pressed: bool = False
    heavy_pressed: bool = False
    heal_pressed: bool = False
    interact_pressed: bool = False
    block_held: bool = False        # hold-to-block, not a one-shot


class Player:
    """Owns one Entity; drives its state machine. No pygame, no rendering."""

    def __init__(self, entity: Entity, cfg: Config, bus: EventBus) -> None:
        self.entity = entity
        self.cfg = cfg
        self.bus = bus
        p = cfg.player
        entity.hp = entity.max_hp = p.max_hp
        entity.width, entity.height = p.width, p.height
        entity.kind = "player"
        self.stamina = Stamina(p.max_stamina, p.max_stamina, p.stamina_regen, p.stamina_regen_delay)
        self.attack = AttackState()
        self.damageable = Damageable(entity)
        self.state = "idle"
        self.state_timer = 0.0
        self.blocking = False
        self.roll_dir = 1
        self.heal_charges = p.heal_charges
        self.heal_timer = 0.0
        self.coyote_timer = 0.0
        self._jump_cut_done = False
        # noise for blind hunters
        self.noise_timer = 1e9
        self.last_noise_pos = (entity.x, entity.y)
        self.noise_pulse = 0.0
        # density of being: substance of the old world, kept through death
        self.substance = 0.0
        # temporarily erased by the End; never touches saved progress
        self.erased_substance = 0.0

    # ------------------------------------------------------------------ density

    @property
    def effective_substance(self) -> float:
        """Substance currently anchoring the player inside the simulation."""
        return max(0.0, self.substance - self.erased_substance)

    @property
    def density(self) -> float:
        d = self.cfg.density
        return 1.0 + d.density_per_substance * self.effective_substance

    @property
    def density_norm(self) -> float:
        """Normalized density p in 0..1 (effective_substance / max_substance)."""
        return max(0.0, min(1.0, self.effective_substance / self.cfg.density.max_substance))

    @property
    def damage_mult(self) -> float:
        return 1.0 + self.cfg.density.damage_bonus_max * self.density_norm

    @property
    def hearing_mult(self) -> float:
        return self.density ** self.cfg.density.hearing_scale

    def gain_substance(self, amount: float) -> None:
        """Absorb substance from a kill; capped, rescales HP, never on death."""
        cap = self.cfg.density.max_substance
        new = min(cap, self.substance + max(0.0, amount))
        if new <= self.substance:
            return
        self.substance = new
        self._rescale_hp()
        self.bus.publish("substance_gained", amount=amount,
                         substance=self.substance, density=self.density)

    def set_substance(self, amount: float) -> None:
        """Seed substance from saved progress (no event)."""
        cap = self.cfg.density.max_substance
        self.substance = max(0.0, min(cap, amount))
        self._rescale_hp()

    def erase_substance(self, amount: float) -> None:
        """Nothing unravels density temporarily (capped at held substance)."""
        erased = min(self.substance, self.erased_substance + max(0.0, amount))
        if erased <= self.erased_substance:
            return
        self.erased_substance = erased
        self._rescale_hp()
        self.bus.publish("density_erased", amount=amount,
                         erased=self.erased_substance, density=self.density)

    def recover_erased_substance(self, amount: float | None = None) -> None:
        """Restore temporarily erased density; None restores all of it."""
        remaining = 0.0 if amount is None else max(0.0, self.erased_substance - amount)
        if remaining >= self.erased_substance:
            return
        self.erased_substance = remaining
        self._rescale_hp()

    def _rescale_hp(self) -> None:
        """Grow max_hp with density; gaining mass never hurts, shrinking clamps."""
        d = self.cfg.density
        new_max = round(self.cfg.player.max_hp * (1.0 + d.hp_bonus_max * self.density_norm))
        e = self.entity
        if new_max > e.max_hp:
            e.hp += new_max - e.max_hp
        elif new_max < e.max_hp:
            e.hp = min(e.hp, new_max)
        e.max_hp = new_max

    # ------------------------------------------------------------------ helpers

    @property
    def invulnerable(self) -> bool:
        if self.damageable.invulnerable:
            return True
        if self.state == "roll":
            r = self.cfg.roll
            return r.iframes_start <= self.state_timer <= r.iframes_end
        return False

    @property
    def busy(self) -> bool:
        return self.state in ("roll", "attack_l", "attack_h", "heal", "hurt", "dead")

    def _refresh_blocking(self, intents: InputIntents) -> None:
        """Sword block: only while grounded and not committed to another action."""
        self.blocking = (intents.block_held and self.entity.on_ground
                         and not self.busy)

    def _enter(self, state: str) -> None:
        self.state = state
        self.state_timer = 0.0

    def _is_noisy(self, intents: InputIntents) -> bool:
        """Running, rolling, attacking and taking off make noise; standing still is silent."""
        if self.state == "dead":
            return False
        if intents.move != 0 or self.state in ("roll", "attack_l", "attack_h"):
            return True
        if intents.jump_pressed:
            return True
        # `jump` is also the falling label: only the upward launch is loud,
        # so walking off a ledge without input stays silent
        return self.state == "jump" and self.entity.vy < 0.0

    def _update_noise(self, dt: float, intents: InputIntents) -> None:
        if self._is_noisy(intents):
            self.noise_timer = 0.0
            self.last_noise_pos = (self.entity.x, self.entity.y)
            self.noise_pulse += dt
            if self.noise_pulse >= self.cfg.player.noise_pulse_interval:
                self.noise_pulse -= self.cfg.player.noise_pulse_interval
        else:
            self.noise_timer += dt
            self.noise_pulse = 0.0

    # ------------------------------------------------------------------ damage

    def take_hit(self, damage: int, knockback: float, source: Entity | None = None) -> bool:
        """Returns True if the hit landed (not i-framed)."""
        if self.state == "dead" or self.invulnerable:
            return False
        blocked = False
        if (self.blocking and source is not None
                and (source.x - self.entity.x) * self.entity.facing >= 0):
            c = self.cfg.combat
            if self.stamina.spend(c.block_stamina_cost):
                blocked = True
                damage = max(1, round(damage * c.block_damage_mult))
                knockback *= c.block_knockback_mult
                self.bus.publish("attack_blocked", entity=self.entity,
                                 amount=damage, source=source)
        landed = self.damageable.try_take_hit(damage, knockback, source)
        if not landed:
            return False
        self.bus.publish("player_damaged", amount=damage, source=source)
        self.bus.publish(
            "entity_damaged", entity=self.entity, amount=damage, source=source
        )
        if self.entity.hp <= 0:
            self._enter("dead")
            self.entity.vx = 0.0
            self.bus.publish("entity_died", entity=self.entity)
            return True
        if blocked:
            return True
        # interrupt everything, stagger briefly
        self.attack = AttackState()
        self.heal_timer = 0.0
        self._enter("hurt")
        self.damageable.grant_iframes(self.cfg.player.invuln_after_hit)
        return True

    # ------------------------------------------------------------------ update

    def update(self, dt: float, intents: InputIntents, world: World) -> None:
        p = self.cfg.player
        e = self.entity
        self.state_timer += dt
        self.stamina.update(dt)
        self.damageable.update(dt)
        self._update_noise(dt, intents)
        self._refresh_blocking(intents)

        if self.state == "dead":
            e.vx = 0.0
            apply_gravity(e, self.cfg.physics, dt)
            move_and_collide(e, world, dt)
            return

        if self.state == "hurt":
            if self.state_timer >= p.hurt_stun:
                self._enter("idle")
            # mid-air hurt keeps reduced air control so hits don't dump you into pits
            if not e.on_ground and intents.move != 0:
                target_vx = intents.move * p.run_speed * p.air_control
                accel = p.accel * p.air_control
                if e.vx < target_vx:
                    e.vx = min(target_vx, e.vx + accel * dt)
                elif e.vx > target_vx:
                    e.vx = max(target_vx, e.vx - accel * dt)
            apply_gravity(e, self.cfg.physics, dt)
            move_and_collide(e, world, dt)
            clamp_to_bounds(e, world)
            return

        if self.state == "roll":
            self._update_roll(dt, world)
            return

        if self.state in ("attack_l", "attack_h"):
            self._update_attack(dt, intents, world)
            return

        if self.state == "heal":
            self._update_heal(dt, world)
            return

        self._update_free(dt, intents, world)

    # ------------------------------------------------------------------ states

    def _update_free(self, dt: float, intents: InputIntents, world: World) -> None:
        p = self.cfg.player
        e = self.entity
        grounded = e.on_ground
        self.coyote_timer = p.coyote_time if grounded else max(0.0, self.coyote_timer - dt)

        # --- facing + horizontal movement ---
        if intents.move != 0:
            e.facing = intents.move
        move_mult = self.cfg.combat.block_move_mult if self.blocking else 1.0
        target_vx = intents.move * p.run_speed * move_mult
        accel = p.accel * (p.air_control if not grounded else 1.0)
        if e.vx < target_vx:
            e.vx = min(target_vx, e.vx + accel * dt)
        elif e.vx > target_vx:
            e.vx = max(target_vx, e.vx - accel * dt)

        # --- actions (priority: roll > attack > heal > jump) ---
        if grounded and intents.roll_pressed and self.stamina.spend(self.cfg.roll.stamina_cost):
            self.roll_dir = intents.move if intents.move != 0 else e.facing
            e.facing = self.roll_dir
            self._enter("roll")
            self.bus.publish("roll", entity=e)
        elif (not self.blocking and intents.heal_pressed and grounded
              and self.heal_charges > 0 and e.hp < e.max_hp):
            self.heal_charges -= 1
            self.heal_timer = self.cfg.combat.heal_duration
            self._enter("heal")
        elif (not self.blocking and intents.light_pressed
              and self.stamina.spend(self.cfg.combat.light.stamina_cost)):
            self.attack.start(self.cfg.combat.light)
            self._enter("attack_l")
        elif (not self.blocking and intents.heavy_pressed
              and self.stamina.spend(self.cfg.combat.heavy.stamina_cost)):
            self.attack.start(self.cfg.combat.heavy)
            self._enter("attack_h")
        elif intents.jump_pressed and (grounded or self.coyote_timer > 0.0):
            e.vy = p.jump_velocity
            self.coyote_timer = 0.0
            self._jump_cut_done = False
            self._enter("jump")
            self.bus.publish("jump", entity=e)

        # --- variable jump height ---
        if not intents.jump_held and e.vy < 0 and not self._jump_cut_done:
            e.vy *= p.jump_cut_multiplier
            self._jump_cut_done = True

        apply_gravity(e, self.cfg.physics, dt)
        move_and_collide(e, world, dt)
        clamp_to_bounds(e, world)

        # --- settle idle/run/jump label ---
        if self.state in ("idle", "run", "jump"):
            if not e.on_ground:
                self._enter("jump")
            elif abs(e.vx) > p.run_anim_threshold:
                if self.state != "run":
                    self._enter("run")
            else:
                if self.state != "idle":
                    self._enter("idle")

    def _update_roll(self, dt: float, world: World) -> None:
        r = self.cfg.roll
        e = self.entity
        e.vx = self.roll_dir * r.speed
        if self.state_timer >= r.duration:
            e.vx *= r.exit_speed_mult
            self._enter("idle")
        apply_gravity(e, self.cfg.physics, dt)
        move_and_collide(e, world, dt)
        clamp_to_bounds(e, world)

    def _update_attack(self, dt: float, intents: InputIntents, world: World) -> None:
        c = self.cfg.combat
        e = self.entity
        self.attack.update(dt)
        # heavy momentum drift forward during windup
        drift = c.heavy_drift_speed if self.attack.attack and self.attack.attack.name == "heavy" else 0.0
        if self.attack.phase in ("windup", "active"):
            e.vx = e.facing * drift
        else:
            e.vx *= c.attack_recovery_friction
        if not self.attack.busy:
            self._enter("idle")
        apply_gravity(e, self.cfg.physics, dt)
        move_and_collide(e, world, dt)
        clamp_to_bounds(e, world)

    def _update_heal(self, dt: float, world: World) -> None:
        p = self.cfg.player
        e = self.entity
        e.vx *= self.cfg.combat.heal_friction
        self.heal_timer -= dt
        if self.heal_timer <= 0.0:
            e.hp = min(e.max_hp, e.hp + p.heal_amount)
            self.bus.publish("heal", entity=e, amount=p.heal_amount)
            self._enter("idle")
        apply_gravity(e, self.cfg.physics, dt)
        move_and_collide(e, world, dt)
        clamp_to_bounds(e, world)

    # ------------------------------------------------------------------ respawn

    def respawn_at(self, x: float, y: float) -> None:
        e = self.entity
        e.x, e.y, e.z = x, y, 0.0
        e.vx = e.vy = 0.0
        e.hp = e.max_hp
        e.alive = True
        self.stamina.value = self.stamina.max
        self.heal_charges = self.cfg.player.heal_charges
        self.attack = AttackState()
        self.damageable.iframes_timer = 0.0
        self.noise_timer = 1e9
        self.last_noise_pos = (x, y)
        self.noise_pulse = 0.0
        self.recover_erased_substance()
        self.blocking = False
        self._enter("idle")
