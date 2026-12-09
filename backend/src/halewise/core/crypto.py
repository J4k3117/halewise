# SPDX-License-Identifier: AGPL-3.0-only

"""Encryption of stored secrets (Fernet with ``HALEWISE_SECRET_KEY``): LLM API keys, OAuth tokens of integrations.

Every module encrypts with the same key from the core settings, so tokens stay interchangeable.
"""

from cryptography.fernet import Fernet, InvalidToken

from halewise.core.config import Settings
from halewise.core.errors import UnavailableError
from halewise.core.i18n import Text


def _fernet(settings: Settings) -> Fernet:
    key = settings.secret_key
    if key is None or not key.get_secret_value():
        raise UnavailableError(
            Text(
                "Credentials can only be stored with HALEWISE_SECRET_KEY (a Fernet key, see the docs).",
                "Zugangsdaten können nur mit HALEWISE_SECRET_KEY gespeichert werden (Fernet-Schlüssel, siehe Doku).",
            )
        )
    try:
        return Fernet(key.get_secret_value().encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise UnavailableError(
            Text(
                "HALEWISE_SECRET_KEY is no valid Fernet key.",
                "HALEWISE_SECRET_KEY ist kein gültiger Fernet-Schlüssel.",
            )
        ) from exc


def encrypt_secret(settings: Settings, plaintext: str) -> str:
    """Encrypt ``plaintext`` with the configured key.

    Raises:
        UnavailableError: If ``HALEWISE_SECRET_KEY`` is missing or invalid.
    """
    return _fernet(settings).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(settings: Settings, token: str) -> str:
    """Decrypt a token produced by :func:`encrypt_secret`.

    Raises:
        UnavailableError: If the key is missing, invalid or not the one the token was encrypted with.
    """
    try:
        return _fernet(settings).decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError) as exc:
        raise UnavailableError(
            Text(
                "Stored credentials cannot be decrypted (HALEWISE_SECRET_KEY changed?). "
                "Please enter them again or reconnect.",
                "Gespeicherte Zugangsdaten lassen sich nicht entschlüsseln (HALEWISE_SECRET_KEY geändert?). "
                "Bitte neu eintragen bzw. neu verbinden.",
            )
        ) from exc
