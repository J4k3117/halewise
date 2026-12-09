# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``nutrition``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.nutrition.api import router
from halewise.modules.nutrition.models import BudgetRow, DiaryEntryRow, SavedMealRow
from halewise.modules.nutrition.photo import MealPhotoServiceImpl
from halewise.modules.nutrition.ports import MealPhotoService, NutritionService
from halewise.modules.nutrition.service import NutritionServiceImpl
from halewise.modules.nutrition.tools import TOOLS

MODULE = ModuleSpec(
    name="nutrition",
    layer=3,
    router=router,
    models=(DiaryEntryRow, BudgetRow, SavedMealRow),
    services={NutritionService: NutritionServiceImpl, MealPhotoService: MealPhotoServiceImpl},
    tools=TOOLS,
)
