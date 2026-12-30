"""Who an agent is, who owns it, and what it may do."""

from __future__ import annotations

from dataclasses import dataclass


class PolicyError(ValueError):
    """The policy itself is unsafe or incomplete."""


@dataclass(frozen=True)
class Action:
    """One allow-listed action. Actions are writes unless marked read-only."""

    name: str
    read_only: bool = False
    allowed_targets: tuple[str, ...] = ()

    def permits(self, target: str) -> bool:
        return target in self.allowed_targets


@dataclass(frozen=True)
class AgentPolicy:
    agent_id: str
    owner: str
    environment: str
    actions: tuple[Action, ...]

    def __post_init__(self) -> None:
        for field in ("agent_id", "owner", "environment"):
            if not getattr(self, field).strip():
                raise PolicyError(f"{field} is required")
        names = [action.name for action in self.actions]
        if len(names) != len(set(names)):
            raise PolicyError("action names must be unique")
        for action in self.actions:
            if "*" in action.name or any("*" in t for t in action.allowed_targets):
                raise PolicyError(f"wildcards are not allowed: {action.name}")

    def find(self, name: str) -> Action | None:
        return next((a for a in self.actions if a.name == name), None)
