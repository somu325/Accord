"""YAML loader for scenario files under apps/api/scenarios/."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from .models import ScenarioSpec


def default_scenarios_dir() -> Path:
    # apps/api/src/accord_api/scenarios/loader.py -> apps/api/scenarios
    return Path(__file__).resolve().parents[3] / "scenarios"


def load_scenarios(scenarios_dir: Path | None = None) -> list[ScenarioSpec]:
    root = scenarios_dir or default_scenarios_dir()
    if not root.exists():
        raise FileNotFoundError(f"Scenarios directory not found: {root}")

    specs: list[ScenarioSpec] = []
    seen_ids: set[str] = set()
    for path in sorted(root.glob("*.yaml")):
        raw: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
        if raw is None:
            continue
        entries = raw["scenarios"] if isinstance(raw, dict) and "scenarios" in raw else raw
        if not isinstance(entries, list):
            raise ValueError(f"Expected list or 'scenarios:' mapping in {path}")
        for item in entries:
            spec = ScenarioSpec.model_validate(item)
            if spec.id in seen_ids:
                raise ValueError(f"Duplicate scenario id '{spec.id}' in {path}")
            seen_ids.add(spec.id)
            specs.append(spec)
    return specs
