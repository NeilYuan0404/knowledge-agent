from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import HttpUrl, JsonValue

from app.core.config import settings
from app.main import app
from tests.api.routes.test_research import (
    BASE,
    ORIGIN,
    Provision,
    conversation_path,
    create_project,
    enroll,
    wait_for_objective,
)
from tests.api.routes.test_research import provision as provision
from tests.fake_literature import (
    ACCESS_QUERY,
    EMPTY_QUERY,
    LICENSED_EXCERPT,
    MALFORMED_QUERY,
    PUBLIC_QUERY,
    RATE_LIMITED_QUERY,
    UNAVAILABLE_QUERY,
    literature_router,
)
from tests.utils.server import BackgroundServer


@pytest.fixture
def literature_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[list[dict[str, str]]]:
    provider = FastAPI()
    calls: list[dict[str, str]] = []

    provider.include_router(literature_router(calls))
    server = BackgroundServer(provider)
    server.start()
    monkeypatch.setattr(
        settings, "EUROPE_PMC_BASE_URL", HttpUrl(f"{server.url}/literature-provider")
    )
    monkeypatch.setattr(settings, "LLM_BASE_URL", None)
    try:
        yield calls
    finally:
        server.stop()


def test_approved_literature_search_saves_citations_without_a_model(
    provision: Provision, literature_provider: list[dict[str, str]]
) -> None:
    email = f"literature-{uuid4().hex}@example.com"
    with TestClient(app, base_url=settings.FRONTEND_HOST) as owner:
        enroll(owner, email, provision)
        project = create_project(owner, "Literature A")
        unrelated = create_project(owner, "Literature B")
        objectives = f"{conversation_path(project)}/objectives"
        history = f"{BASE}/projects/{project['id']}/literature/searches"
        objective: dict[str, JsonValue] = {
            "request_id": str(uuid4()),
            "kind": "literature_search",
            "content": "A private formulation of the synthetic objective",
            "options": {"public_query": PUBLIC_QUERY},
        }
        assert owner.post(objectives, headers=ORIGIN, json=objective).status_code == 422
        assert literature_provider == []

        objective["options"] = {
            "public_query": PUBLIC_QUERY,
            "approved_public_query": True,
        }
        response = owner.post(objectives, headers=ORIGIN, json=objective)
        assert response.status_code == 202, response.json()
        run = response.json()
        finished = wait_for_objective(owner, f"{objectives}/{run['id']}", "completed")
        assert finished["usage"] == run["usage"]
        assert (
            owner.post(objectives, headers=ORIGIN, json=objective).json()["id"]
            == run["id"]
        )
        assert literature_provider == [
            {
                "query": PUBLIC_QUERY,
                "resultType": "core",
                "format": "json",
                "pageSize": "5",
            }
        ]

        searches = owner.get(history).json()
        assert len(searches) == 1
        result = searches[0]
        assert result["query"] == PUBLIC_QUERY
        assert result["service"] == "Europe PMC"
        assert result["searched_at"]
        assert result["objective_id"] == run["id"]
        source = result["sources"][0]
        assert source["id"]
        assert source["title"] == "A synthetic record"
        assert source["url"] == "https://europepmc.org/article/MED/32187462"
        assert source["access_level"] == "abstract"
        assert source["reuse_allowed"] is False
        assert "An indexed abstract is available." not in str(source)
        conversation = owner.get(conversation_path(project)).json()
        assert result["message_id"] == conversation["messages"][-1]["id"]
        assert result["question"] == objective["content"]
        citation_path = (
            f"{BASE}/projects/{project['id']}/literature/sources/{source['id']}"
        )
        assert owner.get(citation_path).json() == source
        assert (
            owner.get(citation_path.replace(project["id"], unrelated["id"])).status_code
            == 404
        )


def test_literature_sources_preserve_section_rights_and_skip_missing_identity(
    provision: Provision, literature_provider: list[dict[str, str]]
) -> None:
    email = f"literature-{uuid4().hex}@example.com"
    with TestClient(app, base_url=settings.FRONTEND_HOST) as owner:
        enroll(owner, email, provision)
        project = create_project(owner, "Synthetic source access")
        objectives = f"{conversation_path(project)}/objectives"
        response = owner.post(
            objectives,
            headers=ORIGIN,
            json={
                "request_id": str(uuid4()),
                "kind": "literature_search",
                "content": "Inspect evidence loci",
                "options": {
                    "public_query": ACCESS_QUERY,
                    "approved_public_query": True,
                },
            },
        )
        assert response.status_code == 202
        wait_for_objective(owner, f"{objectives}/{response.json()['id']}", "completed")
        (receipt,) = owner.get(
            f"{BASE}/projects/{project['id']}/literature/searches"
        ).json()
        assert receipt["status"] == "partial"
        assert receipt["total_hits"] == 5
        assert receipt["omitted_records"] == 1
        metadata, licensed, restricted, mismatched = receipt["sources"]
        assert metadata["access_level"] == "metadata"
        assert metadata["locators"] == ["metadata"]
        assert licensed["access_level"] == "full_text"
        assert licensed["locators"] == ["metadata", "full_text:results"]
        assert licensed["excerpt_locator"] == "full_text:results"
        assert licensed["section_title"] == "Results"
        assert licensed["reuse_allowed"] is True
        assert licensed["license"] == "https://creativecommons.org/licenses/by/4.0/"
        assert licensed["excerpt"] == LICENSED_EXCERPT
        assert restricted["access_level"] == "metadata"
        assert restricted["reuse_allowed"] is False
        assert (
            restricted["license"] == "https://creativecommons.org/licenses/by-nc/3.0/"
        )
        assert restricted["excerpt"] is None
        assert "full_text_rights_unverified" in restricted["limitations"]
        assert mismatched["access_level"] == "metadata"
        assert mismatched["excerpt"] is None
        assert "full_text_malformed" in mismatched["limitations"]
        assert [call.get("pmcid") for call in literature_provider[1:]] == [
            "PMC11481169",
            "PMC3531190",
            "PMC333",
        ]


@pytest.mark.parametrize(
    ("query", "status", "calls", "can_retry"),
    [
        (UNAVAILABLE_QUERY, "unavailable", 3, True),
        (MALFORMED_QUERY, "malformed", 1, True),
        (RATE_LIMITED_QUERY, "rate_limited", 1, False),
        (EMPTY_QUERY, "empty", 1, False),
    ],
)
def test_literature_failures_and_empty_results_leave_distinct_project_receipts(
    provision: Provision,
    literature_provider: list[dict[str, str]],
    query: str,
    status: str,
    calls: int,
    can_retry: bool,
) -> None:
    email = f"literature-{uuid4().hex}@example.com"
    with TestClient(app, base_url=settings.FRONTEND_HOST) as owner:
        enroll(owner, email, provision)
        project = create_project(owner, "Synthetic failure handling")
        objectives = f"{conversation_path(project)}/objectives"
        response = owner.post(
            objectives,
            headers=ORIGIN,
            json={
                "request_id": str(uuid4()),
                "kind": "literature_search",
                "content": "Synthetic literature objective",
                "options": {"public_query": query, "approved_public_query": True},
            },
        )
        assert response.status_code == 202
        run = response.json()
        finished = wait_for_objective(
            owner,
            f"{objectives}/{run['id']}",
            "completed" if status == "empty" else "failed",
        )
        assert finished["can_retry"] is can_retry
        assert finished["usage"] == run["usage"]
        assert len(literature_provider) == calls
        (receipt,) = owner.get(
            f"{BASE}/projects/{project['id']}/literature/searches"
        ).json()
        assert receipt["query"] == query
        assert receipt["service"] == "Europe PMC"
        assert receipt["status"] == status
        assert receipt["sources"] == []
        assert receipt["total_hits"] == (0 if status == "empty" else None)
