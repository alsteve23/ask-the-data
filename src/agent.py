"""Entry point for eval/ (contract agreed with Felipe). The agent itself lives in graph.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works as `src.agent` or `agent`
import graph  # noqa: E402

CONFIGS = {"det": "deterministic", "bal": "balanced", "cre": "creative"}  # E1


def ask(question: str, thread_id: str, config: str = "det", seed: int = 0,
        router_prompt: str = "few", mode: str = "graph") -> dict:
    """config: E1 sampling config of the SQL node. router_prompt: E2 ('zero' | 'few' | 'cot').
    mode: E3 ('graph' | 'chain').
    Returns answer, sql (list; empty for out_of_scope), route, rows, llm_calls, latency_s
    (graph mode also returns results: one {sql, rows} per query)."""
    return graph.ask(question, thread_id, mode=mode, router_prompt=router_prompt,
                     sql_options=CONFIGS[config], seed=seed)
