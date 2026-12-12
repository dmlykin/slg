"""Main-menu rendering: baked sanctum backdrop, cached labels, confirm dialog."""

from __future__ import annotations

import math

import pygame

from slg.core.menu import (
    ITEM_CONTINUE,
    ITEM_DELETE,
    ITEM_NEW,
    ITEM_QUIT,
    MainMenu,
)
from slg.core.progress import Progress
from slg.render.background import Background
from slg.render.camera import SCREEN_H, SCREEN_W, SideProjection
from slg.render.palette import PALETTE, set_theme

ITEM_LABELS = {
    ITEM_CONTINUE: "Продолжить игру",
    ITEM_NEW: "Новая игра",
    ITEM_DELETE: "Удалить сохранение",
    ITEM_QUIT: "Выход",
}

CONFIRM_TEXT = {
    ITEM_DELETE: ("Удалить сохранение безвозвратно?", "Да, удалить"),
    ITEM_NEW: ("Начать новую игру? Сохранение будет удалено.", "Да, начать"),
}
CONFIRM_CANCEL = "Отмена"

TITLE_Y = 190
SUBTITLE_Y = 244
MENU_X = 470
MENU_Y = 320
MENU_STEP = 52
CONFIRM_Y = 330


class MenuRenderer:
    """Read-only view over `MainMenu` + `Progress`; no simulation state."""

    def __init__(self) -> None:
        set_theme("sanctum")
        bounds = (0.0, 0.0, SCREEN_W + 400.0, float(SCREEN_H))
        self.background = Background(bounds, theme="sanctum")
        self.projection = SideProjection(bounds)
        self.title_font = pygame.font.Font(None, 72)
        self.item_font = pygame.font.Font(None, 30)
        self.hint_font = pygame.font.Font(None, 18)
        self._cache: dict[tuple[int, str, tuple[int, int, int]], pygame.Surface] = {}
        self._item_rects: dict[str, pygame.Rect] = {}
        self._confirm_rects: list[pygame.Rect] = []

    def _text(self, font: pygame.font.Font, text: str,
              color: tuple[int, int, int]) -> pygame.Surface:
        key = (id(font), text, color)
        surf = self._cache.get(key)
        if surf is None:
            surf = font.render(text, True, color)
            self._cache[key] = surf
        return surf

    def item_at(self, pos: tuple[int, int]) -> str | None:
        for item, rect in self._item_rects.items():
            if rect.collidepoint(pos):
                return item
        return None

    def confirm_at(self, pos: tuple[int, int]) -> int | None:
        for index, rect in enumerate(self._confirm_rects):
            if rect.collidepoint(pos):
                return index
        return None

    def draw(self, surface: pygame.Surface, menu: MainMenu,
             progress: Progress | None = None, time: float = 0.0) -> None:
        drift = math.sin(time * 0.12) * 140.0
        self.projection.snap_to((self.projection.bounds[2] / 2.0) + drift, 0.0)
        self.background.draw(surface, self.projection)

        shade = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        shade.fill((8, 7, 6, 125))
        surface.blit(shade, (0, 0))

        title = self._text(self.title_font, "ГИБНУЩИЙ МИР", PALETTE["bone"])
        surface.blit(title, title.get_rect(center=(SCREEN_W // 2, TITLE_Y)))
        subtitle = self._text(self.hint_font, "СНЯТИЕ ТЯГОТ", PALETTE["spore"])
        surface.blit(subtitle, subtitle.get_rect(center=(SCREEN_W // 2, SUBTITLE_Y)))

        self._item_rects.clear()
        for index, item in enumerate(menu.items):
            enabled = menu.is_enabled(item)
            active = index == menu.selected and menu.confirming is None
            color = PALETTE["ui_text"] if enabled else PALETTE["ui_dim"]
            if active:
                color = PALETTE["spore"]
            label = self._text(self.item_font, ITEM_LABELS[item], color)
            y = MENU_Y + index * MENU_STEP
            rect = label.get_rect(midleft=(MENU_X, y))
            self._item_rects[item] = rect.inflate(32, 14)
            if active:
                pulse = 0.6 + 0.4 * math.sin(time * 4.0)
                marker_color = tuple(int(c * (0.65 + 0.35 * pulse))
                                     for c in PALETTE["spore"])
                marker = self._text(self.item_font, "›", marker_color)
                surface.blit(marker, marker.get_rect(midright=(rect.left - 14, y)))
            surface.blit(label, rect)

        if menu.has_save and progress is not None and menu.confirming is None:
            summary = (f"Снято тягот: {len(progress.defeated)} из 3  ·  "
                       f"Субстанция: {progress.substance:.0f}")
            if progress.deposited > 0:
                summary += f"  ·  Снято Жрице: {progress.deposited:.0f}"
            info = self._text(self.hint_font, summary, PALETTE["ui_text"])
            surface.blit(info, info.get_rect(midleft=(MENU_X, MENU_Y + 4 * MENU_STEP - 6)))

        hint = self._text(
            self.hint_font,
            "↑/↓ или W/S — выбор    Enter / E — подтвердить    Esc — назад",
            PALETTE["ui_text"],
        )
        surface.blit(hint, hint.get_rect(center=(SCREEN_W // 2, SCREEN_H - 48)))

        self._confirm_rects.clear()
        if menu.confirming is not None:
            self._draw_confirm(surface, menu.confirming, menu.confirm_selected)

    def _draw_confirm(self, surface: pygame.Surface, kind: str,
                      confirm_selected: int) -> None:
        shade = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        shade.fill((5, 5, 4, 180))
        surface.blit(shade, (0, 0))

        question, yes_label = CONFIRM_TEXT[kind]
        box_w, box_h = 600, 190
        box_rect = pygame.Rect(0, 0, box_w, box_h)
        box_rect.center = (SCREEN_W // 2, CONFIRM_Y + 30)
        panel = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
        panel.fill((*PALETTE["silhouette"], 235))
        surface.blit(panel, box_rect)
        pygame.draw.rect(surface, PALETTE["rim"], box_rect, width=1, border_radius=4)

        label = self._text(self.item_font, question, PALETTE["bone"])
        surface.blit(label, label.get_rect(midtop=(box_rect.centerx, box_rect.top + 30)))

        options = (yes_label, CONFIRM_CANCEL)
        for index, option in enumerate(options):
            active = index == confirm_selected
            color = PALETTE["blood"] if (active and index == 0) else (
                PALETTE["spore"] if active else PALETTE["ui_text"])
            opt = self._text(self.item_font, option, color)
            rect = opt.get_rect(center=(box_rect.centerx + (index - 0.5) * 210,
                                        box_rect.bottom - 52))
            self._confirm_rects.append(rect.inflate(24, 14))
            if active:
                pygame.draw.rect(surface, PALETTE["rim"], rect.inflate(20, 10),
                                 width=1, border_radius=4)
            surface.blit(opt, rect)
