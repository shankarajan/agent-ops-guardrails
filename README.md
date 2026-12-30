# agent-ops-guardrails

[![tests](https://github.com/shankarajan/agent-ops-guardrails/actions/workflows/tests.yml/badge.svg)](https://github.com/shankarajan/agent-ops-guardrails/actions/workflows/tests.yml)

A small Python reference for letting AI agents work on infrastructure safely. The agent can ask for anything. Only allow-listed actions get through, every write waits for a person, and every step is recorded.

**Jump to:** [Start](#start) · [Architecture](#architecture) · [Decisions](#how-a-request-is-decided) · [Threat model](#threat-model) · [Audit log](#audit-log) · [Use it with MCP](#use-it-behind-an-mcp-tool) · [Reference](#python-reference) · [Production checklist](#production-checklist) · [Vendor documentation](#vendor-documentation)

## Start

Requires Python 3.11 or later. The library has no dependencies, and the example changes nothing on your computer.

```bash
git clone https://github.com/shankarajan/agent-ops-guardrails.git
cd agent-ops-guardrails
python -m examples.restart_service
```

```text
read: degraded
write held for approval
write: restarted
denied: restart_service on db-01 is not allow-listed
audit entries: 7 | intact: True
```

## Architecture

![Workflow from a request, through an AI agent and the approval gate, to an infrastructure action](docs/architecture.svg)

Open and edit in draw.io: [architecture](https://app.diagrams.net/#Uhttps%3A%2F%2Fraw.githubusercontent.com%2Fshankarajan%2Fagent-ops-guardrails%2Fmain%2Fdocs%2Farchitecture.drawio) · [workflow](https://app.diagrams.net/#Uhttps%3A%2F%2Fraw.githubusercontent.com%2Fshankarajan%2Fagent-ops-guardrails%2Fmain%2Fdocs%2Fworkflow.drawio)

Tiles on a blue background are in this project. The other products show where the gate fits, and connectors to them are not included.

### Inside the gate

![Inside the approval gate, as a flowchart](docs/workflow.svg)

## How a request is decided

| Request | Result | Audit outcomes |
|---|---|---|
| Action or target not on the list | `ActionDenied` | `denied` |
| Listed and marked read-only | Runs now | `started`, `succeeded` |
| Listed, not read-only | `ApprovalRequired` with a request ID | `pending` |
| Approved by a listed approver | Runs once | `approved`, `started`, `succeeded` |
| Rejected | Never runs | `rejected` |
| The action itself fails | The error is passed on | `started`, `failed` |

Three choices shape this:

- **Actions are writes by default.** Forgetting to classify one makes it stricter, not looser.
- **The gate sits outside the model.** Rules written into a prompt can be talked around. Code cannot.
- **Attempts are logged before they run.** A crash still leaves a record.

## Threat model

| Threat | Control here | What remains |
|---|---|---|
| Prompt injection makes the agent request something harmful | Exact allow list, approval on writes | A reviewer may approve a harmful request, so show them the exact action and target |
| The agent approves its own request | Rejected when the gate is created | The caller must pass a verified approver identity |
| An old approval is reused | Each approval works once | None within one process |
| Permissions grow quietly | No wildcards, named owner | Someone must review the policy regularly |
| Audit entries are edited | Hash chain shows the change | Entries removed from the end, or a full rewrite, need an outside copy to detect |
| The agent calls the infrastructure directly | None in this library | Give the credentials to the gate, never to the agent |

**Trust boundary:** the agent and everything it reads are untrusted. The policy, the gate, the approvers and the audit store are trusted, so the agent must not be able to change any of them.

## Audit log

One JSON object per line:

| Field | Meaning |
|---|---|
| `time` | UTC time |
| `agent`, `owner`, `environment` | From the policy |
| `outcome` | One of the outcomes above |
| `action`, `target` | Exactly what was requested |
| `request_id` | Links a request to its approval, for writes |
| `approver` | Who approved or rejected |
| `error` | Error type only, never its message, which could contain secrets |
| `previous`, `hash` | Chain each entry to the one before |

Check it with `AuditLog("audit.jsonl").verify()`, which returns `False` if an entry was edited, reordered or removed from the middle.

The chain uses plain SHA-256 and has no secret key, so there is nothing to manage. It also means that someone who can rewrite the whole file can build a new valid chain. Send a copy to storage the agent host cannot change, and choose a retention period that meets your own rules.

## Use it behind an MCP tool

The gate wraps any function, so an MCP server can call it instead of the infrastructure:

```python
from agent_guardrails import ActionDenied, ApprovalRequired


def restart_service(host: str) -> str:
    """Tool body: ask the gate, never the host directly."""
    try:
        return gate.request("restart_service", host, lambda: run_restart(host))
    except ApprovalRequired as held:
        return f"Waiting for approval: {held.request_id}"
    except ActionDenied as denied:
        return f"Refused: {denied}"
```

Call `gate.approve(request_id, approver)` from a separate path that people use, such as a chat button or a ticket. Never expose it as a tool to the agent.

## Python reference

| Name | Purpose |
|---|---|
| `Action(name, read_only=False, allowed_targets=())` | One permitted action and its exact targets |
| `AgentPolicy(agent_id, owner, environment, actions)` | Who the agent is and what it may do |
| `AuditLog(path)` | Writes, reads and verifies the log |
| `Gate(policy, audit, approvers)` | The only path to a real action |
| `Gate.request(action, target, execute)` | Runs, holds or denies |
| `Gate.approve(request_id, approver)` | Runs a held write once |
| `Gate.reject(request_id, approver)` | Discards a held write |

## Production checklist

This is a reference, not a finished product. Before real use:

- [ ] Approver identity comes from your identity provider, not from text
- [ ] Pending requests are kept in durable storage and expire
- [ ] Audit entries are copied to a write-once store or SIEM
- [ ] Each agent and environment has its own least-privilege account
- [ ] Only the gate holds infrastructure credentials
- [ ] Several processes do not share one log file without locking
- [ ] Someone has practiced switching the agent off
- [ ] The policy has a review date

## Troubleshooting

| Problem | Cause |
|---|---|
| `PolicyError: wildcards are not allowed` | List each action and target by name |
| `ActionDenied` for a read | Reads need a listed target too |
| `KeyError: no pending request` | Already used, rejected, or the process restarted |

## File tree

```text
agent-ops-guardrails/
├── .github/workflows/tests.yml  runs the tests on every change
├── agent_guardrails/
│   ├── policy.py                who the agent is and what it may do
│   ├── gate.py                  allow, hold or deny
│   └── audit.py                 hash-chained log
├── docs/               diagrams, as images and editable draw.io files
├── examples/restart_service.py
├── tests/test_guardrails.py
└── LICENSE
```

Run the tests with `python -m pip install pytest` and `python -m pytest`.

## Vendor documentation

- [MCP: Tools, including human confirmation](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- [MCP: Security best practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- [Microsoft: Secure an Azure MCP Server deployment](https://learn.microsoft.com/en-us/azure/developer/azure-mcp-server/security)
- [AWS Well-Architected, including the Agentic AI Lens](https://docs.aws.amazon.com/wellarchitected/)
- [Google Cloud Well-Architected Framework](https://docs.cloud.google.com/architecture/framework)
- [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) and [Amazon Bedrock AgentCore samples](https://github.com/awslabs/amazon-bedrock-agentcore-samples)

To review an agent design before you build it, use the [agent-safety-review](https://github.com/shankarajan/enterprise-ops-skills/blob/main/skills/agent-safety-review/SKILL.md) skill.

## Questions and contributions

Issues and pull requests are welcome. Please leave out credentials, account IDs and anything confidential. If this helped you, a star helps others find it.

## License and trademarks

[MIT](LICENSE). This is an independent project, not affiliated with or endorsed by any vendor named here. Diagrams were made with draw.io. Product names and icons belong to their owners.
