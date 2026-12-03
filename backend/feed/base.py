"""Common interface for anything that produces a stream of FeedEvents."""
from __future__ import annotations

from typing import AsyncIterator, Protocol, runtime_checkable

from .events import FeedEvent


@runtime_checkable
class FeedSource(Protocol):
    """A source of normalized events in timestamp order.

    Implementations: OpenF1ReplaySource (historical), F1LiveSignalRSource (future, stub).
    """

    def events(self) -> AsyncIterator[FeedEvent]:
        """Async-iterate events. Replay sources pace them in (scaled) real time."""
        ...
