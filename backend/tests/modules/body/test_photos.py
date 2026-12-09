# SPDX-License-Identifier: AGPL-3.0-only

"""Progress photos: stored in the media store, one per pose and day, "due" after seven days."""

import base64
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import delete

from halewise.core.errors import NotFoundError, ValidationFailedError
from halewise.core.runtime import Runtime, Scope
from halewise.modules.body.models import BodyPhoto
from halewise.modules.body.ports import BodyService, PhotoIn

CSRF = {"X-Halewise": "1"}
JPEG = b"\xff\xd8\xff\xe0" + b"\x01" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x02" * 16
GIF = b"GIF89a" + b"\x00" * 16


def data_url(media_type: str, data: bytes) -> str:
    return f"data:{media_type};base64,{base64.b64encode(data).decode()}"


async def test_add_list_read_and_replace_photos(scope: Scope, today: date) -> None:
    service = scope.service(BodyService)
    last_week = today - timedelta(days=7)
    back = await service.add_photo(PhotoIn(pose="back", image=data_url("image/png", PNG), day=last_week))
    front = await service.add_photo(PhotoIn(pose="front", image=data_url("image/jpeg", JPEG)))
    side = await service.add_photo(PhotoIn(pose="side", image=data_url("image/png", PNG), day=last_week))

    assert front.day == today
    assert (front.pose, front.media_type) == ("front", "image/jpeg")
    listed = await service.list_photos(last_week, today)
    assert [(photo.day, photo.pose) for photo in listed] == [
        (last_week, "side"),
        (last_week, "back"),
        (today, "front"),
    ]
    assert [photo.id for photo in await service.list_photos(today, today)] == [front.id]

    image = await service.read_photo(back.id)
    assert (image.data, image.media_type) == (PNG, "image/png")

    retaken = await service.add_photo(PhotoIn(pose="side", image=data_url("image/jpeg", JPEG), day=last_week))
    assert retaken.id != side.id
    assert [photo.id for photo in await service.list_photos(last_week, last_week)] == [retaken.id, back.id]
    with pytest.raises(NotFoundError):
        await service.read_photo(side.id)


async def test_photos_are_checked(scope: Scope, today: date) -> None:
    service = scope.service(BodyService)
    with pytest.raises(ValidationFailedError):
        await service.add_photo(
            PhotoIn(pose="front", image=data_url("image/jpeg", JPEG), day=today + timedelta(days=1))
        )
    with pytest.raises(ValidationFailedError):
        await service.add_photo(PhotoIn(pose="front", image=data_url("image/jpeg", GIF)))
    assert await service.list_photos(today, today) == []
    assert not any(scope.runtime.media.namespace("body").directory.glob("*"))
    with pytest.raises(NotFoundError):
        await service.read_photo("not-a-uuid")
    with pytest.raises(NotFoundError):
        await service.delete_photo("0198a6f0-0000-7000-8000-000000000001")


async def test_photo_is_due_after_seven_days(scope: Scope, today: date) -> None:
    service = scope.service(BodyService)
    await scope.session.execute(delete(BodyPhoto))  # rolled back at the end
    status = await service.photo_status()
    assert (status.due, status.last_day, status.days_since, status.interval_days) == (True, None, None, 7)

    await service.add_photo(
        PhotoIn(pose="front", image=data_url("image/jpeg", JPEG), day=today - timedelta(days=6))
    )
    status = await service.photo_status()
    assert (status.due, status.last_day, status.days_since) == (False, today - timedelta(days=6), 6)

    await scope.session.execute(delete(BodyPhoto))
    await service.add_photo(
        PhotoIn(pose="back", image=data_url("image/jpeg", JPEG), day=today - timedelta(days=7))
    )
    status = await service.photo_status()
    assert (status.due, status.days_since) == (True, 7)


async def test_files_are_deleted_only_after_the_commit(frozen_runtime: Runtime, today: date) -> None:
    day = today - timedelta(days=3)
    media = frozen_runtime.media.namespace("body")
    async with frozen_runtime.scope() as scope:
        first = await scope.service(BodyService).add_photo(
            PhotoIn(pose="front", image=data_url("image/jpeg", JPEG), day=day)
        )
    first_file = next(media.directory.glob("*"))

    async with frozen_runtime.scope() as scope:
        second = await scope.service(BodyService).add_photo(
            PhotoIn(pose="front", image=data_url("image/png", PNG), day=day)
        )
        assert first_file.exists()  # not committed yet
    assert not first_file.exists()

    async with frozen_runtime.scope() as scope:
        service = scope.service(BodyService)
        await service.delete_photo(second.id)
        assert len(list(media.directory.glob("*"))) == 1
    assert list(media.directory.glob("*")) == []
    async with frozen_runtime.scope() as scope:
        assert await scope.service(BodyService).list_photos(day, day) == []
        with pytest.raises(NotFoundError):
            await scope.service(BodyService).delete_photo(first.id)


async def test_photo_api(client: AsyncClient) -> None:
    created = await client.post(
        "/api/body/photos", json={"pose": "side", "image": data_url("image/jpeg", JPEG)}, headers=CSRF
    )
    assert created.status_code == 201
    photo = created.json()
    assert photo["pose"] == "side"
    assert photo["mediaType"] == "image/jpeg"

    listed = await client.get("/api/body/photos", params={"from": photo["day"], "to": photo["day"]})
    assert [item["id"] for item in listed.json()] == [photo["id"]]

    image = await client.get(f"/api/body/photos/{photo['id']}/image")
    assert image.status_code == 200
    assert image.content == JPEG
    assert image.headers["content-type"] == "image/jpeg"
    assert "immutable" in image.headers["cache-control"]

    status = await client.get("/api/body/photos/status")
    assert status.status_code == 200
    assert status.json()["lastDay"] == photo["day"]
    assert status.json()["due"] is False

    deleted = await client.delete(f"/api/body/photos/{photo['id']}", headers=CSRF)
    assert deleted.status_code == 204
    missing = await client.get(f"/api/body/photos/{photo['id']}/image")
    assert missing.status_code == 404


async def test_photo_api_rejects_bad_images(client: AsyncClient) -> None:
    wrong_pose = await client.post(
        "/api/body/photos", json={"pose": "top", "image": data_url("image/jpeg", JPEG)}, headers=CSRF
    )
    assert wrong_pose.status_code == 422
    gif = await client.post(
        "/api/body/photos", json={"pose": "front", "image": data_url("image/gif", GIF)}, headers=CSRF
    )
    assert gif.status_code == 422
    disguised = await client.post(
        "/api/body/photos", json={"pose": "front", "image": data_url("image/jpeg", GIF)}, headers=CSRF
    )
    assert disguised.status_code == 422
