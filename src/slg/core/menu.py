"""Main-menu state machine: keyboard/mouse navigation and save-slot actions.

Headless, no pygame. `main.py` feeds navigation calls from input events and
executes the returned action ("new_game", "continue", "quit").
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from slg.core.progress import delete_progress

ITEM_CONTINUE = "continue"
ITEM_NEW = "new"
ITEM_DELETE = "delete"
ITEM_QUIT = "quit"

ACTION_NONE = "none"
ACTION_NEW_GAME = "new_game"
ACTION_CONTINUE = "continue"
ACTION_QUIT = "quit"


@dataclass
class MainMenu:
    """Main-menu cursor, disabled slots without a save and delete/new confirms."""

    has_save: bool = False
    selected: int = 0
    confirming: str | None = None
    confirm_selected: int = 1

    def __post_init__(self) -> None:
        if not self.is_enabled(self.active_item):
            self.selected = self.items.index(ITEM_NEW)

    @property
    def items(self) -> tuple[str, ...]:
        return (ITEM_CONTINUE, ITEM_NEW, ITEM_DELETE, ITEM_QUIT)

    def is_enabled(self, item: str) -> bool:
        if item in (ITEM_CONTINUE, ITEM_DELETE):
            return self.has_save
        return True

    @property
    def active_item(self) -> str:
        return self.items[self.selected]

    def move(self, delta: int) -> None:
        if self.confirming is not None:
            self.confirm_selected = (self.confirm_selected + delta) % 2
            return
        count = len(self.items)
        for step in range(1, count + 1):
            candidate = (self.selected + delta * step) % count
            if self.is_enabled(self.items[candidate]):
                self.selected = candidate
                return

    def hover(self, item: str) -> None:
        if self.confirming is None and item in self.items and self.is_enabled(item):
            self.selected = self.items.index(item)

    def back(self) -> bool:
        """Cancel an open confirmation; returns False when already at the root."""
        if self.confirming is None:
            return False
        self.confirming = None
        self.confirm_selected = 1
        return True

    def activate(self, path: str | Path | None = None) -> str:
        if self.confirming is not None:
            if self.confirm_selected != 0:
                self.back()
                return ACTION_NONE
            target = self.confirming
            self.back()
            if target == ITEM_DELETE:
                delete_progress(path)
                self.has_save = False
                self.selected = self.items.index(ITEM_NEW)
                return ACTION_NONE
            if target == ITEM_NEW:
                delete_progress(path)
                self.has_save = False
                return ACTION_NEW_GAME
            return ACTION_NONE

        item = self.active_item
        if not self.is_enabled(item):
            return ACTION_NONE
        if item == ITEM_CONTINUE:
            return ACTION_CONTINUE
        if item == ITEM_QUIT:
            return ACTION_QUIT
        if self.has_save:
            self.confirming = item
            self.confirm_selected = 1
            return ACTION_NONE
        return ACTION_NEW_GAME
