from __future__ import annotations

import pytest

from raven.gtm.contracts import (
    REQUIRED_SECTIONS,
    ArtifactContract,
    contract_for_artifact_kind,
    extract_review_verdict,
    get_contract,
    is_review_artifact_kind,
    output_token_ceiling,
    validate_artifact,
    wall_clock_timeout_seconds,
)

_SECTIONS = "\n\n".join(f"## {section.title()}\nBody." for section in REQUIRED_SECTIONS)


def _campaign_body() -> str:
    rows = "\n".join(f"| Day {day} | Owner | Channel | Deliverable | CTA | Metric |" for day in range(1, 15))
    return (
        "## Findings\nSignal.\n\n"
        "## Evidence and assumptions\nSource: https://example.test/a\n\n"
        "## Recommended actions\n"
        "| Day | Owner | Channel | Deliverable | CTA | Success metric |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        f"{rows}\n"
        "PR/KOL and B2B outreach, SEO/GEO, and CRO experiments.\n\n"
        "## Risks and uncertainty\nAssumption holds.\n\n"
        "## Next steps\nReview weekly."
    )


def test_complete_artifact_passes_its_contract() -> None:
    report = validate_artifact(get_contract("positioning_brief"), _SECTIONS)
    assert report.ok
    assert report.missing_sections == []
    assert report.failed_validators == []


def test_missing_section_is_reported_by_name() -> None:
    body = "## Findings\nOnly one section."
    report = validate_artifact(get_contract("positioning_brief"), body)
    assert not report.ok
    assert "next steps" in report.missing_sections


def test_campaign_plan_requires_the_full_day_table() -> None:
    assert validate_artifact(get_contract("campaign_plan"), _campaign_body()).ok
    short = _campaign_body().replace("| Day 14 | Owner | Channel | Deliverable | CTA | Metric |\n", "")
    report = validate_artifact(get_contract("campaign_plan"), short)
    assert not report.ok
    assert "campaign_day_table" in report.failed_validators


def _campaign_body_bare_numeric_rows() -> str:
    rows = "\n".join(f"| {day} | Owner | Channel | Deliverable | CTA | Metric |" for day in range(1, 15))
    return (
        "## Findings\nSignal.\n\n"
        "## Evidence and assumptions\nSource: https://example.test/a\n\n"
        "## Recommended actions\n"
        "| Day | Owner | Channel | Deliverable | CTA | Success metric |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        f"{rows}\n"
        "PR/KOL and B2B outreach, SEO/GEO, and CRO experiments.\n\n"
        "## Risks and uncertainty\nAssumption holds.\n\n"
        "## Next steps\nReview weekly."
    )


def test_campaign_plan_accepts_bare_numeric_rows_under_a_day_header() -> None:
    report = validate_artifact(get_contract("campaign_plan"), _campaign_body_bare_numeric_rows())
    assert report.ok
    assert report.failed_validators == []


def test_campaign_plan_bare_numeric_rows_require_the_day_header() -> None:
    body = _campaign_body_bare_numeric_rows().replace(
        "| Day | Owner | Channel | Deliverable | CTA | Success metric |\n", ""
    )
    report = validate_artifact(get_contract("campaign_plan"), body)
    assert not report.ok
    assert "campaign_day_table" in report.failed_validators


def test_review_artifact_requires_an_explicit_verdict() -> None:
    without = _SECTIONS
    report = validate_artifact(get_contract("launch_evaluation"), without)
    assert "review_verdict" in report.failed_validators
    with_verdict = _SECTIONS.replace("## Findings\nBody.", "## Findings\nVerdict: pass. Delivered.")
    assert validate_artifact(get_contract("launch_evaluation"), with_verdict).ok


def test_extract_review_verdict_handles_english_and_chinese() -> None:
    assert extract_review_verdict("Verdict: improve. more work") == "improve"
    assert extract_review_verdict("结论：通过") == "pass"
    assert extract_review_verdict("no verdict here") is None


def test_source_urls_validator_flags_unsourced_evidence() -> None:
    contract = ArtifactContract(
        kind="test_kind",
        title="Test",
        required_sections=list(REQUIRED_SECTIONS),
        validator_refs=["source_urls"],
    )
    assert not validate_artifact(contract, _SECTIONS).ok
    assert validate_artifact(contract, f"{_SECTIONS}\n\nSee https://example.test/x").ok


def test_unknown_contract_kind_raises() -> None:
    with pytest.raises(ValueError, match="unknown artifact contract"):
        get_contract("not_a_kind")


def test_validate_artifact_raises_on_unknown_validator_ref() -> None:
    contract = ArtifactContract(
        kind="test_kind",
        title="Test",
        required_sections=list(REQUIRED_SECTIONS),
        validator_refs=["not_a_real_validator"],
    )
    with pytest.raises(ValueError, match="not_a_real_validator"):
        validate_artifact(contract, _SECTIONS)


def test_kind_without_its_own_contract_is_graded_on_structure_alone() -> None:
    assert contract_for_artifact_kind("literature_map").kind == "positioning_brief"
    assert validate_artifact(contract_for_artifact_kind("literature_map"), _SECTIONS).ok


def test_legacy_kind_grading_does_not_adopt_a_same_named_contracts_validators() -> None:
    assert get_contract("market_signal_report").validator_refs == ["source_urls"]
    assert contract_for_artifact_kind("market_signal_report").kind == "positioning_brief"
    assert validate_artifact(contract_for_artifact_kind("market_signal_report"), _SECTIONS).ok


def test_review_kinds_are_graded_against_the_evaluation_contract() -> None:
    for kind in ("experiment_report", "evidence_evaluation", "reproducibility_report", "launch_evaluation"):
        assert is_review_artifact_kind(kind)
        assert contract_for_artifact_kind(kind).kind == "launch_evaluation"


def test_campaign_kind_keeps_its_deterministic_validator() -> None:
    assert contract_for_artifact_kind("campaign_plan").kind == "campaign_plan"
    assert not validate_artifact(contract_for_artifact_kind("campaign_plan"), _SECTIONS).ok
    assert validate_artifact(contract_for_artifact_kind("campaign_plan"), _campaign_body()).ok


def test_gates_and_unknown_kinds_are_not_review_artifacts() -> None:
    assert not is_review_artifact_kind("strategy_review")
    assert not is_review_artifact_kind("campaign_plan")
    assert not is_review_artifact_kind("not_a_kind")
    assert not is_review_artifact_kind(None)


def test_strategy_review_contract_requires_sections_without_extra_validators() -> None:
    contract = get_contract("strategy_review")
    assert contract.required_sections == list(REQUIRED_SECTIONS)
    assert contract.validator_refs == []
    assert contract.acceptance_rubric
    assert validate_artifact(contract, _SECTIONS).ok


def test_output_token_ceiling_is_the_larger_of_the_base_and_the_contract_floor() -> None:
    contract = get_contract("campaign_plan")
    assert contract.max_output_tokens == 4096
    assert output_token_ceiling(2048, contract) == 4096
    assert output_token_ceiling(8192, contract) == 8192


def test_output_token_ceiling_falls_back_to_the_base_when_the_contract_has_no_floor() -> None:
    contract = get_contract("positioning_brief")
    assert contract.max_output_tokens is None
    assert output_token_ceiling(2048, contract) == 2048


def test_wall_clock_timeout_seconds_caps_the_budget_allowance_at_900() -> None:
    assert wall_clock_timeout_seconds(1800) == 900
    assert wall_clock_timeout_seconds(300) == 300
