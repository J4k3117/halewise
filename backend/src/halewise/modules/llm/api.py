# SPDX-License-Identifier: AGPL-3.0-only

"""HTTP endpoints of the ``llm`` module (mounted at ``/api``): endpoints, role bindings, status."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from halewise.core.http import PROBLEM_RESPONSES, ScopeDep, operation_id
from halewise.modules.llm.ports import (
    LLM,
    ConnectionTest,
    Endpoint,
    EndpointIn,
    EndpointPatch,
    ModelStatus,
    Role,
    RoleBinding,
    RoleBindingIn,
)

router = APIRouter(
    prefix="/llm", tags=["llm"], generate_unique_id_function=operation_id, responses=PROBLEM_RESPONSES
)


def get_service(scope: ScopeDep) -> LLM:
    """Return the LLM facade of the request's scope."""
    return scope.service(LLM)


ServiceDep = Annotated[LLM, Depends(get_service)]


@router.get("/endpoints")
async def list_endpoints(service: ServiceDep) -> list[Endpoint]:
    """List the configured endpoints, chat and speech recognition (API keys are never returned)."""
    return await service.list_endpoints()


@router.post("/endpoints", status_code=status.HTTP_201_CREATED)
async def create_endpoint(service: ServiceDep, data: EndpointIn) -> Endpoint:
    """Add an endpoint (OpenAI-compatible such as Ollama, Whisper speech recognition, fake)."""
    return await service.create_endpoint(data)


@router.patch("/endpoints/{endpoint_id}")
async def update_endpoint(service: ServiceDep, endpoint_id: str, data: EndpointPatch) -> Endpoint:
    """Change an endpoint."""
    return await service.update_endpoint(endpoint_id, data)


@router.delete("/endpoints/{endpoint_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_endpoint(service: ServiceDep, endpoint_id: str) -> None:
    """Delete an endpoint; roles using it fall back to the default."""
    await service.delete_endpoint(endpoint_id)


@router.post("/endpoints/{endpoint_id}/test")
async def test_endpoint(service: ServiceDep, endpoint_id: str) -> ConnectionTest:
    """Send a tiny request to an endpoint and report whether it answers (``ok``, latency, error text)."""
    return await service.test_endpoint(endpoint_id)


@router.get("/roles")
async def list_roles(service: ServiceDep) -> list[RoleBinding]:
    """Which endpoint serves each role (``null``: the default; ``transcribe`` takes only whisper or fake)."""
    return await service.list_roles()


@router.put("/roles/{role}")
async def set_role(service: ServiceDep, role: Role, data: RoleBindingIn) -> RoleBinding:
    """Bind a role to an endpoint (``endpointId: null``: back to the default)."""
    return await service.set_role(role, data)


@router.get("/status/{role}")
async def model_status(service: ServiceDep, role: Role) -> ModelStatus:
    """Whether the role has a usable model right now, and which one."""
    return await service.status(role)
