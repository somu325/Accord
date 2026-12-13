from datetime import UTC, datetime, timedelta, timezone
from itertools import product

import pytest
from pydantic import ValidationError

from accord_api.domain.errors import IllegalTransitionError
from accord_api.domain.models import Change, ChangeState
from accord_api.domain.state_machine import is_terminal, requires_new_revision, transition

ALLOWED = {
    "draft": "clarification evaluated cancelled",
    "clarification": "evaluated draft cancelled",
    "evaluated": "specialist_review awaiting_authorization authorized rejected draft cancelled",
    "specialist_review": "evaluated clarification rejected draft cancelled",
    "awaiting_authorization": "authorized rejected expired draft cancelled",
    "authorized": "executing expired draft cancelled",
    "executing": "posted partially_failed failed",
    "partially_failed": "executing posted",
    "failed": "executing cancelled",
    "posted": "completed",
    "completed": "invoiced",
    "invoiced": "reconciled",
    "expired": "draft",
    "rejected": "",
    "cancelled": "",
    "reconciled": "",
}


def make_change(state: ChangeState) -> Change:
    return Change(
        change_id="chg_test",
        tenant_id="t_acme",
        agreement_id="AGR-001",
        agreement_version=2,
        job_id="job_test",
        state=state,
        current_revision=2,
        selected_option_id="opt_test",
        created_by="u_worker_ravi",
        created_at=datetime(2026, 12, 7, 10, tzinfo=timezone(timedelta(hours=5, minutes=30))),
        version=4,
    )


@pytest.mark.parametrize(("from_state", "to_state"), list(product(ChangeState, repeat=2)))
def test_every_state_pair(from_state: ChangeState, to_state: ChangeState) -> None:
    original = make_change(from_state)
    if to_state not in ALLOWED[from_state].split():
        with pytest.raises(IllegalTransitionError) as error:
            transition(original, to_state, reason="test transition")
        assert error.value.from_state is from_state
        assert error.value.to_state is to_state
        return

    changed = transition(original, to_state, reason="test transition")
    assert changed.state is to_state
    assert changed.version == original.version
    assert original.state is from_state
    assert original.current_revision == 2
    if to_state is ChangeState.DRAFT:
        assert changed.current_revision == 3
        assert changed.selected_option_id is None
    else:
        assert changed.current_revision == 2
        assert changed.selected_option_id == original.selected_option_id


@pytest.mark.parametrize("state", list(ChangeState))
def test_state_helpers(state: ChangeState) -> None:
    assert is_terminal(state) == (state.value in {"rejected", "cancelled", "reconciled"})
    assert requires_new_revision(state) == ("draft" in ALLOWED[state].split())


def test_change_is_strict_and_normalizes_timestamps() -> None:
    change = make_change(ChangeState.DRAFT)
    assert change.created_at == datetime(2026, 12, 7, 4, 30, tzinfo=UTC)
    assert change.created_at.tzinfo is UTC
    assert Change.model_validate_json(change.model_dump_json()) == change
    with pytest.raises(ValidationError):
        Change.model_validate({**change.model_dump(), "version": "4"})
    with pytest.raises(ValidationError):
        Change.model_validate({**change.model_dump(), "created_at": datetime(2026, 12, 7)})
    with pytest.raises(ValidationError):
        Change.model_validate({**change.model_dump(), "unknown": "field"})
