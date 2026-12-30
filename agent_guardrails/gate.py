"""The single path between an agent's request and a real action."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Callable

from .audit import AuditLog
from .policy import AgentPolicy


class ActionDenied(PermissionError):
    """The policy, or a reviewer, does not permit this action."""


class ApprovalRequired(Exception):
    """A write is waiting for a person. Approve it with `request_id`."""

    def __init__(self, request_id: str) -> None:
        super().__init__(f"approval required: {request_id}")
        self.request_id = request_id


@dataclass
class _Pending:
    action: str
    target: str
    execute: Callable[[], object]


class Gate:
    def __init__(
        self, policy: AgentPolicy, audit: AuditLog, approvers: set[str]
    ) -> None:
        if policy.agent_id in approvers:
            raise ValueError("an agent cannot approve its own actions")
        self.policy = policy
        self.audit = audit
        self.approvers = frozenset(approvers)
        self._pending: dict[str, _Pending] = {}

    def request(self, action: str, target: str, execute: Callable[[], object]):
        """Run a permitted read now, or hold a permitted write for approval."""
        rule = self.policy.find(action)
        if rule is None or not rule.permits(target):
            self._log("denied", action, target)
            raise ActionDenied(f"{action} on {target} is not allow-listed")
        if rule.read_only:
            return self._run(action, target, execute)
        request_id = secrets.token_hex(8)
        self._pending[request_id] = _Pending(action, target, execute)
        self._log("pending", action, target, request_id=request_id)
        raise ApprovalRequired(request_id)

    def approve(self, request_id: str, approver: str):
        """Run a held write once. An approval cannot be reused."""
        held = self._take(request_id, approver)
        self._log(
            "approved", held.action, held.target,
            request_id=request_id, approver=approver,
        )
        return self._run(held.action, held.target, held.execute, request_id)

    def reject(self, request_id: str, approver: str) -> None:
        held = self._take(request_id, approver)
        self._log(
            "rejected", held.action, held.target,
            request_id=request_id, approver=approver,
        )

    def _take(self, request_id: str, approver: str) -> _Pending:
        if approver not in self.approvers:
            raise ActionDenied(f"{approver} is not an approver")
        if request_id not in self._pending:
            raise KeyError(f"no pending request: {request_id}")
        return self._pending.pop(request_id)

    def _run(self, action, target, execute, request_id=None):
        # Logged before running, so a crash still leaves a record of the attempt.
        self._log("started", action, target, request_id=request_id)
        try:
            result = execute()
        except Exception as error:
            self._log(
                "failed", action, target,
                request_id=request_id, error=type(error).__name__,
            )
            raise
        self._log("succeeded", action, target, request_id=request_id)
        return result

    def _log(self, outcome: str, action: str, target: str, **extra) -> None:
        self.audit.record(
            agent=self.policy.agent_id,
            owner=self.policy.owner,
            environment=self.policy.environment,
            outcome=outcome,
            action=action,
            target=target,
            **{k: v for k, v in extra.items() if v is not None},
        )
