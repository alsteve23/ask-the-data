"""Gradio chat over the agent (R13). Usage: python src/app.py [--share]"""
import sys

import gradio as gr

from agent import ask


def respond(message: str, history: list, request: gr.Request) -> str:
    # One conversation per browser session, so follow-ups ("¿y en Guayas?") use the memory.
    r = ask(message, thread_id=request.session_hash)
    sql = "\n\n".join(f"```sql\n{q}\n```" for q in r["sql"] if q != "lookup_dictionary")
    trace = f"Ruta: `{r['route']}` · {r['llm_calls']} llamadas al LLM · {r['latency_s']} s"
    return f"{r['answer']}\n\n---\n{trace}" + (f"\n\nSQL ejecutado:\n{sql}" if sql else "")


demo = gr.ChatInterface(
    respond,
    title="Ask the Data: homicidios intencionales en Ecuador (2014 – ago 2026)",
    description="Preguntas en español sobre los datos abiertos del Ministerio del Interior. "
                "Cada respuesta muestra el SQL que se ejecutó, para que se pueda verificar.",
    examples=["¿Cuántos homicidios hubo en Durán en 2023?",
              "¿Cómo evolucionaron los homicidios en Manabí entre 2019 y 2025?",
              "Compara Quito y Cuenca en 2024",
              "¿Qué se considera sicariato?"],
    run_examples_on_click=True,
    cache_examples=False,
)

if __name__ == "__main__":
    demo.launch(share="--share" in sys.argv)
