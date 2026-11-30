from enum import StrEnum


class Role(StrEnum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    READER = "reader"


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Verdict(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class BathState(StrEnum):
    OPEN = "open"
    STOPPED = "stopped"


class BathScreenStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    DROPPED = "dropped"
