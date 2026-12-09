# SPDX-License-Identifier: AGPL-3.0-only

import base64
from pathlib import Path

import pytest

from halewise.core.errors import NotFoundError
from halewise.core.ids import fixed_id
from halewise.core.media import (
    MEDIA_DIR_NAME,
    MediaStore,
    MediaTooLargeError,
    UnsupportedMediaError,
    check_media,
    decode_data_url,
    sniff_media_type,
)
from halewise.core.runtime import Scope

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 " + b"\x00" * 8
GIF = b"GIF89a" + b"\x00" * 16


def data_url(media_type: str, data: bytes) -> str:
    return f"data:{media_type};base64,{base64.b64encode(data).decode()}"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (JPEG, "image/jpeg"),
        (PNG, "image/png"),
        (WEBP, "image/webp"),
        (GIF, None),
        (b"", None),
        (b"RIFF", None),
    ],
)
def test_sniff_media_type_reads_the_magic_bytes(data: bytes, expected: str | None) -> None:
    assert sniff_media_type(data) == expected


def test_check_media_trusts_the_bytes_not_the_declared_type() -> None:
    assert check_media(PNG) == "image/png"
    assert check_media(PNG, media_type="IMAGE/PNG") == "image/png"
    with pytest.raises(UnsupportedMediaError):
        check_media(PNG, media_type="image/jpeg")
    with pytest.raises(UnsupportedMediaError):
        check_media(GIF, media_type="image/gif")
    with pytest.raises(MediaTooLargeError):
        check_media(JPEG, max_bytes=len(JPEG) - 1)


def test_decode_data_url_returns_bytes_and_type() -> None:
    assert decode_data_url(data_url("image/webp", WEBP)) == (WEBP, "image/webp")


@pytest.mark.parametrize(
    "url",
    [
        "not a data url",
        "data:image/png,plain",
        "data:image/png;base64,!!!!",
        "data:image/png;base64,abc",  # wrong padding
        data_url("image/jpeg", PNG),  # declared type does not match the bytes
        data_url("image/gif", GIF),
    ],
)
def test_decode_data_url_rejects_invalid_input(url: str) -> None:
    with pytest.raises(UnsupportedMediaError):
        decode_data_url(url)


def test_decode_data_url_rejects_large_images_before_decoding() -> None:
    with pytest.raises(MediaTooLargeError):
        decode_data_url(data_url("image/jpeg", JPEG + b"\x00" * 100), max_bytes=50)


async def test_store_saves_reads_and_deletes_in_the_module_folder(tmp_path: Path) -> None:
    media = MediaStore(tmp_path).namespace("body")
    stored = await media.save(JPEG, media_type="image/jpeg")
    assert stored.media_type == "image/jpeg"
    assert stored.size == len(JPEG)
    assert (tmp_path / "body" / f"{stored.id}.jpg").read_bytes() == JPEG
    assert await media.read(stored.id) == (JPEG, "image/jpeg")
    assert await media.exists(stored.id)
    assert await media.delete(stored.id) is True
    assert await media.delete(stored.id) is False
    assert not await media.exists(stored.id)
    with pytest.raises(NotFoundError):
        await media.read(stored.id)
    assert list((tmp_path / "body").iterdir()) == []


async def test_store_saves_data_urls(tmp_path: Path) -> None:
    media = MediaStore(tmp_path).namespace("nutrition")
    stored = await media.save_data_url(data_url("image/png", PNG))
    assert (tmp_path / "nutrition" / f"{stored.id}.png").is_file()


async def test_store_rejects_unsupported_and_large_files(tmp_path: Path) -> None:
    media = MediaStore(tmp_path, max_bytes=len(PNG)).namespace("body")
    with pytest.raises(UnsupportedMediaError):
        await media.save(GIF)
    with pytest.raises(MediaTooLargeError):
        await media.save(PNG + b"\x00")
    assert not (tmp_path / "body").exists()


async def test_namespaces_are_separated(tmp_path: Path) -> None:
    store = MediaStore(tmp_path)
    stored = await store.namespace("body").save(PNG)
    other = store.namespace("coach")
    assert not await other.exists(stored.id)
    assert await other.delete(stored.id) is False
    with pytest.raises(NotFoundError):
        await other.read(stored.id)


@pytest.mark.parametrize("media_id", ["../body/x", "a" * 36, "", fixed_id(1).upper()])
async def test_store_ignores_ids_that_are_no_uuid(tmp_path: Path, media_id: str) -> None:
    media = MediaStore(tmp_path).namespace("body")
    assert not await media.exists(media_id)
    with pytest.raises(NotFoundError):
        await media.read(media_id)


@pytest.mark.parametrize("module", ["", "Body", "../coach", "body/x", "1body"])
def test_namespace_names_must_be_module_names(tmp_path: Path, module: str) -> None:
    with pytest.raises(ValueError, match="namespace"):
        MediaStore(tmp_path).namespace(module)


async def test_scope_media_uses_the_data_dir_and_only_enabled_modules(offline_scope: Scope) -> None:
    media = offline_scope.media("body")
    assert media.directory == offline_scope.settings.data_dir / MEDIA_DIR_NAME / "body"
    stored = await media.save(JPEG)
    assert await offline_scope.media("body").read(stored.id) == (JPEG, "image/jpeg")
    with pytest.raises(ValueError, match="enabled"):
        offline_scope.media("unknown")
