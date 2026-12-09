# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``settings``."""

from halewise.core.i18n import LanguageSource
from halewise.core.registry import ModuleSpec
from halewise.modules.settings.api import router
from halewise.modules.settings.models import SettingsValues
from halewise.modules.settings.ports import SettingsService
from halewise.modules.settings.service import SettingsServiceImpl
from halewise.modules.settings.tools import TOOLS

MODULE = ModuleSpec(
    name="settings",
    layer=1,
    router=router,
    models=(SettingsValues,),
    services={SettingsService: SettingsServiceImpl, LanguageSource: SettingsServiceImpl},
    tools=TOOLS,
)
