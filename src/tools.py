"""Tools the agent calls (R8)."""
import re
import sqlite3
import unicodedata
from functools import lru_cache

import pandas as pd
from langchain_core.tools import tool

from config import DB_PATH, MAX_ROWS, ROOT

DICT_PATH = ROOT / "data" / "raw" / "dd_2025.xlsx"


@tool
def run_sql(query: str) -> dict:
    """Run one read-only SELECT on the homicides database.

    Returns {"columns", "rows", "truncated", "error"}. Errors come back as text instead of
    raising, so the repair loop can show them to the model.
    """
    if not query.lstrip().upper().startswith(("SELECT", "WITH")):
        return {"columns": [], "rows": [], "truncated": False, "error": "Only SELECT queries are allowed."}
    # mode=ro: SQLite itself refuses writes, so a crafted query cannot change the data.
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        cur = con.execute(query)
        rows = cur.fetchmany(MAX_ROWS + 1)
        cols = [d[0] for d in cur.description]
        return {"columns": cols, "rows": [dict(zip(cols, r)) for r in rows[:MAX_ROWS]],
                "truncated": len(rows) > MAX_ROWS, "error": None}
    except sqlite3.Error as e:
        return {"columns": [], "rows": [], "truncated": False, "error": f"{type(e).__name__}: {e}"}
    finally:
        con.close()


def _plain(s: str) -> str:
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()


@lru_cache(maxsize=1)
def _dictionary() -> dict[str, str]:
    """Official data dictionary (dd_2025.xlsx): field name -> description and categories."""
    sheet = pd.read_excel(DICT_PATH, sheet_name=0, header=None, usecols=[1, 2]).dropna(how="all")
    start = sheet.index[sheet[1] == "Nombre del campo"][0]
    sheet = sheet.loc[start + 1:].assign(field=lambda d: d[1].ffill()).dropna(subset=[2])
    return {f: "\n".join(g[2].astype(str)) for f, g in sheet.groupby("field", sort=False)}


@tool
def lookup_dictionary(question: str, k: int = 2) -> str:
    """Return the official definitions of the k dataset fields that best match the question."""
    words = {w for w in re.findall(r"\w{4,}", _plain(question))}
    scored = sorted(_dictionary().items(), key=lambda kv: -sum(w in _plain(kv[0] + " " + kv[1]) for w in words))
    return "\n\n".join(f"Campo {f}:\n{text}" for f, text in scored[:k])


if __name__ == "__main__":
    assert "precio, pago" in lookup_dictionary.invoke({"question": "¿Qué cuenta como sicariato?"})
    ok = run_sql.invoke("SELECT anio, COUNT(*) AS n FROM homicidios WHERE anio IN (2016, 2025) GROUP BY anio")
    assert ok["rows"] == [{"anio": 2016, "n": 959}, {"anio": 2025, "n": 9283}], ok
    assert run_sql.invoke("DELETE FROM homicidios")["error"]
    assert "no such column" in run_sql.invoke("SELECT nombre FROM homicidios")["error"]
    # Write hidden after a valid SELECT: sqlite3 runs one statement only.
    assert run_sql.invoke("SELECT 1; DROP TABLE homicidios")["error"]
    assert run_sql.invoke("SELECT * FROM homicidios")["truncated"]
    print("tools.py: all checks passed")
