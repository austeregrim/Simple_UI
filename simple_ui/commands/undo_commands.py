"""Snapshot-based QUndoCommand with optional merge support."""

from __future__ import annotations

import copy
from typing import Any, Callable, Optional

from PyQt5.QtWidgets import QUndoCommand


class SnapshotCommand(QUndoCommand):
    """Stores before/after project dicts and selection lists for reliable undo/redo."""

    def __init__(
        self,
        text: str,
        before_state: dict[str, Any],
        after_state: dict[str, Any],
        before_sel: list[str],
        after_sel: list[str],
        apply_fn: Callable[[dict[str, Any], list[str]], None],
        merge_id: int = -1,
    ) -> None:
        super().__init__(text)
        self.before_state = copy.deepcopy(before_state)
        self.after_state = copy.deepcopy(after_state)
        self.before_sel = list(before_sel)
        self.after_sel = list(after_sel)
        self._apply_fn = apply_fn
        self._merge_id = merge_id
        self._first_redo = True

    def id(self) -> int:
        return self._merge_id

    def mergeWith(self, other: QUndoCommand) -> bool:
        if self._merge_id < 0 or not isinstance(other, SnapshotCommand):
            return False
        if other._merge_id != self._merge_id:
            return False
        self.after_state = copy.deepcopy(other.after_state)
        self.after_sel = list(other.after_sel)
        return True

    def undo(self) -> None:
        self._apply_fn(copy.deepcopy(self.before_state), list(self.before_sel))

    def redo(self) -> None:
        if self._first_redo:
            self._first_redo = False
            return
        self._apply_fn(copy.deepcopy(self.after_state), list(self.after_sel))
