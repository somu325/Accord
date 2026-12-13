"""P9-T2: Scenario harness integration tests (CP-9.2 through CP-9.6)."""

from __future__ import annotations

from pathlib import Path

from accord_api.scenarios import load_scenarios, run_scenarios, write_report


def test_scenario_suite_covers_required_languages_noise_and_exceptions() -> None:
    specs = load_scenarios()
    assert len(specs) >= 30, f"Expected >= 30 scenarios (CP-9.6), found {len(specs)}"

    languages = {s.language for s in specs}
    assert {"en-IN", "hi-IN", "te-IN", "hi-en-IN", "te-en-IN"}.issubset(languages)

    noises = {s.noise for s in specs}
    assert {"quiet", "shop_floor", "plant_room", "street"}.issubset(noises)

    categories = {s.category for s in specs}
    assert {
        "happy_path",
        "multilingual",
        "corrections",
        "interruptions",
        "governance",
        "execution_faults",
        "reconciliation",
        "security",
    }.issubset(categories)


def test_scenario_suite_runs_cleanly_and_writes_report(tmp_path: Path) -> None:
    specs = load_scenarios()
    report = run_scenarios(specs, mode="fake")
    md_path, json_path = write_report(report, tmp_path)

    assert md_path.exists()
    assert json_path.exists()

    failures = [f"{r.id}: {r.failure_reason}" for r in report.results if not r.passed]
    assert report.summary.failed == 0, "Scenario failures:\n" + "\n".join(failures)
    assert report.summary.passed == len(specs)
    assert report.summary.slot_matches == report.summary.slot_total
    assert report.summary.by_outcome.get("completed", 0) >= 1
    assert report.summary.escalations_total >= 1
