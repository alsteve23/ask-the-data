# Plan de trabajo

Entrega final: **jue 3 dic 2026**. Si el profesor pide cambios al proposal, se ajusta este plan.

La idea es que cada uno avance a su ritmo sin esperar al otro. Para eso, las dos mitades solo se tocan en **dos contratos** (abajo). Mientras se respeten, cada uno puede trabajar con datos o funciones falsas hasta que llegue la parte real.

## Contratos (se acuerdan antes de empezar)

**1. La función que conecta el agente con la evaluación** (`src/agent.py`):

```python
def ask(question: str, thread_id: str) -> dict:
    # {"answer": str, "sql": list[str], "route": str, "rows": list[dict], "latency_s": float}
```

- `route` es una de: `lookup`, `trend`, `comparison`, `methodology`, `out_of_scope`.
- `sql` es una lista porque una comparación corre una consulta por lugar.
- Hasta que el agente exista, Felipe puede probar la evaluación con un `ask()` falso que devuelva valores fijos.

**2. El modelo se elige con una variable de entorno:** `MODEL=qwen2.5:14b` (o `:7b`, `:3b`). Así el mismo código corre en la PC de Steve con el 3B y en Colab con el 14B.

## Steve: datos y agente (`src/`)

- [ ] **Base de datos** `src/build_db.py`: Excel crudos → `homicidios.db` (SQLite).
  - Tabla `homicidios` (11 campos más los derivados: año, mes, grupos de arma, motivo y edad) y tabla `poblacion` (cantón, año).
  - Verificar el total (45.497 registros) y que 2026 llegue solo hasta agosto.
  - `docs/schema.md`: columnas, valores posibles y advertencias. Esto va dentro de los prompts.
- [ ] **Tools:** `run_sql` (conexión de solo lectura, solo agregados, con límite de filas), tasa por 100 mil, gráfico y consulta del diccionario.
- [ ] **Grafo base:** router + chequeo de relevancia (AND) → SQL → respuesta. Bucle de reparación (máximo 2 intentos). Memoria con checkpointer por `thread_id`.
- [ ] **Comparaciones en paralelo:** planner → `Send` (una rama por lugar) → nodo que une.
- [ ] **Prompts por ruta** con el esquema y ejemplos resueltos.
- [ ] **Interfaz Gradio** (`app.py`) sobre `ask()`.

## Felipe: modelo y evaluación (`notebooks/`, `eval/`)

- [ ] **Colab / Ollama** `notebooks/colab.ipynb`: instalar Ollama, bajar `qwen2.5:14b` y `:7b`, clonar el repo.
  - Medir memoria (GB), tokens por segundo y si el tool calling funciona con una tool de prueba, en los dos modelos.
  - Si el 14B no cabe o va muy lento: probar Kaggle (plan B) y avisar, porque cambia la comparación.
- [ ] **50 preguntas** `eval/questions.csv`: 20 lookup, 10 trend, 10 comparison, 5 methodology y 5 out of scope.
  - Columnas: `id, question, route, gold, follow_up_of` (para probar la memoria, por ejemplo "¿y en Guayas?").
- [ ] **Respuestas gold en pandas** `eval/gold.py`, calculadas **directo desde los Excel crudos, sin usar `homicidios.db`**. Así, si la base tiene un error, la evaluación lo detecta en vez de copiarlo.
- [ ] **Evaluación** `eval/run_eval.py`: corre `ask()` sobre las 50 preguntas y guarda un CSV por modelo.
  - Métricas: exactitud, % de SQL válido, exactitud del routing, latencia (mediana y p90) y speedup del paralelo frente al secuencial en las comparaciones.
- [ ] **McNemar 14B vs 7B** (respaldo: 7B con y sin la reparación del SQL).

## Los dos (al final)

- [ ] Correr la evaluación completa en Colab con el agente real.
- [ ] Informe / presentación: cada uno escribe la parte que construyó.
- [ ] Demo en Gradio con `share=True`.

## Cómo trabajamos en git

- Cada uno trabaja en su carpeta (`src/` o `eval/` y `notebooks/`), así casi no hay conflictos.
- Una rama por tarea (`feat/build-db`, `feat/gold`, …) y un PR a `main`. El otro le da un vistazo rápido antes de mergear.
- Si alguien necesita cambiar un contrato, avisa antes de hacerlo.
- No se suben `.db`, `.env` ni modelos.
