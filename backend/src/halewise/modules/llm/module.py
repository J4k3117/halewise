# SPDX-License-Identifier: AGPL-3.0-only

"""Module spec of ``llm``."""

from halewise.core.registry import ModuleSpec
from halewise.modules.llm.api import router
from halewise.modules.llm.models import LlmEndpoint, LlmRole
from halewise.modules.llm.ports import LLM
from halewise.modules.llm.service import LLMServiceImpl
from halewise.modules.llm.tools import TOOLS

MODULE = ModuleSpec(
    name="llm",
    layer=1,
    router=router,
    models=(LlmEndpoint, LlmRole),
    services={LLM: LLMServiceImpl},
    tools=TOOLS,
    adapters=(
        "halewise.modules.llm.adapters.fake",
        "halewise.modules.llm.adapters.openai_compatible",
        "halewise.modules.llm.adapters.whisper",
    ),
)
