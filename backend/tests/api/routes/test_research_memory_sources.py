"""Cross-workflow acceptance coverage for Project Memory provenance."""

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import HttpUrl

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
from tests.api.routes.test_research import (
    provision as provision,
)
from tests.utils.server import BackgroundServer


def test_memory_preserves_inspectable_material_and_literature_origins(
    provision: Provision, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pytest.importorskip("app.research.materials")
    fake_literature = pytest.importorskip("tests.fake_literature")
    monkeypatch.setattr(
        settings, "RESEARCH_MATERIAL_LOCAL_DIR", tmp_path, raising=False
    )
    provider = FastAPI()
    provider.include_router(fake_literature.literature_router([]))
    server = BackgroundServer(provider)
    server.start()
    try:
        monkeypatch.setattr(
            settings,
            "EUROPE_PMC_BASE_URL",
            HttpUrl(f"{server.url}/literature-provider"),
            raising=False,
        )
        with TestClient(app, base_url=settings.FRONTEND_HOST) as browser:
            enroll(browser, f"memory-{uuid4().hex}@example.com", provision)
            project = create_project(browser, "Synthetic evidence review")
            other = create_project(browser, "Unrelated evidence")
            project_path = f"{BASE}/projects/{project['id']}"
            other_path = f"{BASE}/projects/{other['id']}"
            endpoint = "# Synthetic protocol\nReview outcomes at eight weeks.\n"
            uploaded = browser.post(
                f"{project_path}/materials",
                files={"file": ("protocol.md", endpoint.encode(), "text/markdown")},
                data={
                    "request_id": str(uuid4()),
                    "kind": "protocol",
                    "synthetic_only": "true",
                },
                headers=ORIGIN,
            )
            assert uploaded.status_code == 201, uploaded.text
            material_id = uploaded.json()["id"]
            material_origin = {
                "kind": "material",
                "source_id": material_id,
                "locator": "lines:1-2",
            }
            conversation = conversation_path(project)
            objective = browser.post(
                f"{conversation}/objectives",
                json={
                    "request_id": str(uuid4()),
                    "kind": "literature_search",
                    "content": "Find supporting synthetic literature",
                    "options": {
                        "public_query": fake_literature.PUBLIC_QUERY,
                        "approved_public_query": True,
                    },
                },
                headers=ORIGIN,
            )
            assert objective.status_code == 202, objective.text
            wait_for_objective(
                browser,
                f"{conversation}/objectives/{objective.json()['id']}",
                "completed",
            )
            search = browser.get(f"{project_path}/literature/searches").json()[0]
            literature = search["sources"][0]
            literature_origin = {
                "kind": "literature",
                "source_id": literature["id"],
                "locator": "abstract",
            }
            draft = {
                "request_id": str(uuid4()),
                "kind": "decision",
                "statement": "Use an eight-week follow-up",
                "rationale": "The synthetic protocol and literature support this interval.",
                "message": {
                    "conversation_id": project["conversation_id"],
                    "message_id": search["message_id"],
                },
                "sources": [material_origin, literature_origin],
            }
            memory_path = f"{project_path}/memory"
            memory = browser.get(memory_path).json()
            assert [
                (source["source_id"], source["locators"])
                for source in memory["available_sources"]
            ] == [
                (material_id, ["lines:1-2"]),
                (literature["id"], literature["locators"]),
            ]
            forged_location = {**literature_origin, "locator": "Invented section"}
            assert (
                browser.post(
                    f"{memory_path}/proposals",
                    json={**draft, "sources": [material_origin, forged_location]},
                    headers=ORIGIN,
                ).status_code
                == 422
            )
            other_message = browser.get(conversation_path(other)).json()["messages"][0]
            for origin in draft["sources"]:
                assert (
                    browser.post(
                        f"{other_path}/memory/proposals",
                        json={
                            **draft,
                            "message": {
                                "conversation_id": other["conversation_id"],
                                "message_id": other_message["id"],
                            },
                            "sources": [origin],
                        },
                        headers=ORIGIN,
                    ).status_code
                    == 404
                )

            proposed = browser.post(
                f"{memory_path}/proposals", json=draft, headers=ORIGIN
            )
            assert proposed.status_code == 201, proposed.text
            memory = browser.get(memory_path).json()
            assert memory["confirmed"] == []
            assert memory["proposed"][0]["message"]["author"] == "assistant"
            sources = memory["proposed"][0]["sources"]
            assert sources[0]["title"] == "protocol.md"
            assert sources[0]["excerpt"] == endpoint
            assert sources[1]["access_level"] == "abstract"
            assert sources[1]["url"] == "https://europepmc.org/article/MED/32187462"

            receipt = browser.post(
                f"{memory_path}/confirmations",
                json={
                    "request_id": str(uuid4()),
                    "proposal_ids": [proposed.json()["id"]],
                    "expected_version": memory["version"],
                },
                headers=ORIGIN,
            )
            assert receipt.status_code == 201, receipt.text
            assert browser.get(memory_path).json()["confirmed"][0]["sources"] == sources
    finally:
        server.stop()
