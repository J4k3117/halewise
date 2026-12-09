# SPDX-License-Identifier: AGPL-3.0-only

"""Static checks of ``deploy/docker-compose.yml``: optional services stay optional and internal."""

from pathlib import Path
from typing import Any

import pytest

from halewise.modules.llm.adapters.whisper import DEFAULT_MODEL

yaml = pytest.importorskip("yaml")

COMPOSE_FILE = Path(__file__).resolve().parents[2] / "deploy" / "docker-compose.yml"
OPTIONAL = {"ollama": "ollama", "whisper": "whisper", "whisper-model": "whisper"}
"""Optional service -> the profile that starts it."""


@pytest.fixture(scope="module")
def services() -> dict[str, Any]:
    compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
    return compose["services"]


@pytest.mark.parametrize(("name", "profile"), sorted(OPTIONAL.items()))
def test_optional_service_needs_its_profile_and_publishes_no_port(
    services: dict[str, Any], name: str, profile: str
) -> None:
    service = services[name]
    assert service["profiles"] == [profile]
    assert "ports" not in service
    image = service["image"]
    assert ":" in image
    assert not image.endswith(":latest")


def test_core_services_do_not_depend_on_optional_ones(services: dict[str, Any]) -> None:
    for name in ("db", "app"):
        assert not set(services[name].get("depends_on") or {}) & set(OPTIONAL)
        assert "profiles" not in services[name]


def test_whisper_keeps_models_in_a_volume_and_fetches_the_app_default(services: dict[str, Any]) -> None:
    whisper = services["whisper"]
    assert "whisper:/home/ubuntu/.cache/huggingface/hub" in whisper["volumes"]
    assert whisper["healthcheck"]["test"][-1].endswith("/health")
    fetch = services["whisper-model"]
    assert fetch["image"] == whisper["image"]
    assert fetch["depends_on"] == {"whisper": {"condition": "service_healthy"}}
    # the model the app asks for: same variable as [modules.llm] whisper_model, same default
    assert fetch["command"][-1].endswith(
        f"/v1/models/${{HALEWISE_MODULES__LLM__WHISPER_MODEL:-{DEFAULT_MODEL}}}"
    )


def test_ollama_keeps_models_in_a_volume_and_has_a_health_check(services: dict[str, Any]) -> None:
    ollama = services["ollama"]
    assert "ollama:/root/.ollama" in ollama["volumes"]
    assert ollama["healthcheck"]["test"] == ["CMD", "ollama", "list"]
    assert "OLLAMA_CONTEXT_LENGTH" in ollama["environment"]


def test_app_reaches_services_on_the_docker_host(services: dict[str, Any]) -> None:
    # Ollama outside Docker or an SSH tunnel on the host: base URL http://host.docker.internal:11434/v1
    assert "host.docker.internal:host-gateway" in services["app"]["extra_hosts"]
