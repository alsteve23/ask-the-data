"""Model, per-node sampling parameters (R11) and paths: the only place they are set."""
import os
from pathlib import Path

from langchain_ollama import ChatOllama

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "homicidios.db"
SCHEMA = (ROOT / "docs" / "schema.md").read_text(encoding="utf-8")

MODEL = os.getenv("MODEL", "qwen2.5:7b")
MAX_ROWS = 50        # run_sql never returns more rows than this
MAX_REPAIRS = 2      # SQL retries after an error

# Ollama defaults are top_k=40, top_p=0.9: every node declares its own values instead.
# Classification and SQL have one right answer -> low T, small top-k.
# The answer node only rewords rows it is given -> a little variety is harmless.
NODE_OPTIONS = {
    "router":    {"temperature": 0.0, "top_p": 0.9, "top_k": 20},
    "relevance": {"temperature": 0.0, "top_p": 0.9, "top_k": 20},
    "planner":   {"temperature": 0.0, "top_p": 0.9, "top_k": 20},
    "sql":       {"temperature": 0.0, "top_p": 0.9, "top_k": 20},
    "answer":    {"temperature": 0.3, "top_p": 0.9, "top_k": 40},
}

# E1: the three configurations tried on the SQL node.
SQL_CONFIGS = {
    "deterministic": {"temperature": 0.1, "top_p": 0.9, "top_k": 20},
    "balanced":      {"temperature": 0.6, "top_p": 0.9, "top_k": 40},
    "creative":      {"temperature": 1.0, "top_p": 0.95, "top_k": 100},
}

WARNING_2026 = ("Nota: los datos de 2026 llegan solo hasta agosto; "
                "no se comparan directamente con años completos.")


def llm(node: str, seed: int = 0, options: dict | None = None, format=None) -> ChatOllama:
    """The chat model for one node, with that node's sampling parameters.
    format: a JSON schema that constrains decoding (structured nodes)."""
    return ChatOllama(model=MODEL, seed=seed, format=format, **(options or NODE_OPTIONS[node]))
