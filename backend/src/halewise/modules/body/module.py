# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``body``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.body.api import router
from halewise.modules.body.models import BodyAssessment, BodyPhoto, BodyWeight
from halewise.modules.body.ports import BodyService
from halewise.modules.body.service import BodyServiceImpl
from halewise.modules.body.tools import TOOLS

MODULE = ModuleSpec(
    name="body",
    layer=3,
    router=router,
    models=(BodyWeight, BodyPhoto, BodyAssessment),
    services={BodyService: BodyServiceImpl},
    tools=TOOLS,
)
