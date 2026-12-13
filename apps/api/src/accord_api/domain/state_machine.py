from .errors import IllegalTransitionError
from .models import Change, ChangeState

S = ChangeState
_ALLOWED: dict[ChangeState, frozenset[ChangeState]] = {
    S.DRAFT: frozenset({S.CLARIFICATION, S.EVALUATED, S.CANCELLED}),
    S.CLARIFICATION: frozenset({S.EVALUATED, S.DRAFT, S.CANCELLED}),
    S.EVALUATED: frozenset(
        {
            S.SPECIALIST_REVIEW,
            S.AWAITING_AUTHORIZATION,
            S.AUTHORIZED,
            S.REJECTED,
            S.DRAFT,
            S.CANCELLED,
        }
    ),
    S.SPECIALIST_REVIEW: frozenset(
        {S.EVALUATED, S.CLARIFICATION, S.REJECTED, S.DRAFT, S.CANCELLED}
    ),
    S.AWAITING_AUTHORIZATION: frozenset(
        {S.AUTHORIZED, S.REJECTED, S.EXPIRED, S.DRAFT, S.CANCELLED}
    ),
    S.AUTHORIZED: frozenset({S.EXECUTING, S.EXPIRED, S.DRAFT, S.CANCELLED}),
    S.EXECUTING: frozenset({S.POSTED, S.PARTIALLY_FAILED, S.FAILED}),
    S.PARTIALLY_FAILED: frozenset({S.EXECUTING, S.POSTED}),
    S.FAILED: frozenset({S.EXECUTING, S.CANCELLED}),
    S.POSTED: frozenset({S.COMPLETED}),
    S.COMPLETED: frozenset({S.INVOICED}),
    S.INVOICED: frozenset({S.RECONCILED}),
    S.EXPIRED: frozenset({S.DRAFT}),
    S.REJECTED: frozenset(),
    S.CANCELLED: frozenset(),
    S.RECONCILED: frozenset(),
}


def requires_new_revision(state: ChangeState) -> bool:
    """Return whether moving from this state back to draft creates a revision."""
    return S.DRAFT in _ALLOWED[state]


def is_terminal(state: ChangeState) -> bool:
    return not _ALLOWED[state]


def transition(change: Change, to_state: ChangeState, *, reason: str) -> Change:
    if not isinstance(to_state, ChangeState):
        raise TypeError("to_state must be a ChangeState")
    if to_state not in _ALLOWED[change.state]:
        raise IllegalTransitionError(change.state, to_state, reason)
    updates: dict[str, object] = {"state": to_state}
    if to_state is S.DRAFT:
        updates["current_revision"] = change.current_revision + 1
        updates["selected_option_id"] = None
    return change.model_copy(update=updates)


def revise(change: Change, *, reason: str) -> Change:
    """Create a new draft revision when allowed; refuses states from executing onward."""
    if change.state is S.DRAFT:
        return change.model_copy(
            update={
                "current_revision": change.current_revision + 1,
                "selected_option_id": None,
            }
        )
    return transition(change, S.DRAFT, reason=reason)
