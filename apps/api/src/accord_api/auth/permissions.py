from collections.abc import Sequence
from enum import StrEnum

from ..domain.models import Role


class Permission(StrEnum):
    READ_AGREEMENTS_JOBS = "read_agreements_jobs"
    READ_CHANGES = "read_changes"
    MANAGE_CHANGE = "manage_change"
    REQUEST_REVIEW_APPROVAL = "request_review_approval"
    READ_REVIEWS = "read_reviews"
    DECIDE_REVIEW = "decide_review"
    READ_APPROVALS = "read_approvals"
    DECIDE_APPROVAL = "decide_approval"
    EXECUTE_CHANGE = "execute_change"
    RESUME_CHANGE = "resume_change"
    READ_TIMELINE = "read_timeline"
    OPS_MANAGE = "ops_manage"
    VOICE_SESSION = "voice_session"
    READ_LEDGER = "read_ledger"
    ADMIN_RESET = "admin_reset"
    # Organization setup: people (admin only); clients and jobs (admin and supervisors).
    MANAGE_PEOPLE = "manage_people"
    MANAGE_JOBS = "manage_jobs"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.WORKER: frozenset(
        {
            Permission.READ_AGREEMENTS_JOBS,
            Permission.READ_CHANGES,
            Permission.MANAGE_CHANGE,
            Permission.REQUEST_REVIEW_APPROVAL,
            Permission.EXECUTE_CHANGE,
            Permission.READ_TIMELINE,
            Permission.VOICE_SESSION,
            Permission.READ_LEDGER,
        }
    ),
    Role.CUSTOMER: frozenset(
        {
            Permission.READ_AGREEMENTS_JOBS,
            Permission.READ_APPROVALS,
            Permission.DECIDE_APPROVAL,
            Permission.VOICE_SESSION,
            Permission.READ_LEDGER,
        }
    ),
    Role.SPECIALIST: frozenset(
        {
            Permission.READ_AGREEMENTS_JOBS,
            Permission.READ_CHANGES,
            Permission.READ_REVIEWS,
            Permission.DECIDE_REVIEW,
            Permission.VOICE_SESSION,
            Permission.READ_LEDGER,
        }
    ),
    Role.APPROVER: frozenset(
        {
            Permission.READ_AGREEMENTS_JOBS,
            Permission.READ_CHANGES,
            Permission.READ_APPROVALS,
            Permission.DECIDE_APPROVAL,
            Permission.READ_TIMELINE,
            Permission.VOICE_SESSION,
            Permission.READ_LEDGER,
        }
    ),
    Role.OPS: frozenset(
        {
            Permission.READ_AGREEMENTS_JOBS,
            Permission.READ_CHANGES,
            Permission.MANAGE_CHANGE,
            Permission.REQUEST_REVIEW_APPROVAL,
            Permission.READ_REVIEWS,
            Permission.READ_APPROVALS,
            Permission.EXECUTE_CHANGE,
            Permission.RESUME_CHANGE,
            Permission.READ_TIMELINE,
            Permission.OPS_MANAGE,
            Permission.MANAGE_JOBS,
            Permission.VOICE_SESSION,
            Permission.READ_LEDGER,
        }
    ),
    Role.ADMIN: frozenset(
        {
            Permission.READ_AGREEMENTS_JOBS,
            Permission.READ_CHANGES,
            Permission.READ_REVIEWS,
            Permission.READ_APPROVALS,
            Permission.READ_TIMELINE,
            Permission.OPS_MANAGE,
            Permission.ADMIN_RESET,
            Permission.MANAGE_PEOPLE,
            Permission.MANAGE_JOBS,
            Permission.VOICE_SESSION,
            Permission.READ_LEDGER,
        }
    ),
}


def has_permission(roles: Sequence[Role], permission: Permission) -> bool:
    return any(permission in ROLE_PERMISSIONS[role] for role in roles)
