# Ask the Data

A LangGraph agent that answers questions (in Spanish) about intentional homicides in Ecuador, January 2014 – August 2026. Every answer shows the SQL it ran, so each number can be checked, and always states that 2026 is partial.

Final project for Intelligent Agents, Yachay Tech (Steve Tene, Felipe Quilumbango).

## Run it

Requirements: Python 3.11+ and [Ollama](https://ollama.com/download) running. The 7B model needs ~5 GB of GPU memory (free Colab T4 works); `qwen2.5:3b` runs on a 4 GB GPU or a CPU.

```bash
git clone https://github.com/alsteve23/ask-the-data.git && cd ask-the-data
ollama pull qwen2.5:7b
pip install -r requirements.txt
python src/build_db.py          # Excel files -> data/homicidios.db (~1 min)
python src/app.py               # chat UI at http://127.0.0.1:7860 (add --share for a public link)
```

Without the UI: `python src/graph.py "¿Cuántos homicidios hubo en Durán en 2023?" "¿y en Machala?"`.
To use another model, set `MODEL` (e.g. `MODEL=qwen2.5:3b`; in PowerShell `$env:MODEL="qwen2.5:3b"`).

## How it works

```
question ─► classify (RunnableParallel: router ‖ relevance check → AND)
              ├─ lookup / trend ─► write_sql ─► execute_sql ─┬─ error or 0 rows, < 2 retries ─► write_sql
              │                                               └─ ok ─► answer
              ├─ comparison ─► planner ─► Send: one SQL branch per place ─► answer
              ├─ methodology ─► lookup_dictionary ─► answer
              └─ out_of_scope ─► refuse
answer: neutral wording; the 2026 warning is appended in code
```

| File | Content |
|---|---|
| `src/build_db.py` | Builds the SQLite database: 45,497 victims (`homicidios`) and INEC population (`poblacion`). Place names are stored without accents |
| `docs/schema.md` | Schema and rules given to the SQL prompt |
| `src/config.py` | Model, temperature / top-p / top-k per node, the three E1 configurations |
| `src/tools.py` | `run_sql` (read-only SQLite, max 50 rows) and `lookup_dictionary` |
| `src/prompts.py` | Prompt templates, few-shot and CoT router prompts, Pydantic output models |
| `src/chains.py` | LCEL chains, parallel classification, simple chain (E3 baseline) |
| `src/graph.py` | LangGraph state, nodes and edges, memory per `thread_id`, `ask()` |
| `src/agent.py` | `ask(question, thread_id, config, seed, router_prompt, mode)` used by `eval/` |
| `src/app.py` | Gradio interface |

## Data (`data/raw/`)
| File | Source |
|---|---|
| `mdi_homicidiosintencionales_pm_2014_2025.xlsx` | Ministerio del Interior, *Homicidios Intencionales* (datosabiertos.gob.ec) |
| `mdi_homicidiosintencionales_pm_2026_enero_agosto.xlsx` | Same source; 2026 is partial (Jan–Aug) |
| `dd_2025.xlsx` | Official data dictionary |
| `Tabulado_cantonal_2010-2035_rev2024.xlsx` | INEC, cantonal population projections 2010–2035 (rev. 2024) |

The data has no names or ID numbers, and the agent only returns aggregates.
