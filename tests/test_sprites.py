"""Optional image assets: JSON wiring, placeholders, headless render."""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

import slg.render.sprites as sprites  # noqa: E402
from slg.core.level import LevelSpec  # noqa: E402
from slg.core.player import InputIntents  # noqa: E402
from slg.core.session import Session  # noqa: E402
from slg.core.world import Platform  # noqa: E402
from slg.render.background import Background  # noqa: E402
from slg.render.renderer import Renderer  # noqa: E402
from slg.render.terrain import TerrainRenderer  # noqa: E402
from tests.conftest import make_spec  # noqa: E402


def test_spec_parses_art_fields():
    spec = make_spec(
        background="bg.png",
        sprites={"player": "hero.png", "crawler": "bug.png"},
        platforms=[
            {"x": 0, "y": 200, "w": 600, "h": 200, "texture": "rock.png"},
            {"x": 700, "y": 200, "w": 600, "h": 200},
        ],
    )
    assert spec.background == "bg.png"
    assert spec.sprites == {"player": "hero.png", "crawler": "bug.png"}
    assert spec.platforms[0].texture == "rock.png"
    assert spec.platforms[1].texture is None


def test_platform_texture_defaults_to_none():
    p = Platform(x=0, y=0, width=10, height=10)
    assert p.texture is None


def test_missing_file_renders_placeholder():
    surf = sprites.image_or_placeholder("no_such_file.png", (40, 30))
    assert surf.get_size() == (40, 30)
    assert surf.get_at((8, 5))[:3] == sprites._PLACEHOLDER


def test_real_image_loads_and_scales(tmp_path, monkeypatch):
    monkeypatch.setattr(sprites, "ART_DIR", tmp_path)
    monkeypatch.setattr(sprites, "_raw_cache", {})
    monkeypatch.setattr(sprites, "_sized_cache", {})
    src = pygame.Surface((8, 4), pygame.SRCALPHA)
    src.fill((10, 200, 30, 255))
    pygame.image.save(src, tmp_path / "blob.png")
    assert sprites.load_image("blob.png") is not None
    surf = sprites.image_or_placeholder("blob.png", (32, 16))
    assert surf.get_size() == (32, 16)
    assert surf.get_at((16, 8))[:3] == (10, 200, 30)


def test_terrain_bakes_textured_platform():
    p = Platform(x=0, y=0, width=100, height=50, texture="missing.png")
    terrain = TerrainRenderer([p])
    _plat, surf, origin = terrain._baked[0]
    assert surf.get_width() == 100 + 2 * 28  # padded like procedural bakes
    assert origin == (-28, -28)


def test_background_uses_image_layer():
    bg = Background((0, -600, 4200, 1600), image="missing_bg.png")
    assert len(bg._layers) == 1
    factor, surf, layer_w = bg._layers[0]
    assert factor == 0.30
    assert surf.get_height() == 720
    assert layer_w == int(0.30 * (4200 - 640)) + 1280 + 64


def test_background_without_image_keeps_procedural_layers():
    bg = Background((0, -600, 4200, 1600))
    assert len(bg._layers) == len(bg.LAYERS)


def test_renderer_draws_frames_with_missing_art(tmp_path, monkeypatch):
    """Sprites/background/texture pointing at absent files: placeholders, no crash."""
    monkeypatch.setattr(sprites, "ART_DIR", tmp_path)
    monkeypatch.setattr(sprites, "_raw_cache", {})
    monkeypatch.setattr(sprites, "_sized_cache", {})
    pygame.init()
    screen = pygame.display.set_mode((1280, 720))
    spec = make_spec(
        background="bg.png",
        sprites={"player": "hero.png", "crawler": "bug.png", "boss": "boss.png"},
        platforms=[{"x": 0, "y": 200, "w": 600, "h": 200, "texture": "rock.png"}],
    )
    session = Session(spec=spec)
    renderer = Renderer(session)
    for _ in range(5):
        session.update(session.cfg.physics.fixed_dt, InputIntents())
        renderer.update(session.cfg.physics.fixed_dt)
        renderer.draw(screen)
