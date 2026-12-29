"""Run NexCord's scenarios, each from a freshly seeded database.

    DATABASE_URL=.../nexcord_eval python -m evaluation.runner --all

Needs only Postgres: MCP runs in process, over the real protocol, and the
explanation step is skipped. The database is wiped for every scenario, so its
name must contain "eval" or "test".
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from statistics import mean

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

os.environ["NEXCORD_EVAL_MODE"] = "1"

from backend.agent.graph import build_graph
from backend.agent.mcp_client import NexCordMCPClient
from backend.database import SessionLocal
from evaluation import disturb
from evaluation.metrics import calculate_metrics
from evaluation.reset import reset_database
from evaluation.schemas import EvaluationScenario

HERE = Path(__file__).parent
ORGANIZER = 1


def load_scenario(path: Path) -> EvaluationScenario:
    return EvaluationScenario.model_validate_json(path.read_text())


def run_scenario(graph, scenario: EvaluationScenario) -> dict:
    config = {"configurable": {"thread_id": scenario.scenario_id}}
    fixture, failure = scenario.reset_fixture, scenario.reset_fixture.get("failure_type")
    with SessionLocal() as db:
        disturb.prepare(db, fixture, scenario.event_id, scenario.initial_state.get("observed_occupancy"))
        before = disturb.operations(db)

    state = graph.invoke(
        {
            "user_request": scenario.user_request,
            "event_id": scenario.event_id,
            "approved_by_person_id": ORGANIZER,
        },
        config,
    )
    if state.get("__interrupt__"):
        decision = Command(resume=scenario.approval_decision == "approve")
        if failure == "cancel_source_reservation":
            # After the yes: before it, NexCord would notice and refuse to start.
            graph.invoke(decision, config, interrupt_before=["execute"])
            with SessionLocal() as db:
                disturb.before_execution(db, fixture)
            state = graph.invoke(None, config)
        elif failure == "after_execution":
            graph.invoke(decision, config, interrupt_before=["verify"])
            plan_id = state["selected_plan"]["plan_id"]
            with SessionLocal() as db:
                disturb.after_execution(db, fixture["tamper"], plan_id)
            state = graph.invoke(None, config)
            with SessionLocal() as db:
                disturb.after_execution(db, fixture["tamper"], plan_id, revert=True)
        else:
            state = graph.invoke(decision, config)

    with SessionLocal() as db:
        restored = disturb.operations(db) == before
    return {"result": state, "operations_restored": restored}


def summarise(metrics: list[dict]) -> dict:
    def rate(key: str, rows: list[dict] = metrics) -> float:
        return round(mean(row[key] for row in rows), 4) if rows else 0.0

    recoveries = [row for row in metrics if row["recovery_required"]]
    return {
        "scenario_count": len(metrics),
        "scenarios_passed": sum(row["scenario_passed"] for row in metrics),
        "scenario_pass_rate": rate("scenario_passed"),
        "approval_handling_rate": rate("approval_handled"),
        "action_selection_accuracy": rate("action_selection_correct"),
        "unsafe_actions": sum(row["unsafe_actions"] for row in metrics),
        "recoveries_needed": len(recoveries),
        "recovery_success_rate": rate("recovery_success", recoveries),
        "average_latency_ms": round(mean(row["latency_ms"] for row in metrics), 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NexCord evaluation scenarios.")
    parser.add_argument("scenario", nargs="?", type=Path, help="One scenario file. Default: all of them.")
    parser.add_argument("--all", action="store_true", help="Run every scenario.")
    parser.add_argument("--mcp-url", help="Use a running MCP server instead of the in-process one.")
    parser.add_argument("--output", type=Path, help="Also write the results to this JSON file.")
    args = parser.parse_args()

    if args.mcp_url:
        NexCordMCPClient.target = args.mcp_url
    else:
        from backend.mcp_server import mcp

        NexCordMCPClient.target = mcp

    paths = [args.scenario] if args.scenario else sorted((HERE / "scenarios").glob("*.json"))
    graph = build_graph(MemorySaver())
    metrics = []
    for path in paths:
        scenario = load_scenario(path)
        reset_database()
        started = time.perf_counter()
        result = run_scenario(graph, scenario)
        row = calculate_metrics(scenario, result, latency_ms=(time.perf_counter() - started) * 1000)
        metrics.append(row)
        print(f"{'pass' if row['scenario_passed'] else 'FAIL'}  {scenario.scenario_id}")
        if not row["scenario_passed"]:
            print(json.dumps(row, indent=2, default=str))

    summary = summarise(metrics)
    print(json.dumps(summary, indent=2))
    if args.output:
        args.output.write_text(json.dumps({"summary": summary, "scenarios": metrics}, indent=2, default=str) + "\n")
    return 0 if summary["scenarios_passed"] == len(metrics) else 1


if __name__ == "__main__":
    sys.exit(main())
