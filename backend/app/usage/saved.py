"""Results kept in memory for a while, so the same work isn't done again on every page view."""
from __future__ import annotations

from collections import OrderedDict
from time import monotonic
from typing import Hashable


class Saved:
    """At most `limit` texts, each for `seconds`. When full, the one used longest ago goes."""

    def __init__(self, limit: int, seconds: float) -> None:
        self.limit, self.seconds = limit, seconds
        self._kept: OrderedDict[Hashable, tuple[float, str]] = OrderedDict()

    def get(self, key: Hashable) -> str | None:
        at, text = self._kept.get(key, (0.0, None))
        if text is None:
            return None
        if monotonic() - at >= self.seconds:
            del self._kept[key]
            return None
        self._kept.move_to_end(key)
        return text

    def put(self, key: Hashable, text: str) -> None:
        self._kept[key] = (monotonic(), text)
        self._kept.move_to_end(key)
        if len(self._kept) > self.limit:
            self._kept.popitem(last=False)
