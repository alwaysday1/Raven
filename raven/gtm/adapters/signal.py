"""Market signal search that records source-tagged evidence for every result."""

from __future__ import annotations

import json
import re
from contextvars import ContextVar
from typing import Any

from raven.agent.tools.base import Tool
from raven.gtm.models import FETCH_RETRIEVED_WITH_SUFFIX, EvidenceRecord
from raven.gtm.service import GtmMissionService
from raven.gtm.skills import content_digest

_URL_RE = re.compile(r"https?://[^\s<>)\]}'\"]+")
_EXCERPT_LIMIT = 600
_EXCERPT_RADIUS = 250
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
        self._lent_to_turn: ContextVar[bool] = ContextVar("market_signal_search_lent", default=False)

    def authorize_turn(self):
        """Mark this tool spendable, for the calling turn's task only.

        The Agent Loop lends the tool through one registry shared with every turn
        on the loop, so an overlapping conversation is offered the name while a
        mission node runs. Without this gate that turn's call would file an
        EvidenceRecord against a mission it has nothing to do with.
        """
        return self._lent_to_turn.set(True)

    def reset_turn_authorization(self, token) -> None:
        self._lent_to_turn.reset(token)

    async def execute(self, **kwargs: Any) -> str:
        if not self._lent_to_turn.get():
            return (
                f"Error: market_signal_search was called outside its mission node turn "
                f"(mission {self.mission_id}) and recorded nothing. Use web_search instead."
            )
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
            excerpt = _excerpt_around(raw, url)
            record = self._record(url, title=query, excerpt=excerpt, retrieved_with=self.name)
            lines.append(f"[{record.id}] {url}")
        body = "\n".join(lines)
        return (
            f"Search results for {query}:\n{body}\n\n"
            f"Raw output:\n{raw[:_EXCERPT_LIMIT]}\n\n"
            "Cite the evidence id and the complete URL for every claim you draw from these results."
        )

    async def _fetch(self, url: str) -> str:
        raw = await self.fetch_tool.execute(url=url)
        text = _extract_fetched_text(raw)
        record = self._record(
            url, title=url, excerpt=text, retrieved_with=f"{self.name}{FETCH_RETRIEVED_WITH_SUFFIX}"
        )
        return (
            f"[{record.id}] {url}\n\n{text[:_EXCERPT_LIMIT]}\n\n"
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


def _extract_fetched_text(raw: str) -> str:
    try:
        payload = json.loads(raw)
    except ValueError:
        return raw
    if isinstance(payload, dict) and "text" in payload:
        return str(payload["text"])
    return raw


def _excerpt_around(raw: str, url: str) -> str:
    idx = raw.find(url)
    if idx == -1:
        return raw
    # Clip the window at the neighbouring results' URLs, not just at a fixed
    # radius: in compact search output the results sit close together, so a bare
    # radius would pull a sibling result's text into this URL's excerpt and a
    # citation would then quote text belonging to a different source.
    after = idx + len(url)
    others = [match.span() for match in _URL_RE.finditer(raw) if match.start() != idx]
    floor = max((end for _, end in others if end <= idx), default=0)
    ceiling = min((start for start, _ in others if start >= after), default=len(raw))
    start = max(floor, idx - _EXCERPT_RADIUS)
    end = min(ceiling, after + _EXCERPT_RADIUS)
    return raw[start:end].strip()


def build_signal_tools(
    service: GtmMissionService,
    mission_id: str,
    *,
    search_tool: Any | None = None,
    fetch_tool: Any | None = None,
) -> list[Tool]:
    from raven.agent.tools.web import WebFetchTool, WebSearchTool

    return [
        MarketSignalSearchTool(
            service=service,
            mission_id=mission_id,
            search_tool=search_tool or WebSearchTool(),
            fetch_tool=fetch_tool or WebFetchTool(),
        )
    ]
