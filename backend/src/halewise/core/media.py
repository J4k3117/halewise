# SPDX-License-Identifier: AGPL-3.0-only

"""Media store: images of the modules as files under ``<data_dir>/media/<module>/<id>.<ext>``.

Modules reach their own namespace through the scope and never see the files of another module::

    media = scope.media("body")
    stored = await media.save(data)  # StoredMedia(id=..., media_type="image/jpeg", size=...)
    data, media_type = await media.read(stored.id)
    await media.delete(stored.id)

Only JPEG, PNG and WebP are accepted, checked by their magic bytes (a declared MIME type alone is not trusted),
and every file is limited to :data:`MAX_MEDIA_BYTES`. Files are not part of the database transaction: save a file
before storing its ID, and delete it after the commit (``scope.on_commit``), so a rollback never leaves a row
without its file. The directory belongs into the backup (``/data`` in Docker).
"""

import asyncio
import base64
import binascii
import re
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Final

from halewise.contracts.errors import ErrorCode
from halewise.core.errors import HalewiseError, NotFoundError, ValidationFailedError
from halewise.core.i18n import Text
from halewise.core.ids import is_uuid, new_id

MAX_MEDIA_BYTES: Final = 8 * 1024 * 1024
"""Largest file the store accepts (8 MiB)."""

MEDIA_EXTENSIONS: Final[dict[str, str]] = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
"""Accepted media types and their file extensions."""

MEDIA_DIR_NAME: Final = "media"
"""Name of the store's directory below ``Settings.data_dir``."""

_NAMESPACE = re.compile(r"^[a-z][a-z0-9_]*$")
_DATA_URL = re.compile(r"^data:(?P<type>[a-z]+/[a-z0-9.+-]+);base64,(?P<data>[A-Za-z0-9+/]*={0,2})$")
_INVALID_DATA_URL: Final = Text("The image is no valid data URL.", "Das Bild ist keine gültige Data-URL.")
_MISSING_IMAGE: Final = Text("This image does not exist (any more).", "Das Bild gibt es nicht (mehr).")


def _too_large(max_bytes: int) -> Text:
    limit = max_bytes // (1024 * 1024)
    return Text(
        f"The image is too large (at most {limit} MB).", f"Das Bild ist zu groß (höchstens {limit} MB)."
    )


class UnsupportedMediaError(ValidationFailedError):
    """The bytes are no JPEG, PNG or WebP image, or do not match the declared type."""

    code = "unsupported_media"
    title = "Unsupported media"


class MediaTooLargeError(HalewiseError):
    """The file is larger than the store accepts."""

    status = HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    code = ErrorCode.PAYLOAD_TOO_LARGE
    title = "Payload too large"


@dataclass(frozen=True, slots=True)
class StoredMedia:
    """A file in the media store.

    Attributes:
        id: UUID of the file (store it in the module's table).
        media_type: ``image/jpeg``, ``image/png`` or ``image/webp``.
        size: Size in bytes.
    """

    id: str
    media_type: str
    size: int


def sniff_media_type(data: bytes) -> str | None:
    """Return the media type of ``data`` from its magic bytes (only JPEG, PNG and WebP), else ``None``."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def check_media(data: bytes, *, media_type: str | None = None, max_bytes: int = MAX_MEDIA_BYTES) -> str:
    """Validate an image and return its media type.

    Args:
        data: File content.
        media_type: Declared type (e.g. from an upload); must match the magic bytes if given.
        max_bytes: Size limit.

    Returns:
        The media type detected from the magic bytes.

    Raises:
        MediaTooLargeError: If ``data`` is larger than ``max_bytes``.
        UnsupportedMediaError: If ``data`` is empty, no JPEG/PNG/WebP, or does not match ``media_type``.
    """
    if len(data) > max_bytes:
        raise MediaTooLargeError(_too_large(max_bytes))
    detected = sniff_media_type(data)
    if detected is None:
        raise UnsupportedMediaError(
            Text(
                "Only JPEG, PNG and WebP images are allowed.", "Nur JPEG-, PNG- und WebP-Bilder sind erlaubt."
            )
        )
    if media_type is not None and media_type.lower() != detected:
        raise UnsupportedMediaError(
            Text(
                "The file type does not match the image content.",
                "Der Dateityp passt nicht zum Inhalt des Bildes.",
            )
        )
    return detected


def decode_data_url(url: str, *, max_bytes: int = MAX_MEDIA_BYTES) -> tuple[bytes, str]:
    """Turn an image data URL (``data:image/jpeg;base64,…``, as in ``TurnRequest.image``) into bytes and type.

    Args:
        url: The data URL.
        max_bytes: Size limit of the decoded image.

    Returns:
        The decoded bytes and their media type (detected from the magic bytes).

    Raises:
        UnsupportedMediaError: If ``url`` is no base64 data URL or no JPEG/PNG/WebP matching its declared type.
        MediaTooLargeError: If the decoded image is larger than ``max_bytes``.
    """
    match = _DATA_URL.match(url)
    if match is None:
        raise UnsupportedMediaError(_INVALID_DATA_URL)
    encoded = match["data"]
    # base64 grows by 4/3; reject oversized input before decoding it.
    if len(encoded) // 4 * 3 > max_bytes + 2:
        raise MediaTooLargeError(_too_large(max_bytes))
    try:
        data = base64.b64decode(encoded, validate=True)
    except binascii.Error as exc:
        raise UnsupportedMediaError(_INVALID_DATA_URL) from exc
    return data, check_media(data, media_type=match["type"], max_bytes=max_bytes)


class ModuleMedia:
    """The media namespace of one module (``<root>/<module>/``).

    Args:
        root: Directory of the whole store.
        module: Module name (namespace).
        max_bytes: Size limit per file.

    Raises:
        ValueError: If ``module`` is no valid module name.
    """

    def __init__(self, root: Path, module: str, *, max_bytes: int = MAX_MEDIA_BYTES) -> None:
        if not _NAMESPACE.match(module):
            raise ValueError(f"invalid media namespace {module!r}")
        self.module = module
        self.directory = root / module
        self.max_bytes = max_bytes

    def _path(self, media_id: str, media_type: str) -> Path:
        return self.directory / f"{media_id}.{MEDIA_EXTENSIONS[media_type]}"

    def _find(self, media_id: str) -> tuple[Path, str] | None:
        if not is_uuid(media_id):
            return None
        for media_type in MEDIA_EXTENSIONS:
            path = self._path(media_id, media_type)
            if path.is_file():
                return path, media_type
        return None

    async def save(self, data: bytes, *, media_type: str | None = None) -> StoredMedia:
        """Store an image under a new ID.

        Args:
            data: File content.
            media_type: Declared type; must match the magic bytes if given.

        Returns:
            The stored file.

        Raises:
            MediaTooLargeError: If the file exceeds the size limit.
            UnsupportedMediaError: If the file is no JPEG/PNG/WebP or does not match ``media_type``.
        """
        detected = check_media(data, media_type=media_type, max_bytes=self.max_bytes)
        stored = StoredMedia(id=new_id(), media_type=detected, size=len(data))
        await asyncio.to_thread(self._write, self._path(stored.id, detected), data)
        return stored

    def _write(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.tmp")
        temporary.write_bytes(data)
        temporary.replace(path)

    async def save_data_url(self, url: str) -> StoredMedia:
        """Store the image of a data URL (see :func:`decode_data_url`) under a new ID."""
        data, media_type = decode_data_url(url, max_bytes=self.max_bytes)
        return await self.save(data, media_type=media_type)

    async def read(self, media_id: str) -> tuple[bytes, str]:
        """Return the content and media type of a stored file.

        Raises:
            NotFoundError: If this namespace has no file with that ID.
        """
        found = await asyncio.to_thread(self._find, media_id)
        if found is None:
            raise NotFoundError(_MISSING_IMAGE)
        path, media_type = found
        try:
            data = await asyncio.to_thread(path.read_bytes)
        except FileNotFoundError as exc:
            raise NotFoundError(_MISSING_IMAGE) from exc
        return data, media_type

    async def exists(self, media_id: str) -> bool:
        """Return whether this namespace has a file with that ID."""
        return await asyncio.to_thread(self._find, media_id) is not None

    async def delete(self, media_id: str) -> bool:
        """Delete a stored file; returns whether it existed (deleting twice is fine)."""
        return await asyncio.to_thread(self._delete, media_id)

    def _delete(self, media_id: str) -> bool:
        found = self._find(media_id)
        if found is None:
            return False
        found[0].unlink(missing_ok=True)
        return True


class MediaStore:
    """All media files of an installation (``<data_dir>/media``), split into one namespace per module.

    Args:
        root: Directory of the store.
        max_bytes: Size limit per file.
    """

    def __init__(self, root: Path, *, max_bytes: int = MAX_MEDIA_BYTES) -> None:
        self.root = root
        self.max_bytes = max_bytes

    def namespace(self, module: str) -> ModuleMedia:
        """Return the namespace of ``module``.

        Raises:
            ValueError: If ``module`` is no valid module name.
        """
        return ModuleMedia(self.root, module, max_bytes=self.max_bytes)
