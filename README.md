# Ask the Data

A LangGraph agent that answers questions (in Spanish) about intentional homicides in Ecuador, 2014–2026. Every answer shows the SQL it ran and the caveats of the data.

Final project for Intelligent Agents, Yachay Tech (Steve Tene, Felipe Quilumbango).

## Data (`data/raw/`)
| File | Source |
|---|---|
| `mdi_homicidiosintencionales_pm_2014_2025.xlsx` | Ministerio del Interior, *Homicidios Intencionales* (datosabiertos.gob.ec) |
| `mdi_homicidiosintencionales_pm_2026_enero_agosto.xlsx` | Same source; 2026 is partial (Jan–Aug) |
| `dd_2025.xlsx` | Official data dictionary |
| `Tabulado_cantonal_2010-2035_rev2024.xlsx` | INEC, cantonal population projections 2010–2035 (rev. 2024) |

`dd_historica.xlsx` (93 MB) is not versioned; download it from datosabiertos.gob.ec if needed.

## Stack
LangGraph + LangChain, Ollama (`qwen2.5:14b` / `qwen2.5:7b`), SQLite (read-only), Gradio.
