import enum


class Perm(enum.StrEnum):
    """Permission codes seeded into the ``permission`` table."""

    FAMILY_MANAGE = "family:manage"
    MEMBER_MANAGE = "member:manage"
    INVITE_PARENT = "invite:parent"
    INVITE_CHILD = "invite:child"
    CHILD_MANAGE = "child:manage"
    WEEK_EDIT = "week:edit"
    WEEK_APPROVE = "week:approve"
    REVIEW_VERDICT = "review:verdict"
    CONTENT_MANAGE = "content:manage"
    PROGRESS_VIEW = "progress:view"
    ASSIGNMENT_VIEW_OWN = "assignment:view_own"
    SUBMISSION_CREATE_OWN = "submission:create_own"


class Role(enum.StrEnum):
    """Primary role codes seeded into the ``role`` table."""

    OWNER = "owner"
    PARENT = "parent"
    CHILD = "child"
