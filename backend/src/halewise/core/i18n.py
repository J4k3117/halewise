# SPDX-License-Identifier: AGPL-3.0-only

"""Texts the backend writes in the user's language (English or German).

Everything the backend produces for the user - tool summaries, prompts, error details, fixed texts - exists in
both languages. The language comes from the ``settings`` module (``SettingsService.language()``); a unit of work
resolves it once with :meth:`halewise.core.runtime.Scope.language`::

    lang = await scope.language()
    summary = tr(lang, "Weight logged", "Gewicht eingetragen")

Errors take a :class:`Text` as detail; the problem+json handler picks the language::

    raise NotFoundError(Text("This exercise does not exist.", "Diese Übung gibt es nicht."))
"""

from dataclasses import dataclass
from typing import Final, Literal, Protocol

type Language = Literal["en", "de"]
"""A supported language (ISO 639-1)."""

LANGUAGES: Final[tuple[Language, ...]] = ("en", "de")
"""All supported languages, the default first."""

DEFAULT_LANGUAGE: Final[Language] = "en"
"""Language used while the user has not chosen one (and whenever it cannot be read)."""


@dataclass(frozen=True, slots=True)
class Text:
    """One text in every supported language.

    Attributes:
        en: English text (also used for logs and ``str()``).
        de: German text.
    """

    en: str
    de: str

    def get(self, language: Language) -> str:
        """Return the text in ``language``."""
        return self.de if language == "de" else self.en

    def __str__(self) -> str:
        return self.en


def tr(language: Language, en: str, de: str) -> str:
    """Return ``de`` for German, else ``en`` (inline variant of :class:`Text`)."""
    return de if language == "de" else en


def decimal(value: float, language: Language, digits: int = 1) -> str:
    """Format a number with ``digits`` decimals and the language's decimal separator (``82.4`` / ``82,4``)."""
    text = f"{value:.{digits}f}"
    return text.replace(".", ",") if language == "de" else text


def plural(count: int, one: str, many: str) -> str:
    """Return ``one`` for a count of 1, else ``many`` (both already in the right language)."""
    return one if count == 1 else many


def as_language(value: object) -> Language:
    """Return ``value`` if it is a supported language, else :data:`DEFAULT_LANGUAGE`."""
    return "de" if value == "de" else DEFAULT_LANGUAGE


class LanguageSource(Protocol):
    """Service port that knows the user's language (provided by the ``settings`` module)."""

    async def language(self) -> Language:
        """Return the user's language."""
        ...
