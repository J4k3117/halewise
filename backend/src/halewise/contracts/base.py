# SPDX-License-Identifier: AGPL-3.0-only

"""Base model for all contract DTOs."""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ContractModel(BaseModel):
    """Base class for every DTO that crosses a module, process or network boundary.

    Conventions (see ``docs/architecture/index.md``):

    * JSON uses camelCase (``alias_generator=to_camel``); Python code uses snake_case.
    * Both spellings are accepted on input (``populate_by_name=True``).
    * Serialization uses the camelCase aliases by default (``serialize_by_alias=True``).
    * Unknown fields are rejected (``extra="forbid"``); contracts only grow additively, so old data
      stays valid while typos are caught early.
    * Attribute docstrings become field descriptions in JSON Schema / OpenAPI.
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        serialize_by_alias=True,
        extra="forbid",
        use_attribute_docstrings=True,
    )
