# Plan de trabajo

Entrega final: **jue 3 dic 2026** (repo + README, paper IEEE de 4–6 págs., video de 3–5 min y log de uso de IA). Defensa oral: la semana siguiente.

Este plan sigue la **especificación del proyecto** (`asignacion.md`). Reemplaza al del 25 nov: el test set baja a 20 casos y E1 pasa a ser de parámetros de inferencia. Del proposal aprobado se mantienen el 7B como modelo principal, el lenguaje neutro y la advertencia de 2026 en código.

## Requisitos → dónde se cumplen

| ID | Requisito | Dónde |
|---|---|---|
| R1 | ≥ 3 `ChatPromptTemplate` con rol system, variables y formato de salida | `prompts.py`: router, relevancia, SQL, respuesta |
| R2 | Few-shot o CoT | Router: 5 ejemplos propios (few) y variante CoT (`reasoning` antes de `route`) |
| R3 | Cadena LCEL secuencial | `chains.py`: `sql_prompt \| llm \| PydanticOutputParser(SQLQuery)` |
| R4 | `RunnableParallel` con ≥ 2 ramas combinadas | Router y chequeo de relevancia corren en paralelo y se combinan con un AND |
| R5 | Router con ≥ 3 rutas | Arista condicional: lookup, trend, comparison, methodology, out_of_scope |
| R6 | Memoria entre turnos | Checkpointer `MemorySaver` por `thread_id`; los turnos recientes entran al router ("¿y en Guayas?") |
| R7 | `StateGraph` tipado, ≥ 4 nodos, aristas condicionales, un bucle | `graph.py`: bucle de reparación del SQL (máx. 2 reintentos) |
| R8 | Tool | `run_sql` (SQLite de solo lectura, límite de filas) y consulta del diccionario |
| R9 | Salida estructurada validada | Pydantic: `RouteDecision`, `Relevance`, `SQLQuery` |
| R10 | Modelo open-weight | Qwen2.5 7B (Q4_K_M) vía Ollama; 3B en la PC de Steve para desarrollo |
| R11 | T, top-p y top-k por nodo, justificados | `config.py`: `NODE_OPTIONS`; justificación en el paper con E1 |
| R12 | Técnica avanzada | **Planner–executor**: en comparison, un planner separa los lugares y `Send` lanza una rama SQL por lugar; un nodo une los resultados |
| R13 | Interfaz (bonus) | Gradio (`app.py`) |

## Arquitectura

```
pregunta ─► classify (RunnableParallel: router ‖ relevancia → AND)
              ├─ lookup / trend ─► sql ─► run_sql ─┬─ error y reintentos < 2 ─► sql (repair)
              │                                     └─ ok ─► answer
              ├─ comparison ─► planner ─► Send(sql por lugar) ─► merge ─► answer
              ├─ methodology ─► dictionary ─► answer
              └─ out_of_scope ─► refuse
answer: redacta con lenguaje neutro y agrega EN CÓDIGO la advertencia de 2026 parcial
```

## Contratos

```python
def ask(question: str, thread_id: str,
        mode: str = "graph",          # "graph" | "chain"            (E3)
        router_prompt: str = "few",   # "zero" | "few" | "cot"       (E2)
        sql_options: str = "deterministic",  # "deterministic" | "balanced" | "creative" (E1)
        seed: int = 0) -> dict:
    # {"answer": str, "sql": list[str], "route": str | None, "rows": list[dict],
    #  "llm_calls": int, "latency_s": float}
```

- `llm_calls` es nuevo: E3 lo pide.
- El modelo se elige con `MODEL=qwen2.5:7b` (por defecto) o `qwen2.5:3b`.

## Parámetros por nodo (R11)

| Nodo | T | top-p | top-k | Por qué |
|---|---|---|---|---|
| router, relevancia, planner | 0 | 0.9 | 20 | Clasificación: una sola respuesta correcta |
| sql | 0 | 0.9 | 20 | Un token mal cambia el número. Lo confirma E1 |
| answer | 0.3 | 0.9 | 40 | Redacción: algo de variedad sin inventar cifras (los números vienen de las filas) |

## Experimentos (test set de 20 casos)

**Test set** `eval/test_cases.json`: 6 lookup, 4 trend, 4 comparison, 3 methodology, 3 out_of_scope. Incluye al menos un seguimiento de memoria ("¿y en Guayas?").
- Campos: `id, question, route, expected, follow_up_of`.
- `expected` se calcula en pandas **desde los Excel crudos** (`eval/gold.py`), sin usar `homicidios.db`, para que un error de la base se detecte.

**E1 · Parámetros de inferencia del nodo SQL** (7B; 3 configuraciones × 3 corridas):

| Config | T | top-p | top-k |
|---|---|---|---|
| Determinista | 0.1 | 0.9 | 20 |
| Balanceada | 0.6 | 0.9 | 40 |
| Creativa | 1.0 | 0.95 | 100 |

Se reporta la exactitud (media ± desviación) y la **consistencia**: el % de preguntas con la misma respuesta en las 3 corridas.

**E2 · Prompting del router:** zero-shot vs few-shot vs CoT. Se reportan la exactitud del routing, la latencia media y la matriz de confusión.

**E3 · Estrategias de agente:** cadena simple (prompt → SQL → respuesta, sin router ni reparación) vs grafo. Se reportan la tasa de éxito, las llamadas al LLM y la latencia. Como submétrica, el aporte de la reparación (cuántas preguntas rescata).

**Fallo documentado:** los nombres con tildes (`build_db.py --keep-accents`). El modelo escribe `'MANABI'`, recibe 0 filas y responde "0". Se documentan la traza de nodos, la causa y el arreglo (normalizar en la base).

Todas las corridas guardan un CSV con `MODEL`, `seed` y los parámetros.

## Reparto (propuesta: confirmar con Felipe)

**Steve (`src/`):**
- [x] `build_db.py` + `docs/schema.md`
- [ ] `config.py`, `tools.py` (`run_sql`, diccionario)
- [ ] `prompts.py`, `chains.py` (cadena SQL, `RunnableParallel`, cadena simple de E3)
- [ ] `graph.py`: estado, nodos, router, reparación, planner + `Send`, memoria, advertencia
- [ ] `app.py` (Gradio) y README

**Felipe (`eval/`, `notebooks/`):**
- [ ] `eval/test_cases.json` (20 casos) y `eval/gold.py`
- [ ] `notebooks/colab.ipynb`: Ollama + `qwen2.5:7b`, clonar el repo, construir la base
- [ ] `eval/run_eval.py`: E1, E2 y E3 → CSV y tablas
- [ ] Traza del fallo documentado

**Los dos:** paper (cada uno escribe lo que construyó), video, log de uso de IA.

## Orden

1. **Mié 2 dic, noche:** el agente corre de punta a punta con el 3B en la PC (Steve). Test set y gold listos (Felipe).
2. **Jue 3 dic, mañana:** E1–E3 en Colab con el 7B y la traza del fallo.
3. **Jue 3 dic, tarde:** paper, video, README y log de IA.

**Si falta tiempo, se recorta en este orden:** la ruta de metodología (quedan 4 rutas, más de las 3 exigidas) y Gradio. Los requisitos R1–R12 y los experimentos E1–E3 no se recortan.

## Git

- Una rama por tarea y un PR a `main`.
- No se suben `.db`, `.env` ni modelos.
