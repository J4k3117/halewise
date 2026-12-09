# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``settings`` module (mounted at ``/api``)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.modules.settings.ports import SettingsService, UserSettings, UserSettingsPatch

router = APIRouter(
    prefix="/settings",
    tags=["settings"],
    generate_unique_id_function=operation_id,
    responses=PROBLEM_RESPONSES,
)


def get_service(scope: ScopeDep) -> SettingsService:
    """Return the settings service of the request's scope."""
    return scope.service(SettingsService)


ServiceDep = Annotated[SettingsService, Depends(get_service)]


@router.get("")
async def get_settings(service: ServiceDep) -> UserSettings:
    """The user settings (``language: null`` until a language was chosen)."""
    return await service.get()


@router.patch("")
async def update_settings(service: ServiceDep, data: UserSettingsPatch) -> UserSettings:
    """Change the user settings; omitted fields stay as they are."""
    return await service.update(data)
