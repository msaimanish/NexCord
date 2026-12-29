from typing import Protocol

from sqlalchemy.orm import Session

from backend.models import Plan


class Playbook(Protocol):
    """What a playbook module provides."""

    def propose(self, db: Session, impact: dict) -> list[Plan]:
        """Unsaved plans, best first. Empty when nothing safe is possible."""

    def simulate(self, db: Session, plan: Plan, impact: dict) -> dict:
        """Try the plan on paper against the current state. Changes nothing."""

    def verify(self, db: Session, plan: Plan) -> dict:
        """Compare the real state with what the plan promised."""


def check(name: str, passed: bool, details: str) -> dict:
    return {"name": name, "passed": bool(passed), "details": details}


def count(number: int, noun: str) -> str:
    """'1 spare', '2 spares', 'no spares'."""
    return f"{number or 'no'} {noun}{'' if number == 1 else 's'}"


def change(label: str, before: object, after: object) -> dict:
    """One line of the before and after an operator approves."""
    return {"label": label, "before": before, "after": after}


def outcome(checks: list[dict], plan: Plan, **state) -> dict:
    success = all(item["passed"] for item in checks)
    return {
        "success": success,
        "checks": checks,
        "actions": [
            {"sequence": action.sequence, "action_type": action.action_type, "passed": success}
            for action in sorted(plan.actions, key=lambda item: item.sequence)
        ],
        **state,
    }
