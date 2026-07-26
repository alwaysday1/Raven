"""Market signal search that records source-tagged evidence for every result."""

from __future__ import annotations

import re
from typing import Any

from raven.agent.tools.base import Tool
from raven.gtm.models import EvidenceRecord
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import content_digest

_URL_RE = re.compile(r"https?://[^\s<>)\]}'\"]+")
_EXCERPT_LIMIT = 600
_MAX_RESULTS = 8


class MarketSignalSearchTool(Tool):
    name = "market_signal_search"
    description = (
        "Search the public web for market signals and record each result as citable mission evidence. "
        "Pass fetch_url to pull the full page for a URL a previous search returned."
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to search for."},
            "fetch_url": {
                "type": "string",
                "description": "Optional URL from an earlier result to read in full.",
            },
        },
        "required": ["query"],
    }

    def __init__(
        self,
        *,
        service: GtmMissionService,
        mission_id: str,
        search_tool: Any,
        fetch_tool: Any,
    ) -> None:
        self.service = service
        self.mission_id = mission_id
        self.search_tool = search_tool
        self.fetch_tool = fetch_tool

    async def execute(self, **kwargs: Any) -> str:
        query = str(kwargs.get("query", "")).strip()
        if not query:
            return "market_signal_search requires a non-empty query."
        fetch_url = kwargs.get("fetch_url")
        if fetch_url:
            return await self._fetch(str(fetch_url))
        raw = await self.search_tool.execute(query=query)
        urls = list(dict.fromkeys(_URL_RE.findall(raw)))[:_MAX_RESULTS]
        if not urls:
            return f"No sourced results for {query}. Do not repeat this query."
        lines = []
        for url in urls:
            record = self._record(url, title=query, excerpt=raw, retrieved_with=self.name)
            lines.append(f"[{record.id}] {url}")
        body = "\n".join(lines)
        return (
            f"Search results for {query}:\n{body}\n\n"
            f"Raw output:\n{raw[:_EXCERPT_LIMIT]}\n\n"
            "Cite the evidence id and the complete URL for every claim you draw from these results."
        )

    async def _fetch(self, url: str) -> str:
        page = await self.fetch_tool.execute(url=url)
        record = self._record(url, title=url, excerpt=page, retrieved_with=f"{self.name}:fetch")
        return (
            f"[{record.id}] {url}\n\n{page[:_EXCERPT_LIMIT]}\n\n"
            "Cite the evidence id and the complete URL for every claim you draw from this page."
        )

    def _record(self, url: str, *, title: str, excerpt: str, retrieved_with: str) -> EvidenceRecord:
        trimmed = excerpt.strip()[:_EXCERPT_LIMIT]
        record = EvidenceRecord(
            source_url=url,
            title=title[:200],
            excerpt=trimmed,
            retrieved_with=retrieved_with,
            content_digest=content_digest(trimmed),
        )
        mission = self.service.record_evidence(self.mission_id, record)
        return next(item for item in mission.evidence_records if item.source_url == url)


def build_signal_tools(service: GtmMissionService, mission_id: str) -> list[Tool]:
    from raven.agent.tools.web import WebFetchTool, WebSearchTool

    return [
        MarketSignalSearchTool(
            service=service,
            mission_id=mission_id,
            search_tool=WebSearchTool(),
            fetch_tool=WebFetchTool(),
        )
    ]
