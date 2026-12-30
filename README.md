# agent-ops-guardrails

[![tests](https://github.com/shankarajan/agent-ops-guardrails/actions/workflows/tests.yml/badge.svg)](https://github.com/shankarajan/agent-ops-guardrails/actions/workflows/tests.yml)

A small Python reference for running AI agents against infrastructure safely. The agent can ask for anything. Only allow-listed actions get through, and every write waits for a person.

## How it works

```mermaid
flowchart LR
    A[AI agent] --> G{Allow-listed<br/>action and target?}
    G -- No --> D[Denied]
    G -- Read --> R[Run]
    G -- Write --> H{Human approval}
    H -- Approved --> R
    H -- Rejected --> X[Not run]
    D --> L[(Audit log)]
    R --> L
    X --> L
```

| Control | What it prevents |
|---|---|
| Named owner on every agent | Agents nobody is accountable for |
| Exact allow list, no wildcards | Scope growing unnoticed |
| Approval on every write | Unreviewed changes |
| Single-use approvals | Replaying an old approval |
| Agent cannot approve itself | Bypassing the reviewer |
| Hash-chained audit log | Edits to past entries going unseen |

## Try it

Requires Python 3.11 or later. The library has no dependencies.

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

Run the tests with `python -m pip install pytest` and `python -m pytest`.

## Design choices

- **Actions are writes by default.** Forgetting to classify an action makes it stricter, not looser.
- **The gate sits outside the model.** Controls written into a prompt can be talked around. Code cannot.
- **Attempts are logged before they run.** A crash still leaves a record.

## Before production use

This is a reference, not a finished product. A production version also needs:

- approver identity verified by your identity provider, not passed as text
- pending requests kept in durable storage, with an expiry time
- audit entries forwarded to a separate write-once store or SIEM, because the local file cannot reveal entries removed from its end
- a least-privilege service account per agent and per environment
- file locking or a database if several processes share a log

## Questions and contributions

Issues and pull requests are welcome. Please leave out credentials, account IDs and anything confidential. If this helped you, a star helps others find it.

## License

[MIT](LICENSE)
