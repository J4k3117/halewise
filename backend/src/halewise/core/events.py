# SPDX-License-Identifier: AGPL-3.0-only

"""Event bus: modules publish domain events, subscribers react after the transaction committed.

Delivery is in-process: :meth:`EventBus.publish` collects events in the scope; after a successful commit every
matching :class:`Subscription` runs in its own new scope, and live listeners (the UI stream ``/api/events``)
receive the event. A failing subscriber is logged and does not affect the publisher. If a subscriber must
survive restarts, it should enqueue a job (``jobs`` module) instead of doing the work itself.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import structlog

from halewise.contracts.events import DomainEvent

if TYPE_CHECKING:
    from halewise.core.runtime import Runtime, Scope

log = structlog.get_logger(__name__)

type EventHandler[E: DomainEvent] = Callable[[E, Scope], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class Subscription:
    """Declarative subscription listed in ``ModuleSpec.subscriptions``.

    Attributes:
        event: Event class to receive.
        handler: ``async def handler(event, scope)``; runs in a fresh scope after the publisher committed.
        name: Stable unique name, ``"<module>.<what>"``.
    """

    event: type[DomainEvent]
    handler: EventHandler[Any]
    name: str


class EventBus:
    """Collects the events of one scope; :class:`EventHub` delivers them after commit."""

    def __init__(self, scope: "Scope", hub: "EventHub") -> None:
        self._scope = scope
        self._hub = hub
        self._pending: list[DomainEvent] = []

    async def publish(self, event: DomainEvent) -> None:
        """Publish ``event`` as part of the current unit of work."""
        if not self._pending:
            self._scope.on_commit(self._flush, key="core.events")
        self._pending.append(event)

    async def _flush(self) -> None:
        events, self._pending = self._pending, []
        for event in events:
            await self._hub.deliver(event)


class EventHub:
    """Process-wide event delivery: subscriptions of the enabled modules plus live listeners."""

    def __init__(self, runtime: "Runtime", subscriptions: Sequence[Subscription]) -> None:
        self._runtime = runtime
        self._subscriptions = list(subscriptions)
        self._listeners: set[asyncio.Queue[DomainEvent]] = set()

    def bus(self, scope: "Scope") -> EventBus:
        """Return a bus bound to ``scope``."""
        return EventBus(scope, self)

    async def deliver(self, event: DomainEvent) -> None:
        """Run the subscribers of ``event`` (each in its own scope) and notify live listeners."""
        for sub in self._subscriptions:
            if not isinstance(event, sub.event):
                continue
            try:
                async with self._runtime.scope() as scope:
                    await sub.handler(event, scope)
            except Exception:
                log.exception("subscriber_failed", subscription=sub.name, event=event.event_type())
        for queue in list(self._listeners):
            if not queue.full():  # a stalled UI stream must not block delivery
                queue.put_nowait(event)

    @asynccontextmanager
    async def listen(self) -> AsyncIterator[asyncio.Queue[DomainEvent]]:
        """Receive every delivered event while the context is open (UI stream)."""
        queue: asyncio.Queue[DomainEvent] = asyncio.Queue(maxsize=1000)
        self._listeners.add(queue)
        try:
            yield queue
        finally:
            self._listeners.discard(queue)
