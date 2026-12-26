"""Public task vocabulary. Key names follow the existing JSON/Skill contract."""

from dataclasses import dataclass
from typing import Literal, TypedDict

Role = Literal["owner", "supervisor", "worker"]
ExecutionMode = Literal["agent", "owner"]
TaskState = Literal[
    "unrouted", "todo", "assigned", "running", "waiting", "paused", "review", "done"
]
TaskAction = Literal[
    "changeExecution",
    "ownerProgress",
    "route",
    "assess",
    "recover",
    "sent",
    "assign",
    "claim",
    "step",
    "milestone",
    "request",
    "clarify",
    "respond",
    "complete",
    "approve",
    "deny",
    "pause",
    "recall",
    "deliver",
    "return",
    "finalize",
    "revise",
]
Priority = Literal["urgent", "high", "medium", "low"]


class TaskError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Approval(TypedDict):
    id: str
    kind: str
    detail: str
    resume: str
    requestedAt: str


class ApprovalDecision(Approval):
    decision: Literal["approve", "deny", "complete"]
    decidedAt: str
    reason: str


class ChartPoint(TypedDict):
    label: str
    value: float


class Chart(TypedDict):
    unit: str
    period: str
    source: str
    points: list[ChartPoint]


class Delivery(TypedDict):
    work: str
    result: str
    artifact: str
    verification: str
    limits: str
    value: str
    chart: Chart | None


class Report(Delivery):
    version: int
    at: str
    summary: str
    checks: str
    followup: str
    change: str


class Assignment(TypedDict):
    agent: str
    sessionId: str
    workspace: str
    codexProjectId: str


class Task(Assignment):
    id: str
    title: str
    goal: str
    acceptance: str
    reason: str
    executionMode: ExecutionMode
    executionReason: str
    projectId: str | None
    candidates: str
    parentId: str
    sourceKey: str
    source: str
    priority: Priority
    state: TaskState
    stage: str
    next: str
    pending: Approval | None
    report: Report | None
    reportVersion: int
    createdAt: str
    updatedAt: str
    version: int
    lastAction: str
    lastDetail: str


class TaskSnapshot(Task, total=False):
    area: str
    sourceDigest: str
    ownerCompleted: bool
    recovered: bool
    observedSessionId: str
    workspaceVersion: int
    sentAt: str
    finding: str
    workerTokenId: str
    delivery: Delivery


class _EventHeader(TypedDict):
    at: str
    actor: Role
    action: str


class TaskEvent(_EventHeader, total=False):
    """Action-specific evidence. The service stamps version and assignment before saving."""

    executionMode: ExecutionMode
    executionReason: str
    userId: str
    tokenId: str
    tokenName: str
    workerTokenId: str
    version: int
    sessionId: str
    agent: str
    detail: str
    projectId: str | None
    workspace: str
    codexProjectId: str
    stage: str
    next: str
    artifact: str
    approval: Approval | ApprovalDecision
    delivery: Delivery
    previewPng: str | None
    workspaceVersion: int
    finding: str
    observedSessionId: str
    effect: str
    chart: Chart | None
    report: Report


@dataclass(frozen=True)
class TaskQuery:
    project_id: str | None = None
    session_id: str | None = None
    state: TaskState | None = None
