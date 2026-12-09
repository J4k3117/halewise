# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``jobs``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.jobs.api import router
from halewise.modules.jobs.tools import TOOLS

MODULE = ModuleSpec(name="jobs", layer=1, router=router, tools=TOOLS)
