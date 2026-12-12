"""Optional image assets: backgrounds, platform textures, character sprites.

All art is procedural by default. A level JSON may reference PNG files in
data/art/ (``background``, per-platform ``texture``, ``sprites`` kind->file
mapping). Missing files render as magenta placeholders so a level stays
playable before the art exists.
"""

from __future__ import annotations

from pathlib import Path

import pygame

ART_DIR = Path(__file__).resolve().parents[1] / "data" / "art"

_PLACEHOLDER = (150, 45, 140)
_PLACEHOLDER_EDGE = (95, 20, 90)

_raw_cache: dict[str, pygame.Surface | None] = {}
_sized_cache: dict[tuple[str, tuple[int, int]], pygame.Surface] = {}


def load_image(name: str) -> pygame.Surface | None:
    """Load and cache a raw art file; None when the file does not exist."""
    if name in _raw_cache:
        return _raw_cache[name]
    path = ART_DIR / name
    surf: pygame.Surface | None = None
    if path.is_file():
        try:
            surf = pygame.image.load(path)
            try:
                surf = surf.convert_alpha()
            except pygame.error:
                pass  # no display yet — raw surface still works
        except pygame.error:
            surf = None
    _raw_cache[name] = surf
    return surf


def placeholder(name: str, size: tuple[int, int]) -> pygame.Surface:
    """Magenta slab with a cross: a loud, unmistakable 'art missing' marker."""
    key = (f"<placeholder>{name}", size)
    surf = _sized_cache.get(key)
    if surf is not None:
        return surf
    w, h = max(4, size[0]), max(4, size[1])
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((*_PLACEHOLDER, 255))
    pygame.draw.rect(surf, _PLACEHOLDER_EDGE, (0, 0, w, h), 2)
    pygame.draw.line(surf, (235, 210, 235), (2, 2), (w - 3, h - 3), 2)
    pygame.draw.line(surf, (235, 210, 235), (w - 3, 2), (2, h - 3), 2)
    if len(_sized_cache) < 512:
        _sized_cache[key] = surf
    return surf


def image_or_placeholder(name: str, size: tuple[int, int]) -> pygame.Surface:
    """Art file scaled to size, or the placeholder when it is missing."""
    key = (name, size)
    surf = _sized_cache.get(key)
    if surf is not None:
        return surf
    raw = load_image(name)
    if raw is None:
        return placeholder(name, size)
    surf = pygame.transform.smoothscale(raw, size)
    if len(_sized_cache) < 512:
        _sized_cache[key] = surf
    return surf


def draw_entity_sprite(surface: pygame.Surface, entity, to_screen, name: str) -> None:
    """Blit a character sprite centered on the entity AABB, flipped by facing.

    The image is stretched to the entity's width/height, so the artist's
    canvas should already match the hitbox aspect (see design.md).
    facing=1 keeps the image as drawn (character looks right).
    """
    w = max(1, int(round(entity.width)))
    h = max(1, int(round(entity.height)))
    key = (name, (w, h), entity.facing)
    img = _sized_cache.get(key)
    if img is None:
        img = image_or_placeholder(name, (w, h))
        if entity.facing < 0:
            img = pygame.transform.flip(img, True, False)
        if len(_sized_cache) < 512:
            _sized_cache[key] = img
    sx, sy = to_screen(entity.x, entity.y, entity.z)
    surface.blit(img, (sx - w // 2, sy - h // 2))
