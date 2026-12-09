# SPDX-License-Identifier: AGPL-3.0-only

"""Ports of the ``integrations`` module: the only file other modules may import.

Ports change additively only (update the tests in the same commit).

Withings: the user connects the account once (OAuth2 in the browser); Halewise then fetches the scale weights
regularly and hands them to ``body`` (:meth:`halewise.modules.body.ports.BodyService.add_weights`).
"""

from datetime import datetime
from typing import Protocol

from halewise.contracts.base import ContractModel


class WithingsStatus(ContractModel):
    """State of the Withings connection."""

    configured: bool
    """Client ID, secret and redirect URL are set (``[modules.integrations]``)."""
    connected: bool
    last_sync_at: datetime | None = None
    last_error: str | None = None
    imported: int = 0
    """Measure groups imported so far."""


class WithingsConnect(ContractModel):
    """Where to send the browser to log in at Withings."""

    url: str


class WithingsSync(ContractModel):
    """Result of fetching the measurements."""

    imported: int
    """New weights stored in ``body``."""
    duplicates: int
    """Weights ``body`` knew already (e.g. from a CSV import)."""
    error: str | None = None
    """Why the fetch failed (then nothing was imported)."""


class WithingsService(Protocol):
    """Connection to the Withings cloud (scale weights)."""

    async def status(self) -> WithingsStatus:
        """Return the state of the connection."""
        ...

    async def connect_url(self) -> WithingsConnect:
        """Return the Withings login URL with a fresh ``state``.

        Raises:
            UnavailableError: If the integration is not configured.
        """
        ...

    async def complete(self, code: str, state: str) -> None:
        """Finish the login: check ``state``, exchange ``code`` for tokens and store them encrypted.

        Raises:
            ValidationFailedError: If ``state`` is unknown or expired.
            UnavailableError: If Withings refuses the code or is unreachable.
        """
        ...

    async def sync(self) -> WithingsSync:
        """Fetch new measurements and store the weights (failures end up in ``error`` and ``last_error``)."""
        ...

    async def disconnect(self) -> None:
        """Forget the tokens (imported weights stay)."""
        ...
