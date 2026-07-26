"""Declarative artifact contracts and the deterministic validators that check them."""

from __future__ import annotations

import re
from collections.abc import Callable

from raven.gtm.models import StrictModel

REQUIRED_SECTIONS = (
    "findings",
    "evidence and assumptions",
    "recommended actions",
    "risks and uncertainty",
    "next steps",
)

_URL_RE = re.compile(r"https?://[^\s<>)\]}'\"]+")
_VERDICT_RE = re.compile(r"verdict\s*[:：]\s*(pass|improve|fail)\b")
_DAY_TABLE_ROW_RE = re.compile(r"(?im)^\|\s*d(?:ay)?\s*([1-9]|1[0-4])\s*\|")
_DAY_TABLE_HEADER_RE = re.compile(r"(?im)^\|\s*day\s*\|")
_DAY_TABLE_BARE_ROW_RE = re.compile(r"(?im)^\|\s*([1-9]|1[0-4])\s*\|")
_DAY_PROSE_RE = re.compile(r"\bday\s*([1-9]|1[0-4])\b")
_DAY_ZH_RE = re.compile(r"第\s*([1-9]|1[0-4])\s*天")
_CAMPAIGN_TERMS = (
    ("owner", "负责人"),
    ("channel", "渠道"),
    ("metric", "指标"),
    ("pr", "kol"),
    ("b2b",),
    ("seo", "geo"),
    ("cro",),
)
_ZH_VERDICTS = {
    "pass": ("结论：通过", "结论:通过"),
    "improve": ("结论：需改进", "结论:需改进"),
    "fail": ("结论：失败", "结论:失败"),
}


class ArtifactContract(StrictModel):
    kind: str
    title: str
    schema_version: str = "1"
    required_sections: list[str]
    evidence_required: bool = True
    validator_refs: list[str] = []
    acceptance_rubric: list[str] = []
    max_output_tokens: int | None = None


class ContractReport(StrictModel):
    ok: bool
    missing_sections: list[str] = []
    failed_validators: list[str] = []


def extract_review_verdict(content: str) -> str | None:
    lowered = content.lower()
    match = _VERDICT_RE.search(lowered)
    if match is not None:
        return match.group(1)
    for verdict, terms in _ZH_VERDICTS.items():
        if any(term in content for term in terms):
            return verdict
    return None


def _validate_campaign_day_table(content: str) -> bool:
    lowered = content.lower()
    days = {int(value) for value in _DAY_PROSE_RE.findall(lowered)}
    days.update(int(value) for value in _DAY_ZH_RE.findall(content))
    days.update(int(value) for value in _DAY_TABLE_ROW_RE.findall(content))
    # Bare numeric rows (e.g. "| 1 | ... |") only count as day rows when a
    # "| Day |" header is present; otherwise any small-integer table column
    # (a rank, a count, ...) would be miscounted as campaign days.
    if _DAY_TABLE_HEADER_RE.search(content):
        days.update(int(value) for value in _DAY_TABLE_BARE_ROW_RE.findall(content))
    if days != set(range(1, 15)):
        return False
    return all(any(term in lowered for term in terms) for terms in _CAMPAIGN_TERMS)


def _validate_review_verdict(content: str) -> bool:
    return extract_review_verdict(content) is not None


def _validate_source_urls(content: str) -> bool:
    return bool(_URL_RE.search(content))


VALIDATORS: dict[str, Callable[[str], bool]] = {
    "campaign_day_table": _validate_campaign_day_table,
    "review_verdict": _validate_review_verdict,
    "source_urls": _validate_source_urls,
}


def _contract(
    kind: str,
    title: str,
    *,
    validators: list[str] | None = None,
    rubric: list[str] | None = None,
    max_output_tokens: int | None = None,
) -> ArtifactContract:
    return ArtifactContract(
        kind=kind,
        title=title,
        required_sections=list(REQUIRED_SECTIONS),
        validator_refs=validators or [],
        acceptance_rubric=rubric or [],
        max_output_tokens=max_output_tokens,
    )


CONTRACTS: dict[str, ArtifactContract] = {
    "market_signal_report": _contract(
        "market_signal_report",
        "Market signal report",
        validators=["source_urls"],
        rubric=["Every factual claim carries a complete source URL or is labelled an assumption."],
    ),
    "positioning_brief": _contract(
        "positioning_brief",
        "Positioning brief",
        rubric=["Positioning is differentiated against a named alternative."],
    ),
    "strategy_review": _contract(
        "strategy_review",
        "Strategy review",
        rubric=[
            "Names the single assumption that would collapse the positioning if false.",
            "Every gap between what the evidence establishes and what the positioning asserts is called out.",
            "Recommended decisions are ranked and costed, not just listed.",
        ],
        max_output_tokens=3072,
    ),
    "campaign_plan": _contract(
        "campaign_plan",
        "Campaign execution plan",
        validators=["campaign_day_table"],
        rubric=["The 14-day table names an owner, channel, and success metric for every day."],
        max_output_tokens=4096,
    ),
    "content_plan": _contract(
        "content_plan",
        "Content and SEO plan",
        rubric=["Each content asset names its channel, audience, and measurement."],
    ),
    "launch_evaluation": _contract(
        "launch_evaluation",
        "Launch evaluation",
        validators=["review_verdict"],
        rubric=["States pass, improve, or fail against the mission objective, not artifact formatting."],
        max_output_tokens=3072,
    ),
}


_REVIEW_VALIDATOR = "review_verdict"
_LEGACY_REVIEW_KINDS = frozenset({"experiment_report", "evidence_evaluation", "reproducibility_report"})
_DETERMINISTIC_LEGACY_KINDS = frozenset({"campaign_plan"})
_STRUCTURAL_FALLBACK_KIND = "positioning_brief"


def get_contract(kind: str) -> ArtifactContract:
    try:
        return CONTRACTS[kind]
    except KeyError as exc:
        raise ValueError(f"unknown artifact contract: {kind}") from exc


def is_review_artifact_kind(kind: str | None) -> bool:
    contract = CONTRACTS.get(kind or "")
    if contract is not None:
        return _REVIEW_VALIDATOR in contract.validator_refs
    return kind in _LEGACY_REVIEW_KINDS


def contract_for_artifact_kind(kind: str | None) -> ArtifactContract:
    # Grading contract for an arbitrary recorded artifact, whose kind may predate
    # the contract registry or come from a template that never had one. A kind is
    # deliberately not looked up by name here: a same-named contract can carry
    # deterministic validators that were never part of the bar this artifact was
    # produced against, so only review kinds and the kinds listed below opt in,
    # and everything else is graded on section structure alone.
    if is_review_artifact_kind(kind):
        return CONTRACTS["launch_evaluation"]
    if kind in _DETERMINISTIC_LEGACY_KINDS:
        return CONTRACTS[kind]
    return CONTRACTS[_STRUCTURAL_FALLBACK_KIND]


_WALL_CLOCK_CAP_SECONDS = 900


def wall_clock_timeout_seconds(max_wall_clock_seconds: int) -> int:
    return min(max_wall_clock_seconds, _WALL_CLOCK_CAP_SECONDS)


def output_token_ceiling(base_output_tokens: int, contract: ArtifactContract) -> int:
    if contract.max_output_tokens is None:
        return base_output_tokens
    return max(base_output_tokens, contract.max_output_tokens)


def validate_artifact(contract: ArtifactContract, content: str) -> ContractReport:
    headings = [line.lstrip("# ").strip().lower() for line in content.splitlines() if line.lstrip().startswith("#")]
    missing = [
        section
        for section in contract.required_sections
        if not any(heading.startswith(section) for heading in headings)
    ]
    for ref in contract.validator_refs:
        if ref not in VALIDATORS:
            raise ValueError(f"unknown validator ref {ref!r} in contract {contract.kind!r}")
    failed = [ref for ref in contract.validator_refs if not VALIDATORS[ref](content)]
    return ContractReport(ok=not missing and not failed, missing_sections=missing, failed_validators=failed)


__all__ = [
    "CONTRACTS",
    "REQUIRED_SECTIONS",
    "VALIDATORS",
    "ArtifactContract",
    "ContractReport",
    "contract_for_artifact_kind",
    "extract_review_verdict",
    "get_contract",
    "is_review_artifact_kind",
    "output_token_ceiling",
    "validate_artifact",
    "wall_clock_timeout_seconds",
]
