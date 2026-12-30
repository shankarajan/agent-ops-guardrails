import pytest

from agent_guardrails import (
    Action, ActionDenied, AgentPolicy, ApprovalRequired, AuditLog, Gate, PolicyError,
)

HUMAN = "alex@example.com"


def make_policy(**changes):
    values = {
        "agent_id": "ops-agent",
        "owner": "platform@example.com",
        "environment": "test",
        "actions": (
            Action("status", read_only=True, allowed_targets=("web-01",)),
            Action("restart", allowed_targets=("web-01",)),
        ),
    }
    return AgentPolicy(**{**values, **changes})


@pytest.fixture
def gate(tmp_path):
    return Gate(make_policy(), AuditLog(tmp_path / "audit.jsonl"), {HUMAN})


def outcomes(gate):
    return [entry["outcome"] for entry in gate.audit.entries()]


def hold(gate, execute=lambda: "done"):
    with pytest.raises(ApprovalRequired) as held:
        gate.request("restart", "web-01", execute)
    return held.value.request_id


def test_read_runs_without_approval(gate):
    assert gate.request("status", "web-01", lambda: "ok") == "ok"
    assert outcomes(gate) == ["started", "succeeded"]


def test_write_does_not_run_until_approved(gate):
    calls = []
    request_id = hold(gate, lambda: calls.append(1))
    assert calls == []
    gate.approve(request_id, HUMAN)
    assert calls == [1]


def test_approval_works_once(gate):
    request_id = hold(gate)
    gate.approve(request_id, HUMAN)
    with pytest.raises(KeyError):
        gate.approve(request_id, HUMAN)


def test_rejected_write_never_runs(gate):
    calls = []
    request_id = hold(gate, lambda: calls.append(1))
    gate.reject(request_id, HUMAN)
    with pytest.raises(KeyError):
        gate.approve(request_id, HUMAN)
    assert calls == []


@pytest.mark.parametrize(
    "action,target", [("delete", "web-01"), ("restart", "db-01"), ("status", "db-01")]
)
def test_anything_not_listed_is_denied(gate, action, target):
    with pytest.raises(ActionDenied):
        gate.request(action, target, lambda: pytest.fail("must not run"))
    assert outcomes(gate) == ["denied"]


def test_unknown_approver_cannot_release_a_write(gate):
    request_id = hold(gate)
    with pytest.raises(ActionDenied):
        gate.approve(request_id, "someone@example.com")
    assert gate.approve(request_id, HUMAN) == "done"


def test_agent_cannot_be_its_own_approver(tmp_path):
    with pytest.raises(ValueError):
        Gate(make_policy(), AuditLog(tmp_path / "a.jsonl"), {"ops-agent"})


def test_failed_action_is_logged(gate):
    def fail():
        raise TimeoutError

    request_id = hold(gate, fail)
    with pytest.raises(TimeoutError):
        gate.approve(request_id, HUMAN)
    assert outcomes(gate)[-1] == "failed"


@pytest.mark.parametrize("field", ["agent_id", "owner", "environment"])
def test_policy_needs_identity_and_owner(field):
    with pytest.raises(PolicyError):
        make_policy(**{field: " "})


@pytest.mark.parametrize(
    "action", [Action("*"), Action("restart", allowed_targets=("web-*",))]
)
def test_wildcards_are_rejected(action):
    with pytest.raises(PolicyError):
        make_policy(actions=(action,))


def test_edited_audit_log_is_detected(gate):
    gate.request("status", "web-01", lambda: "ok")
    assert gate.audit.verify()
    text = gate.audit.path.read_text()
    gate.audit.path.write_text(text.replace("web-01", "web-02", 1))
    assert not gate.audit.verify()
