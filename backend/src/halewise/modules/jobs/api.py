"""HTTP endpoints of the ``jobs`` module (mounted at ``/api``)."""

from fastapi import APIRouter

from halewise.core.http import PROBLEM_RESPONSES, operation_id

router = APIRouter(tags=["jobs"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES)
