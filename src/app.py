"""Gradio chat over the agent (R13). Usage: python src/app.py [--share]
Under each answer: the route, the SQL, and the rows as a table and a chart. The table and the chart
are drawn in code from the returned rows, never by the model."""
import re
import sys

import gradio as gr
import pandas as pd

from agent import ask

# ponytail: the place of a comparison branch is read from its SQL filter; the planner's place list
# is not returned by ask(). Falls back to "consulta n" when the filter is not canton/provincia.
PLACE = re.compile(r"\b(?:canton|provincia)\s*=\s*'([^']+)'", re.I)
TIME_COLS = {"anio", "mes", "fecha", "periodo"}


def to_frame(results: list) -> pd.DataFrame | None:
    """Rows worth a table: one row per place (comparison) or several rows from one query."""
    ok = [r for r in results if r["sql"] != "lookup_dictionary" and isinstance(r["rows"], list)
          and r["rows"] and "error" not in r["rows"][0]]
    if len(ok) > 1 and all(len(r["rows"]) == 1 for r in ok):
        places = [m.group(1) if (m := PLACE.search(r["sql"])) else f"consulta {i + 1}" for i, r in enumerate(ok)]
        return pd.DataFrame([{"lugar": p, **r["rows"][0]} for p, r in zip(places, ok)])
    if len(ok) == 1 and len(ok[0]["rows"]) > 1:
        return pd.DataFrame(ok[0]["rows"])
    return None


def to_chart(df: pd.DataFrame):
    """Line over time, bars otherwise. x = first column, y = last numeric column (the count or rate)."""
    if {"anio", "mes"} <= set(df.columns):
        df = df.assign(periodo=df.anio.astype(str) + "-" + df.mes.astype(str).str.zfill(2))
        df = df[["periodo"] + [c for c in df.columns if c not in ("anio", "mes", "periodo")]]
    x = df.columns[0]
    y = next((c for c in reversed(df.columns) if c != x and pd.api.types.is_numeric_dtype(df[c])), None)
    if y is None:
        return None
    if x in TIME_COLS:
        return gr.LinePlot(df.assign(**{x: df[x].astype(str)}), x=x, y=y)
    return gr.BarPlot(df, x=x, y=y, sort="-y")


def to_markdown(df: pd.DataFrame) -> str:
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def respond(message: str, history: list, request: gr.Request):
    # One conversation per browser session, so follow-ups ("¿y en Guayas?") use the memory.
    r = ask(message, thread_id=request.session_hash)
    sql = "\n\n".join(f"```sql\n{q}\n```" for q in r["sql"] if q != "lookup_dictionary")
    trace = f"Ruta: `{r['route']}` · {r['llm_calls']} llamadas al LLM · {r['latency_s']} s"
    text = f"{r['answer']}\n\n---\n{trace}" + (f"\n\nSQL ejecutado:\n{sql}" if sql else "")
    df = to_frame(r.get("results", []))
    if df is None:
        return text
    chart = to_chart(df)
    text += f"\n\nFilas devueltas:\n\n{to_markdown(df)}"
    return [text, chart] if chart is not None else text


demo = gr.ChatInterface(
    respond,
    title="Ask the Data: homicidios intencionales en Ecuador (2014 – ago 2026)",
    description="Preguntas en español sobre los datos abiertos del Ministerio del Interior. "
                "Cada respuesta muestra el SQL que se ejecutó, para que se pueda verificar.",
    examples=["¿Cuántos homicidios hubo en Durán en 2023?",
              "¿Cómo evolucionaron los homicidios en Manabí entre 2019 y 2025?",
              "Compara los homicidios de Machala y Manta en 2023",
              "¿Qué se considera sicariato?"],
    run_examples_on_click=True,
    cache_examples=False,
)

if __name__ == "__main__":
    demo.launch(share="--share" in sys.argv)
