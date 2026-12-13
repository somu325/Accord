from .models import ChangeState


class IllegalTransitionError(ValueError):
    """Raised when a change cannot move to the requested state."""

    def __init__(self, from_state: ChangeState, to_state: ChangeState, reason: str) -> None:
        self.from_state = from_state
        self.to_state = to_state
        self.reason = reason
        super().__init__(f"Cannot move change from {from_state} to {to_state}: {reason}")
