# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``activities`` module (mounted at ``/api``)."""

from fastapi import APIRouter

from halewise.core.http import PROBLEM_RESPONSES, operation_id

router = APIRouter(tags=["activities"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES)
