# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``goals`` module (mounted at ``/api``)."""

from fastapi import APIRouter

from halewise.core.http import PROBLEM_RESPONSES, operation_id

router = APIRouter(tags=["goals"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES)
