# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``foods``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.foods.api import router
from halewise.modules.foods.models import FoodRow
from halewise.modules.foods.ports import FoodService
from halewise.modules.foods.service import FoodServiceImpl
from halewise.modules.foods.tools import TOOLS

MODULE = ModuleSpec(
    name="foods",
    layer=2,
    router=router,
    models=(FoodRow,),
    services={FoodService: FoodServiceImpl},
    tools=TOOLS,
    adapters=(
        "halewise.modules.foods.adapters.open_food_facts",
        "halewise.modules.foods.adapters.usda",
        "halewise.modules.foods.adapters.fake",
    ),
)
