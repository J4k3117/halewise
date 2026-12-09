# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``activities``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.activities.api import router
from halewise.modules.activities.tools import TOOLS

MODULE = ModuleSpec(name="activities", layer=3, router=router, tools=TOOLS)
