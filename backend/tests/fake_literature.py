"""Deterministic Europe PMC responses for the Research workflow tests."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

PUBLIC_QUERY = 'SRC:MED AND "synthetic outcomes"'
ACCESS_QUERY = "TITLE_ABS:synthetic-access-fixture"
UNAVAILABLE_QUERY = "TITLE_ABS:synthetic-unavailable-fixture"
RATE_LIMITED_QUERY = "TITLE_ABS:synthetic-rate-limited-fixture"
MALFORMED_QUERY = "TITLE_ABS:synthetic-malformed-fixture"
EMPTY_QUERY = "TITLE_ABS:synthetic-empty-fixture"
LICENSED_EXCERPT = "The synthetic study recorded its primary outcome at week twelve."


def literature_router(calls: list[dict[str, str]] | None = None) -> APIRouter:
    router = APIRouter(prefix="/literature-provider")

    @router.get("/search")
    def search(request: Request, query: str) -> Response:
        if calls is not None:
            calls.append(dict(request.query_params))
        match query:
            case 'SRC:MED AND "synthetic outcomes"':
                records = [
                    {
                        "source": "MED",
                        "id": "32187462",
                        "title": "A <i>synthetic</i> record",
                        "authorString": "Example A",
                        "pubYear": "2020",
                        "doi": "10.1000/synthetic",
                        "abstractText": "<p>An indexed abstract is available.</p>",
                        "isOpenAccess": "N",
                    }
                ]
            case "TITLE_ABS:synthetic-access-fixture":
                records = [
                    {
                        "source": "MED",
                        "id": "100001",
                        "title": "Synthetic metadata title",
                        "fullTextUrlList": {
                            "fullTextUrl": [{"url": "https://unused.invalid"}]
                        },
                    },
                    {
                        "source": "PMC",
                        "id": "PMC11481169",
                        "title": "Synthetic licensed body",
                        "isOpenAccess": "Y",
                    },
                    {
                        "source": "PMC",
                        "id": "PMC3531190",
                        "title": "Synthetic restricted body",
                        "isOpenAccess": "Y",
                    },
                    {
                        "source": "PMC",
                        "id": "PMC333",
                        "title": "Synthetic mismatched body",
                        "isOpenAccess": "Y",
                    },
                    {"source": "MED", "title": "Invented citation without identifier"},
                ]
            case "TITLE_ABS:synthetic-empty-fixture":
                records = []
            case "TITLE_ABS:synthetic-unavailable-fixture":
                return Response(status_code=503)
            case "TITLE_ABS:synthetic-rate-limited-fixture":
                return Response(status_code=429, headers={"Retry-After": "120"})
            case "TITLE_ABS:synthetic-malformed-fixture":
                return JSONResponse({"hitCount": 1, "resultList": {"result": "bad"}})
            case _:
                return Response(status_code=400)
        return JSONResponse(
            {"hitCount": len(records), "resultList": {"result": records}}
        )

    @router.get("/{pmcid}/fullTextXML")
    def full_text(pmcid: str) -> Response:
        if calls is not None:
            calls.append({"pmcid": pmcid})
        match pmcid:
            case "PMC11481169":
                permission = "This article is licensed under a Creative Commons Attribution 4.0 International License."
                paragraph = LICENSED_EXCERPT
                target = "11481169"
            case "PMC3531190":
                permission = '<ext-link xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="https://creativecommons.org/licenses/by-nc/3.0/">CC BY-NC 3.0</ext-link>'
                paragraph = "Restricted text must never be copied into a Project."
                target = "3531190"
            case "PMC333":
                permission = "Creative Commons Attribution 4.0 International License."
                paragraph = "Text belonging to a different article."
                target = "334"
            case _:
                return Response(status_code=404)
        xml = f"""<?xml version="1.0"?>
        <!DOCTYPE article PUBLIC "-//NLM//DTD JATS" "JATS-archivearticle1.dtd">
        <article>
          <front><article-meta>
            <article-id pub-id-type="pmc">{target}</article-id>
            <permissions><license><license-p>{permission}</license-p></license></permissions>
          </article-meta></front>
          <body><sec id="results"><title>Results</title><p>{paragraph}</p></sec></body>
        </article>"""
        return Response(xml, media_type="application/xml")

    return router
