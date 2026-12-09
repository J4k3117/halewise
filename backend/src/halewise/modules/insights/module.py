# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``insights``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.insights.api import router
from halewise.modules.insights.ports import InsightService
from halewise.modules.insights.service import InsightServiceImpl
from halewise.modules.insights.tools import TOOLS

MODULE = ModuleSpec(
    name="insights",
    layer=5,
    router=router,
    services={InsightService: InsightServiceImpl},
    tools=TOOLS,
)
