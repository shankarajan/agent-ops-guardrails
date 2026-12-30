"""Run with: python -m examples.restart_service"""

import tempfile
from pathlib import Path

from agent_guardrails import (
    Action, ActionDenied, AgentPolicy, ApprovalRequired, AuditLog, Gate,
)

policy = AgentPolicy(
    agent_id="ops-agent",
    owner="platform-team@example.com",
    environment="test",
    actions=(
        Action("get_status", read_only=True, allowed_targets=("web-01",)),
        Action("restart_service", allowed_targets=("web-01",)),
    ),
)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        audit = AuditLog(Path(folder) / "audit.jsonl")
        gate = Gate(policy, audit, approvers={"alex@example.com"})

        print("read:", gate.request("get_status", "web-01", lambda: "degraded"))

        try:
            gate.request("restart_service", "web-01", lambda: "restarted")
        except ApprovalRequired as held:
            print("write held for approval")
            print("write:", gate.approve(held.request_id, "alex@example.com"))

        try:
            gate.request("restart_service", "db-01", lambda: "restarted")
        except ActionDenied as denied:
            print("denied:", denied)

        print("audit entries:", len(audit.entries()), "| intact:", audit.verify())


if __name__ == "__main__":
    main()
