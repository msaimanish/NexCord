"""The loop, wired together.

observe, detect, predict, retrieve, analyze_impact, generate_plans, simulate,
select_plan, reason, approval (waits for a person), execute, verify, recover
"""

from functools import lru_cache

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from backend.agent import nodes
from backend.agent.state import AgentState
from backend.config import settings


def route_after_approval(state: AgentState) -> str:
    return "execute" if state.get("approval_status") == "APPROVED" else "end"


def route_after_execute(state: AgentState) -> str:
    result = state["execution_result"]
    if result.get("success") is True:
        return "verify"
    # No execution means nothing ran, so there is nothing to undo.
    return "recover" if result.get("execution") else "end"


def route_after_verify(state: AgentState) -> str:
    result = state["verification_result"]
    if result.get("success") is True:
        return "end"
    # Undo only what was checked and found wrong. If the check itself could not
    # run, the change may be fine, so leave it for a person to look at.
    return "recover" if result.get("execution") else "end"


def _checkpointer() -> PostgresSaver:
    pool = ConnectionPool(
        settings.database_url.replace("postgresql+psycopg://", "postgresql://"),
        min_size=1,
        max_size=5,
        open=True,
        check=ConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    saver = PostgresSaver(pool)
    saver.setup()
    return saver


def build_graph(checkpointer: BaseCheckpointSaver | None = None):
    builder = StateGraph(AgentState)
    analysis = [
        ("observe", nodes.observe_node),
        ("detect", nodes.detect_node),
        ("predict", nodes.predict_node),
        ("retrieve", nodes.retrieve_node),
        ("analyze_impact", nodes.analyze_impact_node),
        ("generate_plans", nodes.generate_plans_node),
        ("simulate", nodes.simulate_node),
        ("select_plan", nodes.select_plan_node),
        ("reason", nodes.reason_node),
        ("approval", nodes.approval_node),
    ]
    previous = START
    for name, node in analysis:
        builder.add_node(name, node)
        builder.add_edge(previous, name)
        previous = name

    builder.add_node("execute", nodes.execute_node)
    builder.add_node("verify", nodes.verify_node)
    builder.add_node("recover", nodes.recover_node)
    builder.add_conditional_edges("approval", route_after_approval, {"execute": "execute", "end": END})
    builder.add_conditional_edges(
        "execute", route_after_execute, {"verify": "verify", "recover": "recover", "end": END}
    )
    builder.add_conditional_edges("verify", route_after_verify, {"recover": "recover", "end": END})
    builder.add_edge("recover", END)
    return builder.compile(checkpointer=checkpointer or _checkpointer())


@lru_cache(maxsize=1)
def get_graph():
    """One graph per process, built on first use so importing the API needs no database."""
    return build_graph()
