# Plan de trabajo

Entrega final: **jue 3 dic 2026**. Proposal **aprobado** el 25 nov; este plan ya incluye los comentarios del profesor.

## Comentarios del profesor (25 nov) y qué cambian

| Comentario | Cambio en el plan |
|---|---|
| Qwen2.5 **7B como modelo principal**, 14B como comparación opcional | `MODEL=qwen2.5:7b` por defecto. El 14B solo si sobra tiempo |
| Planificar **E1** (3 configuraciones × 3 corridas), **E2** (zero/few-shot/CoT en el router) y **E3** (cadena simple vs grafo) | Reemplazan la comparación 14B vs 7B. Ver "Experimentos" |
| Declarar **top-p/top-k por nodo**, no solo temperatura 0 | `NODE_OPTIONS` en un solo lugar del código, guardado en cada CSV de resultados |
| Tema sensible: cuidar el lenguaje y mostrar **siempre** la advertencia de 2026 parcial | La advertencia se agrega **en código** (no en el prompt) en todas las respuestas, y se mide. Pauta de estilo en el prompt de respuesta |

La idea es que cada uno avance a su ritmo sin esperar al otro. Para eso, las dos mitades solo se tocan en **dos contratos** (abajo). Mientras se respeten, cada uno puede trabajar con datos o funciones falsas hasta que llegue la parte real.

## Contratos

**1. La función que conecta el agente con la evaluación** (`src/agent.py`):

```python
def ask(question: str, thread_id: str,
        mode: str = "graph",          # "graph" | "chain"            (E3)
        router_prompt: str = "few",   # "zero" | "few" | "cot"       (E2)
        repair: bool = True,          # reparación del SQL on/off   (E1)
        seed: int = 0) -> dict:       # una por corrida: 0, 1, 2    (E1)
    # {"answer": str, "sql": list[str], "route": str, "rows": list[dict], "latency_s": float}
```

- `route` es una de: `lookup`, `trend`, `comparison`, `methodology`, `out_of_scope`. En `mode="chain"` no hay router y `route` vale `None`.
- `sql` es una lista porque una comparación corre una consulta por lugar.
- Hasta que el agente exista, Felipe puede probar la evaluación con un `ask()` falso que devuelva valores fijos.

**2. El modelo se elige con una variable de entorno:** `MODEL=qwen2.5:7b` (por defecto), `:3b` o `:14b`. El mismo código corre en la PC de Steve y en Colab.

**Parámetros de muestreo por nodo** (`src/config.py`), declarados explícitamente porque los valores por defecto de Ollama son `top_k=40` y `top_p=0.9`:

```python
NODE_OPTIONS = {  # el seed se toma de ask(..., seed)
    "router":    {"temperature": 0, "top_p": 1.0, "top_k": 1},
    "relevance": {"temperature": 0, "top_p": 1.0, "top_k": 1},
    "planner":   {"temperature": 0, "top_p": 1.0, "top_k": 1},
    "sql":       {"temperature": 0, "top_p": 1.0, "top_k": 1},
    "answer":    {"temperature": 0, "top_p": 1.0, "top_k": 1},
}
```

## Experimentos

Los tres usan las mismas 50 preguntas y las mismas métricas: exactitud contra el gold, % de SQL válido, exactitud del routing, latencia (mediana y p90) y % de respuestas con la advertencia de 2026 (debe ser 100 %).

**E1 · 3 configuraciones × 3 corridas** (seeds 0, 1 y 2; se reporta media ± desviación):

| Config | Modelo | Reparación del SQL |
|---|---|---|
| A | 7B | no |
| B | 7B | sí (configuración principal) |
| C | 3B | sí |
| (opcional) | 14B | sí, solo si sobra tiempo |

- A vs B mide el aporte de la reparación; B vs C, el del tamaño del modelo.
- McNemar sobre pares (A vs B, B vs C) con el voto de mayoría de las 3 corridas por pregunta.
- Con T = 0 se espera una varianza ≈ 0 entre corridas: se reporta como resultado de reproducibilidad.
- Costo: 3 × 3 × 50 = 450 preguntas, ~1,5–2 h de Colab.

**E2 · Prompt del router: zero-shot vs few-shot vs CoT** (7B, solo el router; 150 llamadas):
- Métrica: exactitud del routing contra la columna `route` de `questions.csv` (y matriz de confusión).
- Los ejemplos del few-shot se escriben **aparte** (5, uno por etiqueta), **nunca** a partir de las 50 preguntas de prueba.
- En CoT, el JSON schema tiene `reasoning` **antes** de `route`.

**E3 · Cadena simple vs grafo** (7B, config B):
- Cadena: un prompt → SQL → respuesta, sin router, ni paralelo, ni reparación (reutiliza `run_sql`).
- Grafo: el agente completo.
- Se comparan la exactitud y la latencia. El speedup del paralelo frente al secuencial en las comparaciones va como submétrica.

## Lenguaje y advertencias

- La advertencia "2026 tiene datos solo hasta agosto" la agrega el **nodo final en código**, en todas las respuestas.
- Pauta de estilo en el prompt de respuesta: tono neutro; "víctimas" u "homicidios", nunca "muertos"; no adjetivar los cantones ("el más peligroso"); el motivo es *presunto*, así que no se atribuyen causas.
- El mensaje de rechazo de out of scope (por ejemplo "dame los nombres") también debe ser respetuoso.

## Steve: datos y agente (`src/`)

- [ ] **Base de datos** `src/build_db.py`: Excel crudos → `homicidios.db` (SQLite).
  - Tabla `homicidios` (11 campos más los derivados: año, mes, grupos de arma, motivo y edad) y tabla `poblacion` (cantón, año).
  - Verificar el total (45.497 registros) y que 2026 llegue solo hasta agosto.
  - `docs/schema.md`: columnas, valores posibles y advertencias. Esto va dentro de los prompts.
- [ ] **Tools:** `run_sql` (conexión de solo lectura, solo agregados, con límite de filas), tasa por 100 mil, gráfico y consulta del diccionario.
- [ ] **`src/config.py`** con `NODE_OPTIONS`.
- [ ] **Grafo base:** router + chequeo de relevancia (AND) → SQL → respuesta con advertencia. Bucle de reparación (máximo 2 intentos, se apaga con `repair=False`). Memoria con checkpointer por `thread_id`.
- [ ] **Cadena simple** (`mode="chain"`) para E3.
- [ ] **Tres prompts del router** (zero, few, CoT) para E2, con los 5 ejemplos propios.
- [ ] **Comparaciones en paralelo:** planner → `Send` (una rama por lugar) → nodo que une.
- [ ] **Prompts por ruta** con el esquema, ejemplos resueltos y la pauta de estilo.
- [ ] **Interfaz Gradio** (`app.py`) sobre `ask()`.

## Felipe: modelo y evaluación (`notebooks/`, `eval/`)

- [ ] **Colab / Ollama** `notebooks/colab.ipynb`: instalar Ollama, bajar `qwen2.5:7b` y `:3b`, clonar el repo.
  - Medir memoria (GB), tokens por segundo y si el tool calling funciona con una tool de prueba.
  - El 14B solo al final y si sobra tiempo.
- [ ] **50 preguntas** `eval/questions.csv`: 20 lookup, 10 trend, 10 comparison, 5 methodology y 5 out of scope.
  - Columnas: `id, question, route, gold, follow_up_of` (para probar la memoria, por ejemplo "¿y en Guayas?").
- [ ] **Respuestas gold en pandas** `eval/gold.py`, calculadas **directo desde los Excel crudos, sin usar `homicidios.db`**. Así, si la base tiene un error, la evaluación lo detecta en vez de copiarlo.
- [ ] **Evaluación** `eval/run_eval.py`: corre `ask()` con los parámetros de cada experimento y guarda un CSV por configuración y corrida (incluye `MODEL`, `seed` y `NODE_OPTIONS`).
- [ ] **E1, E2 y E3:** tablas, McNemar y figuras.

## Orden y recortes

1. Hasta el ~28 nov: base de datos, `run_sql` y grafo base con el 7B. La cadena de E3 sale casi gratis de aquí.
2. E2 apenas exista el router (es barato).
3. E3 y después E1 (el más caro en Colab).
4. Si falta tiempo, se recorta en este orden: el 14B, la herramienta de gráficos y la ruta de metodología. **E1, E2 y E3 no se recortan.**

## Los dos (al final)

- [ ] Correr los tres experimentos en Colab con el agente real.
- [ ] Informe / presentación: cada uno escribe la parte que construyó.
- [ ] Demo en Gradio con `share=True`.

## Cómo trabajamos en git

- Cada uno trabaja en su carpeta (`src/` o `eval/` y `notebooks/`), así casi no hay conflictos.
- Una rama por tarea (`feat/build-db`, `feat/gold`, …) y un PR a `main`. El otro le da un vistazo rápido antes de mergear.
- Si alguien necesita cambiar un contrato, avisa antes de hacerlo.
- No se suben `.db`, `.env` ni modelos.
