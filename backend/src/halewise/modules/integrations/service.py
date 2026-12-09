# SPDX-License-Identifier: AGPL-3.0-only

"""Withings connection: OAuth login, encrypted tokens and the import of scale weights into ``body``."""

import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final

from sqlalchemy import delete, func, select

from halewise.core.config import Settings
from halewise.core.crypto import decrypt_secret, encrypt_secret
from halewise.core.errors import HalewiseError, UnavailableError, ValidationFailedError
from halewise.core.i18n import Language, Text
from halewise.core.runtime import Scope
from halewise.modules.body.ports import BodyService, WeightIn
from halewise.modules.integrations.adapters.withings import WithingsClient, WithingsError, new_client
from halewise.modules.integrations.models import OAuthState, WithingsAccount, WithingsGroup
from halewise.modules.integrations.ports import WithingsConnect, WithingsStatus, WithingsSync

STATE_TTL: Final = timedelta(minutes=10)
"""How long a login may take."""
REFRESH_MARGIN: Final = timedelta(minutes=5)
"""Refresh the access token this long before it expires."""
DEFAULT_SYNC_HOURS: Final = 3.0
HTTP_COMPONENT: Final = "integrations.http"
NOT_CONFIGURED: Final = Text(
    "Withings is not set up: withings_client_id, withings_client_secret and withings_redirect_uri are missing in "
    "[modules.integrations] (see docs/operations.md).",
    "Withings ist nicht eingerichtet: withings_client_id, withings_client_secret und withings_redirect_uri fehlen "
    "in [modules.integrations] (siehe docs/operations.md).",
)


@dataclass(frozen=True, slots=True)
class WithingsConfig:
    """The Withings app of this installation (``[modules.integrations]``)."""

    client_id: str
    client_secret: str
    redirect_uri: str
    sync_hours: float


def withings_config(settings: Settings) -> WithingsConfig | None:
    """Return the configured Withings app, or ``None`` if a value is missing."""
    options: dict[str, Any] = settings.modules.options("integrations")
    client_id = str(options.get("withings_client_id") or "").strip()
    secret = str(options.get("withings_client_secret") or "").strip()
    redirect = str(options.get("withings_redirect_uri") or "").strip()
    if not (client_id and secret and redirect):
        return None
    hours = float(options.get("withings_sync_hours") or DEFAULT_SYNC_HOURS)
    return WithingsConfig(client_id, secret, redirect, max(0.25, hours))


def _message(error: Exception, language: Language) -> str:
    """Return the user-facing message of a failed fetch in ``language`` (at most 500 characters)."""
    text: str | None = None
    if isinstance(error, WithingsError):
        text = error.text.get(language)
    elif isinstance(error, HalewiseError):
        text = error.detail_in(language)
    return (text or str(error))[:500]


class WithingsServiceImpl:
    """Withings connection in ``integrations_withings`` and friends."""

    def __init__(self, scope: Scope) -> None:
        self._scope = scope

    def _client(self) -> WithingsClient:
        config = withings_config(self._scope.settings)
        if config is None:
            raise UnavailableError(NOT_CONFIGURED)
        http = self._scope.runtime.component(HTTP_COMPONENT, new_client)
        return WithingsClient(http, config.client_id, config.client_secret, config.redirect_uri)

    async def _account(self) -> WithingsAccount | None:
        return await self._scope.session.scalar(select(WithingsAccount).limit(1))

    async def status(self) -> WithingsStatus:
        """Return the state of the connection."""
        account = await self._account()
        imported = await self._scope.session.scalar(select(func.count()).select_from(WithingsGroup)) or 0
        return WithingsStatus(
            configured=withings_config(self._scope.settings) is not None,
            connected=account is not None,
            last_sync_at=account.last_sync_at if account else None,
            last_error=account.last_error if account else None,
            imported=imported,
        )

    async def connect_url(self) -> WithingsConnect:
        """Return the Withings login URL with a fresh, single-use ``state``."""
        client = self._client()
        now = self._scope.clock.now()
        await self._scope.session.execute(delete(OAuthState).where(OAuthState.created_at < now - STATE_TTL))
        state = secrets.token_urlsafe(32)
        self._scope.session.add(OAuthState(state=state, created_at=now))
        await self._scope.session.flush()
        return WithingsConnect(url=client.authorize_url(state))

    async def complete(self, code: str, state: str) -> None:
        """Finish the login: check ``state``, exchange ``code`` and store the tokens encrypted."""
        now = self._scope.clock.now()
        pending = await self._scope.session.get(OAuthState, state) if state else None
        if pending is None or pending.created_at < now - STATE_TTL:
            raise ValidationFailedError(
                Text(
                    "The Withings login has expired or is invalid – please start again.",
                    "Die Anmeldung bei Withings ist abgelaufen oder ungültig – bitte neu starten.",
                )
            )
        await self._scope.session.delete(pending)
        try:
            tokens = await self._client().request_token(code, now)
        except WithingsError as exc:
            raise UnavailableError(exc.text) from exc
        settings = self._scope.settings
        account = await self._account()
        if account is None:
            account = WithingsAccount(userid=tokens.userid, connected_at=now)
            self._scope.session.add(account)
        account.userid = tokens.userid
        account.access_token_enc = encrypt_secret(settings, tokens.access_token)
        account.refresh_token_enc = encrypt_secret(settings, tokens.refresh_token)
        account.expires_at = tokens.expires_at
        account.last_error = None
        await self._scope.session.flush()

    async def _access_token(self, client: WithingsClient, account: WithingsAccount) -> str:
        settings = self._scope.settings
        now = self._scope.clock.now()
        if account.expires_at - REFRESH_MARGIN > now:
            return decrypt_secret(settings, account.access_token_enc)
        tokens = await client.refresh(decrypt_secret(settings, account.refresh_token_enc), now)
        account.access_token_enc = encrypt_secret(settings, tokens.access_token)
        account.refresh_token_enc = encrypt_secret(settings, tokens.refresh_token)
        account.expires_at = tokens.expires_at
        return tokens.access_token

    async def sync(self) -> WithingsSync:
        """Fetch new measurements and store weight and body fat in ``body`` (source ``withings``).

        Errors are returned and stored as ``last_error`` in the user's language of the moment.
        """
        account = await self._account()
        lang = await self._scope.language()
        if account is None:
            return WithingsSync(
                imported=0,
                duplicates=0,
                error=Text("Not connected to Withings.", "Nicht mit Withings verbunden.").get(lang),
            )
        try:
            client = self._client()
            access_token = await self._access_token(client, account)
            weights = await client.weights(access_token, account.last_sync_at)
        except (WithingsError, HalewiseError) as exc:
            account.last_error = _message(exc, lang)
            await self._scope.session.flush()
            return WithingsSync(imported=0, duplicates=0, error=account.last_error)
        ids = {weight.grpid for weight in weights}
        known = (
            set(
                await self._scope.session.scalars(
                    select(WithingsGroup.grpid).where(WithingsGroup.grpid.in_(ids))
                )
            )
            if ids
            else set()
        )
        new = [weight for weight in weights if weight.grpid not in known]
        imported = duplicates = 0
        if new:
            batch = await self._scope.service(BodyService).add_weights(
                [
                    WeightIn(
                        weight_kg=item.weight_kg,
                        measured_at=item.measured_at,
                        body_fat_pct=item.body_fat_pct,
                        source="withings",
                    )
                    for item in new
                ]
            )
            imported, duplicates = batch.imported, batch.duplicates
            for grpid in sorted({weight.grpid for weight in new}):
                self._scope.session.add(WithingsGroup(grpid=grpid))
        account.last_sync_at = self._scope.clock.now()
        account.last_error = None
        await self._scope.session.flush()
        return WithingsSync(imported=imported, duplicates=duplicates)

    async def disconnect(self) -> None:
        """Forget the tokens (imported weights and the list of imported groups stay)."""
        await self._scope.session.execute(delete(WithingsAccount))
        await self._scope.session.flush()
