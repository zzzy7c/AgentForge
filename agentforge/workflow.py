import sqlite3
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from agentforge.provider import Provider
from agentforge.store import Stopped, Store

NODES = ("planner", "coder", "tester", "reviewer")


class State(TypedDict):
    run_id: str
    last_node: str


def build_graph(store: Store, provider: Provider, owner: str, saver: SqliteSaver) -> Any:
    graph = StateGraph(State)

    def make_node(name: str) -> Any:
        def execute(state: State) -> dict[str, str]:
            run_id = state["run_id"]
            try:
                cached = store.boundary(run_id, owner, name)
                if cached is None:
                    result = provider.execute(name, store.get(run_id).issue_url)
                    store.complete_node(run_id, owner, name, result)
            except Stopped:
                raise
            except sqlite3.Error:
                # LangGraph persists node exception messages in checkpoint writes.
                # Sanitize before the exception crosses that persistence boundary.
                raise sqlite3.OperationalError("storage_error") from None
            except Exception:  # noqa: BLE001 -- sanitize untrusted provider errors
                raise RuntimeError("node_error") from None
            return {"last_node": name}

        return execute

    previous = START
    for name in NODES:
        graph.add_node(name, make_node(name))
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    return graph.compile(checkpointer=saver)
