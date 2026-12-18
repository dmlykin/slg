"""All gameplay timings and numbers live here — tune the feel without touching logic."""

from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class PhysicsConfig:
    gravity: float = 2400.0          # px/s^2
    max_fall_speed: float = 1400.0   # px/s
    fixed_dt: float = 1.0 / 60.0     # simulation step
    sharp_edge_damage: int = 14
    sharp_edge_knockback: float = 210.0
    sharp_side_width: float = 7.0
    sharp_side_inset: float = 5.0
    ledge_probe_forward: float = 6.0
    ledge_probe_down: float = 8.0
    kill_zone_damage: int = 10_000


@dataclass(frozen=True)
class PlayerConfig:
    max_hp: int = 100
    max_stamina: float = 100.0
    stamina_regen: float = 34.0        # per second, when not spending
    stamina_regen_delay: float = 0.45  # seconds after an action before regen
    run_speed: float = 270.0
    accel: float = 2600.0
    air_control: float = 0.55
    jump_velocity: float = -840.0
    jump_cut_multiplier: float = 0.45  # velocity kept when Space released early
    coyote_time: float = 0.10
    heal_charges: int = 3
    heal_amount: int = 45
    hurt_stun: float = 0.28
    hurt_knockback: float = 260.0
    invuln_after_hit: float = 0.35
    width: float = 26.0
    height: float = 56.0
    death_respawn_delay: float = 1.6
    checkpoint_respawn_lift: float = 40.0
    noise_pulse_interval: float = 0.35
    run_anim_threshold: float = 12.0


@dataclass(frozen=True)
class RollConfig:
    duration: float = 0.38
    speed: float = 540.0
    stamina_cost: float = 26.0
    iframes_start: float = 0.03
    iframes_end: float = 0.30
    exit_speed_mult: float = 0.3


@dataclass(frozen=True)
class AttackConfig:
    """A weapon swing: windup -> active (hitbox live) -> recovery."""

    name: str
    windup: float
    active: float
    recovery: float
    damage: int
    stamina_cost: float
    stagger_damage: float
    reach: float          # hitbox horizontal extent from entity center
    height: float         # hitbox vertical extent
    knockback: float = 180.0
    hit_pause: float = 0.04


@dataclass(frozen=True)
class CombatConfig:
    light: AttackConfig = field(
        default_factory=lambda: AttackConfig(
            name="light",
            windup=0.13, active=0.08, recovery=0.21,
            damage=12, stamina_cost=14.0, stagger_damage=22.0,
            reach=64.0, height=46.0, knockback=170.0, hit_pause=0.04,
        )
    )
    heavy: AttackConfig = field(
        default_factory=lambda: AttackConfig(
            name="heavy",
            windup=0.34, active=0.10, recovery=0.40,
            damage=30, stamina_cost=32.0, stagger_damage=48.0,
            reach=78.0, height=54.0, knockback=340.0, hit_pause=0.08,
        )
    )
    heal_duration: float = 0.95
    # sword block (hold): frontal hits are blunted for stamina
    block_damage_mult: float = 0.25    # damage taken multiplier on a successful block
    block_knockback_mult: float = 0.2
    block_stamina_cost: float = 22.0   # per blocked hit
    block_move_mult: float = 0.35      # walk speed while blocking
    heavy_drift_speed: float = 40.0
    attack_recovery_friction: float = 0.85
    heal_friction: float = 0.8
    enemy_stagger_friction: float = 0.86
    projectile_stagger_damage: float = 120.0
    projectile_life: float = 4.0
    projectile_radius: float = 8.0
    projectile_damage: int = 10


@dataclass(frozen=True)
class DensityConfig:
    """Substance of the old world absorbed by the player.

    `substance` grows with each kill, caps at `max_substance`; density is
    `1 + density_per_substance * substance` and never resets on death.
    """

    max_substance: float = 200.0
    density_per_substance: float = 0.005  # density = 1 + 0.005 * substance
    hp_bonus_max: float = 0.35            # max_hp = base * (1 + 0.35 * p)
    damage_bonus_max: float = 0.15        # player damage * (1 + 0.15 * p)
    hearing_scale: float = 0.5            # hearing window * density ** 0.5
    relief_step: float = 50.0             # one confirmed act at the Priestess


@dataclass(frozen=True)
class CrawlerConfig:
    """Melee enemy: patrol -> aggro -> telegraph -> strike -> recover."""

    max_hp: int = 42
    patrol_speed: float = 60.0
    chase_speed: float = 175.0
    patrol_range: float = 110.0
    aggro_range: float = 300.0
    aggro_vertical: float = 90.0
    attack_range: float = 62.0
    telegraph: float = 0.48
    strike_active: float = 0.12
    recover: float = 0.85
    damage: int = 14
    knockback: float = 300.0
    stagger_damage: float = 18.0
    poise: float = 40.0
    poise_regen: float = 20.0
    stagger_time: float = 0.9
    substance_yield: float = 8.0
    width: float = 46.0
    height: float = 30.0
    approach_stop_mult: float = 0.7
    telegraph_friction: float = 0.85
    strike_speed_mult: float = 1.4
    strike_hit_at: float = 0.5        # fraction of strike_active
    recover_friction: float = 0.8
    recover_cooldown: float = 0.2
    bite_top_mult: float = 0.7
    bite_height_mult: float = 1.4


@dataclass(frozen=True)
class SpitterConfig:
    """Ranged enemy: keeps distance, telegraphs, lobs a spore projectile."""

    max_hp: int = 30
    hop_speed: float = 240.0
    keep_min: float = 170.0
    keep_max: float = 420.0
    aggro_range: float = 460.0
    telegraph: float = 0.62
    recover: float = 1.25
    projectile_speed: float = 460.0
    projectile_min_time: float = 0.35  # minimum ballistic flight time (s)
    projectile_damage: int = 12
    projectile_radius: float = 9.0
    poise: float = 25.0
    poise_regen: float = 20.0
    stagger_time: float = 0.8
    substance_yield: float = 10.0
    width: float = 38.0
    height: float = 40.0
    idle_friction: float = 0.85
    approach_speed_mult: float = 0.7
    telegraph_friction: float = 0.85
    recover_friction: float = 0.85
    recover_cooldown: float = 0.3
    spawn_forward_mult: float = 1.0
    spawn_lift_mult: float = 0.4


@dataclass(frozen=True)
class ShardConfig:
    """Ambush enemy: dormant shard -> glint -> dash through the player -> recover."""

    max_hp: int = 34
    wake_radius: float = 150.0
    wake_vertical: float = 110.0
    telegraph: float = 0.5
    lunge_time: float = 0.3
    lunge_speed: float = 620.0
    lunge_damage: int = 16
    lunge_knockback: float = 340.0
    recover: float = 1.4
    drift_speed: float = 55.0
    relunge_cooldown: float = 1.1
    poise: float = 30.0
    poise_regen: float = 20.0
    stagger_time: float = 0.7
    substance_yield: float = 12.0
    width: float = 34.0
    height: float = 44.0
    idle_friction: float = 0.85
    telegraph_friction: float = 0.82
    recover_friction: float = 0.8
    relunge_range_mult: float = 1.3


@dataclass(frozen=True)
class OrbConfig:
    """Ball lightning of the well: an invulnerable floating hazard.

    It hovers above its ledge, homes in on the player and hurts on contact.
    Lure it over the central shaft and it falls; the boss arena floor shatters
    it on impact.
    """

    width: float = 34.0
    height: float = 34.0
    float_speed: float = 110.0
    chase_speed: float = 170.0
    aggro_range: float = 340.0
    aggro_vertical: float = 140.0
    hover_lift: float = 16.0
    bob_amplitude: float = 5.0
    bob_rate: float = 3.2
    contact_damage: int = 14
    contact_knockback: float = 280.0
    contact_cooldown: float = 0.9
    support_probe_ahead: float = 26.0
    support_step_tolerance: float = 4.0
    support_max_drop: float = 80.0
    hover_lerp: float = 8.0


@dataclass(frozen=True)
class BossConfig:
    max_hp: int = 420
    move_speed: float = 150.0
    phase2_at: float = 0.5           # fraction of max_hp
    phase2_speed_mult: float = 1.35
    phase2_telegraph_mult: float = 0.7
    poise: float = 120.0
    poise_regen: float = 30.0
    stagger_time: float = 1.1
    width: float = 96.0
    height: float = 120.0
    # patterns
    slam_telegraph: float = 0.70
    slam_active: float = 0.16
    slam_recover: float = 0.90
    slam_damage: int = 26
    slam_range: float = 150.0
    sweep_telegraph: float = 0.62
    sweep_active: float = 0.14
    sweep_recover: float = 0.75
    sweep_damage: int = 18
    sweep_range: float = 190.0
    volley_telegraph: float = 0.66
    volley_recover: float = 1.05
    volley_count: int = 5
    volley_spread: float = 0.36
    volley_damage: int = 10
    volley_projectile_speed: float = 380.0
    idle_between_patterns: float = 0.55
    # distance band kept during idle (0 = close in like the level 01 boss)
    keep_min: float = 0.0
    keep_max: float = 0.0
    # mirror of the player's density applied at arena activation (p = density_norm)
    mirror_damage_bonus: float = 0.0     # damage * (1 + bonus * p)
    mirror_hp_bonus: float = 0.0         # max_hp * (1 + bonus * p)
    mirror_speed_bonus: float = 0.0      # speed * (1 + bonus * (1 - p))
    mirror_telegraph_cut: float = 0.0    # telegraph * (1 - cut * (1 - p))
    # motion and hit timing
    roar_duration: float = 1.1
    stagger_friction: float = 0.86
    idle_friction: float = 0.8
    telegraph_friction: float = 0.8
    recover_friction: float = 0.85
    close_engage_mult: float = 0.8
    slam_speed_mult: float = 0.6
    slam_hit_at: float = 0.5          # fraction of slam_active
    slam_knockback: float = 420.0
    sweep_speed_mult: float = 1.2
    sweep_hit_at: float = 0.5         # fraction of sweep_active
    sweep_knockback: float = 340.0
    phase2_extra_shots: int = 2
    volley_interval: float = 0.09
    volley_end_delay: float = 0.1
    volley_min_flight_time: float = 0.3
    volley_projectile_radius: float = 10.0
    prism_panic_mult: float = 0.55    # prism sweeps below this * slam_range
    close_pattern_mult: float = 0.6   # close-range mix below this * slam_range
    far_orb_mult: float = 1.5         # keeper calls orbs beyond this * slam_range


@dataclass(frozen=True)
class KeeperConfig(BossConfig):
    """Blind keeper of the well: hears noise, strikes where it last heard you."""

    max_hp: int = 480
    move_speed: float = 120.0
    phase2_at: float = 0.5
    phase2_speed_mult: float = 1.25
    phase2_telegraph_mult: float = 0.78
    poise: float = 120.0
    poise_regen: float = 28.0
    stagger_time: float = 1.0
    width: float = 76.0
    height: float = 136.0
    # lantern slam
    slam_telegraph: float = 0.75
    slam_active: float = 0.24
    slam_recover: float = 1.00
    slam_damage: int = 26
    slam_range: float = 170.0
    slam_hit_at: float = 0.4
    slam_knockback: float = 360.0
    # echo wave
    sweep_telegraph: float = 0.65
    sweep_active: float = 1.0
    sweep_recover: float = 0.90
    sweep_damage: int = 18
    sweep_range: float = 800.0
    sweep_knockback: float = 320.0
    # call of the deep (falling orbs + shock zones)
    volley_telegraph: float = 0.80
    volley_recover: float = 1.00
    volley_count: int = 2
    volley_damage: int = 14
    volley_knockback: float = 260.0
    idle_between_patterns: float = 0.90
    # hearing
    hearing_memory: float = 2.5
    echo_speed: float = 850.0
    echo_thickness: float = 40.0
    orb_fall_time: float = 0.45
    orb_fall_height: float = 380.0
    orb_spread: float = 120.0
    orb_zone_radius: float = 70.0
    orb_zone_life: float = 1.6
    zone_hit_cooldown: float = 0.70
    zone_vertical_tolerance: float = 40.0
    keep_min: float = 0.0
    keep_max: float = 0.0


@dataclass(frozen=True)
class EndConfig(BossConfig):
    """The End: a broken double of the player wearing the Old Beginning's mask.

    Its attacks temporarily erase the player's density; outside the void the
    erased substance slowly returns on its own, and death or victory restores
    all of it (Nothing cannot undo what already gained density).
    """

    max_hp: int = 520
    move_speed: float = 165.0
    phase2_at: float = 0.5
    phase2_speed_mult: float = 1.3
    phase2_telegraph_mult: float = 0.72
    poise: float = 110.0
    poise_regen: float = 26.0
    stagger_time: float = 1.0
    width: float = 64.0
    height: float = 112.0
    # phantom_heavy: a stiff, memorized heavy swing
    slam_telegraph: float = 0.85
    slam_active: float = 0.18
    slam_recover: float = 0.95
    slam_damage: int = 28
    slam_range: float = 150.0
    slam_speed_mult: float = 0.35
    slam_knockback: float = 420.0
    # void_roll: a dash that leaves pools of Nothing behind
    sweep_telegraph: float = 0.55
    sweep_active: float = 0.42
    sweep_recover: float = 0.70
    sweep_damage: int = 18
    sweep_knockback: float = 300.0
    roll_speed: float = 520.0
    roll_zone_interval: float = 0.10
    # void_volley: fans of hollow shards
    volley_telegraph: float = 0.70
    volley_recover: float = 0.90
    volley_count: int = 3
    volley_interval: float = 0.16
    volley_damage: int = 12
    volley_projectile_speed: float = 340.0
    volley_spread: float = 0.22
    idle_between_patterns: float = 0.65
    # Nothing pools on the floor
    void_zone_radius: float = 55.0
    void_zone_life: float = 2.4
    void_zone_damage: int = 8
    void_zone_knockback: float = 160.0
    zone_hit_cooldown: float = 0.60
    zone_vertical_tolerance: float = 44.0
    # temporary density erasure
    erase_per_hit: float = 25.0
    erase_per_shot: float = 15.0
    erase_per_zone_tick: float = 15.0
    erase_regen: float = 10.0          # substance/s restored while outside Nothing
    # density mirror: a full player feeds it mass; a light one faces pure speed
    mirror_hp_bonus: float = 0.30
    mirror_speed_bonus: float = 0.20
    mirror_telegraph_cut: float = 0.15
    far_volley_mult: float = 1.8       # beyond this * slam_range it opens with a volley


@dataclass(frozen=True)
class HubConfig:
    """Hub interactions: the Three-Faced priestess and her masks."""

    face_radius: float = 70.0      # horizontal reach of one face's zone
    interact_vertical_pad: float = 40.0
    portal_radius: float = 70.0    # horizontal reach of a defeated boss's return gate


@dataclass(frozen=True)
class Config:
    """Root config. Replace via dataclasses.replace for tuning."""

    physics: PhysicsConfig = field(default_factory=PhysicsConfig)
    player: PlayerConfig = field(default_factory=PlayerConfig)
    roll: RollConfig = field(default_factory=RollConfig)
    combat: CombatConfig = field(default_factory=CombatConfig)
    crawler: CrawlerConfig = field(default_factory=CrawlerConfig)
    spitter: SpitterConfig = field(default_factory=SpitterConfig)
    shard: ShardConfig = field(default_factory=ShardConfig)
    orb: OrbConfig = field(default_factory=OrbConfig)
    density: DensityConfig = field(default_factory=DensityConfig)
    boss: BossConfig = field(default_factory=lambda: BossConfig(
        mirror_damage_bonus=0.5,
    ))
    blade: BossConfig = field(default_factory=lambda: BossConfig(
        max_hp=210,
        move_speed=185.0,
        poise=70.0,
        poise_regen=24.0,
        width=64.0,
        height=96.0,
        slam_telegraph=0.62,
        slam_active=0.14,
        slam_recover=0.62,
        slam_damage=18,
        slam_range=140.0,
        sweep_telegraph=0.55,
        sweep_active=0.12,
        sweep_recover=0.52,
        sweep_damage=13,
        sweep_range=180.0,
        volley_count=3,
        volley_damage=8,
        idle_between_patterns=0.55,
        mirror_hp_bonus=0.25,
        mirror_speed_bonus=0.20,
        mirror_telegraph_cut=0.10,
    ))
    prism: BossConfig = field(default_factory=lambda: BossConfig(
        max_hp=140,
        move_speed=160.0,
        poise=55.0,
        poise_regen=22.0,
        width=64.0,
        height=96.0,
        slam_telegraph=0.68,
        slam_active=0.14,
        slam_recover=0.80,
        slam_damage=15,
        slam_range=130.0,
        sweep_telegraph=0.62,
        sweep_active=0.12,
        sweep_recover=0.70,
        sweep_damage=11,
        sweep_range=170.0,
        volley_telegraph=0.62,
        volley_recover=0.78,
        volley_count=4,
        volley_spread=0.40,
        volley_damage=7,
        volley_projectile_speed=380.0,
        idle_between_patterns=0.65,
        keep_min=250.0,
        keep_max=470.0,
        mirror_hp_bonus=0.25,
        mirror_speed_bonus=0.20,
        mirror_telegraph_cut=0.10,
    ))
    keeper: KeeperConfig = field(default_factory=KeeperConfig)
    end: EndConfig = field(default_factory=EndConfig)
    hub: HubConfig = field(default_factory=HubConfig)

    def with_overrides(self, **section_overrides) -> Config:
        cfg = self
        for name, overrides in section_overrides.items():
            section = getattr(cfg, name)
            cfg = replace(cfg, **{name: replace(section, **overrides)})
        return cfg
