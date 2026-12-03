"""Debugging evidence: prints every node a question visits and what it writes to the state.

Usage: python src/show_trace.py "pregunta" ["pregunta de seguimiento" ...]
Questions given together share one thread, so follow-ups use the memory.
"""
import json
import sys

from graph import GRAPH, initial_state

SHOW_ROWS = 5  # rows printed per query


def short(update: dict) -> dict:
    """Trims long fields so a trace fits in a table of the report."""
    out = dict(update)
    for r in out.get("results") or []:
        if isinstance(r.get("rows"), list) and len(r["rows"]) > SHOW_ROWS:
            r["rows"] = r["rows"][:SHOW_ROWS] + [f"... {len(r['rows']) - SHOW_ROWS} more"]
    out.pop("turns", None)  # memory: repeats every previous answer
    return out


if __name__ == "__main__":
    cfg = {"configurable": {"thread_id": "trace"}}
    for question in sys.argv[1:]:
        print(f"\n=== {question}")
        for step in GRAPH.stream(initial_state(question), cfg, stream_mode="updates"):
            for node, update in step.items():
                print(f"[{node}] {json.dumps(short(update or {}), ensure_ascii=False, default=str)}")
