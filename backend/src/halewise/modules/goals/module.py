# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``goals``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.goals.api import router
from halewise.modules.goals.tools import TOOLS

MODULE = ModuleSpec(name="goals", layer=4, router=router, tools=TOOLS)
