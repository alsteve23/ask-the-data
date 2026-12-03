"""Metrics that eval/run_eval.py does not compute, from its CSVs (eval/resultados_e*.csv).

Usage: python report/analyze.py [results dir, default eval/baseline]
  E1: consistency across the 3 seeds and % of valid SQL
  E2: routing confusion matrix
  E3: questions where the repair loop ran (graph)
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
DB = ROOT / "data" / "homicidios.db"
BASE_CALLS = {"lookup": 4, "trend": 4}  # router, relevance, sql, answer: more means a repair ran


def valid_sql(sql: str) -> bool | None:
    """None when the row ran no SQL (out_of_scope, dictionary lookup)."""
    queries = [q for q in str(sql).split(" | ") if q.strip() and q != "lookup_dictionary" and q != "nan"]
    if not queries:
        return None
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        for q in queries:
            con.execute(q).fetchmany(1)
        return True
    except sqlite3.Error:
        return False
    finally:
        con.close()


def e1(df: pd.DataFrame) -> pd.DataFrame:
    df = df.assign(valid=df.sql.map(valid_sql))
    per_q = df.groupby(["variante", "id"]).agg(same_verdict=("correcta", lambda s: s.nunique() == 1),
                                               same_sql=("sql", lambda s: s.nunique(dropna=False) == 1))
    run_acc = df.groupby(["variante", "seed"]).correcta.mean()
    return pd.DataFrame({
        "accuracy_mean": run_acc.groupby("variante").mean(),
        "accuracy_sd": run_acc.groupby("variante").std(ddof=0),
        "consistency_verdict": per_q.groupby("variante").same_verdict.mean(),
        "consistency_sql": per_q.groupby("variante").same_sql.mean(),
        "valid_sql": df.dropna(subset=["valid"]).groupby("variante").valid.mean(),
    })


def e2(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {v: pd.crosstab(g.route, g.route_pred.fillna("error"), rownames=["true"], colnames=["predicted"])
            for v, g in df.groupby("variante")}


def e3(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("variante")
    graph = df[df.variante == "graph"]
    repaired = graph[graph.route_pred.map(BASE_CALLS).lt(graph.llm_calls)]
    out = pd.DataFrame({
        "success": g.correcta.mean(),
        "llm_calls_mean": g.llm_calls.mean(),
        "latency_median": g.latency_s.median(),
        "latency_p90": g.latency_s.quantile(0.9),
    })
    out.loc["graph", "repaired_q"] = len(repaired)
    out.loc["graph", "repaired_and_correct"] = int(repaired.correcta.sum())
    return out


if __name__ == "__main__":
    pd.set_option("display.width", 140)
    folder = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "eval/baseline")
    for name, fn in [("e1", e1), ("e2", e2), ("e3", e3)]:
        path = folder / f"resultados_{name}.csv"
        if not path.exists():
            print(f"{path.name}: missing")
            continue
        res = fn(pd.read_csv(path))
        print(f"\n===== {name.upper()} =====")
        for k, t in (res.items() if isinstance(res, dict) else [("", res)]):
            print(f"-- {k}\n{t.round(3)}" if k else t.round(3))
