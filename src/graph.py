"""LangGraph agent (R7): typed state, router (R5), SQL repair loop, planner-executor with Send (R12),
memory per thread (R6). Entry point for the rest of the project: ask()."""
import time
from typing import Annotated, TypedDict

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

import prompts as P
from chains import answer_chain, classify_chain, format_results, simple_chain, sql_chain, structured
from config import MAX_REPAIRS, SQL_CONFIGS, WARNING_2026
from tools import lookup_dictionary, run_sql


def merge_results(old: list | None, new: list | None) -> list:
    """Parallel branches append their results; None resets the list at the start of a turn
    (a plain operator.add would keep the previous turn's results in memory)."""
    return [] if new is None else (old or []) + new


class State(TypedDict):
    # this turn
    question: str
    route: str | None
    sql: str | None
    problem: str | None          # last SQL error, or "no rows"; read by the repair loop
    attempts: int
    results: Annotated[list, merge_results]   # [{"sql", "rows"}], one per query
    answer: str | None
    # experiment settings (kept in the state so they show up in every trace)
    router_mode: str
    sql_options: str
    repair: bool
    seed: int
    # memory across turns (R6): kept by the checkpointer under the thread_id
    turns: list[dict]


def history(state: State, n: int = 3) -> str:
    """Only the user's previous questions: enough to resolve "¿y en Machala?". With the agent's
    answers included, a long legal definition made the 3B relevance check reject the next question."""
    return "\n".join(f"- {t['q']}" for t in state.get("turns", [])[-n:]) or "(none)"


def sql_options(state: State) -> dict:
    return SQL_CONFIGS[state["sql_options"]]


# ---------------------------------------------------------------- nodes

def classify(state: State) -> dict:
    route = classify_chain(state["router_mode"], state["seed"]).invoke(
        {"question": state["question"], "history": history(state)})
    return {"route": route}


def write_sql(state: State) -> dict:
    feedback = P.REPAIR_FEEDBACK.format(sql=state["sql"], problem=state["problem"]) if state["problem"] else ""
    q = sql_chain(state["seed"], sql_options(state)).invoke(
        {"question": state["question"], "history": history(state), "feedback": feedback})
    return {"sql": q.sql}


def should_retry(state: State) -> bool:
    """attempts counts executions: 1 first try + up to MAX_REPAIRS repairs."""
    return bool(state["problem"]) and state["repair"] and state["attempts"] <= MAX_REPAIRS


def is_empty(rows: list) -> bool:
    """No rows, or the single all-zero row an aggregate returns (COUNT(*) never returns 0 rows)."""
    return not rows or (len(rows) == 1 and all(v in (0, None) for v in rows[0].values()))


def execute_sql(state: State) -> dict:
    out = run_sql.invoke(state["sql"])
    # Option B: an empty result also triggers a repair (a wrong place name returns 0, not an error).
    problem = out["error"] or ("it returned no rows or only zeros; check place names (uppercase, no accents), "
                               "canton vs provincia, and filters" if is_empty(out["rows"]) else None)
    update = {"problem": problem, "attempts": state["attempts"] + 1}
    if not should_retry({**state, **update}):  # final result for this query, good or not
        update["results"] = [{"sql": state["sql"], "rows": [{"error": out["error"]}] if out["error"] else out["rows"]}]
    return update


def after_execute(state: State) -> str:
    return "write_sql" if should_retry(state) else "answer"


def plan(state: State) -> list[Send]:
    """Planner (R12): one SQL branch per place, run in parallel with Send."""
    p = structured(P.PLANNER, "planner", P.Plan, state["seed"]).invoke(
        {"question": state["question"], "history": history(state)})
    return [Send("place_sql", {**state, "question": p.sub_question.replace("{place}", place)})
            for place in p.places]


def place_sql(state: State) -> dict:
    """Executor for one place: the same write -> run -> repair cycle, inside the branch
    (each Send branch has its own copy of the state, so the loop cannot be graph edges here)."""
    s = {k: v for k, v in state.items() if k != "results"} | {"sql": None, "problem": None, "attempts": 0}
    while "results" not in s:
        s |= write_sql(s)
        s |= execute_sql(s)
    return {"results": s["results"]}


def methodology(state: State) -> dict:
    return {"results": [{"sql": "lookup_dictionary", "rows": [lookup_dictionary.invoke({"question": state["question"]})]}]}


def answer(state: State) -> dict:
    text = answer_chain(state["seed"]).invoke({"question": state["question"], "results": format_results(state["results"])})
    final = f"{text}\n\n{WARNING_2026}"  # added in code, never left to the model
    return {"answer": final, "turns": state.get("turns", []) + [{"q": state["question"], "a": final}]}


def refuse(state: State) -> dict:
    return {"answer": P.REFUSAL, "turns": state.get("turns", []) + [{"q": state["question"], "a": P.REFUSAL}]}


def route_after_classify(state: State):
    return {"lookup": "write_sql", "trend": "write_sql", "methodology": "methodology",
            "out_of_scope": "refuse"}.get(state["route"]) or plan(state)


# ---------------------------------------------------------------- graph

def build():
    g = StateGraph(State)
    for fn in (classify, write_sql, execute_sql, place_sql, methodology, answer, refuse):
        g.add_node(fn.__name__, fn)
    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", route_after_classify,
                            ["write_sql", "methodology", "refuse", "place_sql"])
    g.add_edge("write_sql", "execute_sql")
    g.add_conditional_edges("execute_sql", after_execute, ["write_sql", "answer"])
    g.add_edge("place_sql", "answer")
    g.add_edge("methodology", "answer")
    g.add_edge("answer", END)
    g.add_edge("refuse", END)
    return g.compile(checkpointer=MemorySaver())


GRAPH = build()


class CountLLMCalls(BaseCallbackHandler):
    def __init__(self):
        self.n = 0

    def on_chat_model_start(self, *args, **kwargs):
        self.n += 1


def initial_state(question: str, router_prompt: str = "few", sql_options: str = "deterministic",
                  repair: bool = True, seed: int = 0) -> dict:
    """Input of one turn: resets the per-turn fields; `turns` (memory) comes from the checkpointer."""
    return {"question": question, "route": None, "sql": None, "problem": None, "attempts": 0,
            "results": None, "answer": None, "router_mode": router_prompt,
            "sql_options": sql_options, "repair": repair, "seed": seed}


def ask(question: str, thread_id: str, mode: str = "graph", router_prompt: str = "few",
        sql_options: str = "deterministic", repair: bool = True, seed: int = 0) -> dict:
    """Contract with eval/: see PLAN.md."""
    counter, t0 = CountLLMCalls(), time.perf_counter()
    cfg = {"configurable": {"thread_id": thread_id}, "callbacks": [counter]}
    if mode == "chain":
        out = simple_chain(seed, SQL_CONFIGS[sql_options]).invoke({"question": question}, cfg)
    else:
        s = GRAPH.invoke(initial_state(question, router_prompt, sql_options, repair, seed), cfg)
        rows = [row for r in s["results"] for row in (r["rows"] if isinstance(r["rows"], list) else [])]
        out = {"answer": s["answer"], "sql": [r["sql"] for r in s["results"]], "route": s["route"], "rows": rows,
               "results": s["results"]}  # per query, for the table and chart in app.py
    return out | {"llm_calls": counter.n, "latency_s": round(time.perf_counter() - t0, 2)}


if __name__ == "__main__":
    import sys
    tid = "cli"
    for q in sys.argv[1:] or ["¿Cuántos homicidios hubo en Durán en 2023?", "¿y en Machala?"]:
        r = ask(q, tid)
        print(f"\n> {q}\n[{r['route']}] {r['sql']}\n{r['answer']}\n({r['llm_calls']} LLM calls, {r['latency_s']} s)")
