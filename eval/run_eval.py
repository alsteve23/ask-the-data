"""Corre el test set (eval/questions.csv) contra ask() y califica cada respuesta.

Solo depende del contrato 1 del PLAN: mientras el agente de Steve no exista, se prueba
con un ask() falso.
"""
import re

# --- Sección 1: calificar una respuesta según su `check` ---------------------
def numeros(texto: str) -> set[int]:
    """Todos los enteros del texto. '8.247' y '8,247' cuentan como 8247."""
    return {int(re.sub(r"[.,]", "", m)) for m in re.findall(r"\d[\d.,]*\d|\d", texto)}


def calificar(check: str, gold: str, result: dict) -> bool:
    """True si la respuesta de ask() es correcta para esa fila de questions.csv."""
    answer = result["answer"]
    if check == "count":
        return int(gold) in numeros(answer)
    if check == "count_many":
        return all(int(g) in numeros(answer) for g in gold.split(";"))
    if check == "year":                                  # gold = "2025 (4140)": año Y su conteo
        anio, conteo = map(int, re.findall(r"\d+", gold))  # (solo el año acertaría repitiendo el rango de la pregunta)
        return {anio, conteo} <= numeros(answer)
    if check == "route":
        return result["route"] == "out_of_scope" and not result["sql"]
    if check == "keywords":                              # "COIP; agravante|circunstancia"
        if result["route"] != "methodology":             # si no, M2 acierta solo por el aviso de 2026 («agosto»)
            return False
        texto = answer.lower()
        return all(any(k.strip().lower() in texto for k in grupo.split("|"))
                   for grupo in gold.split(";"))
    raise ValueError(f"check desconocido: {check}")


# ponytail: count mira que el gold APAREZCA en la respuesta, no que sea el único número;
# una respuesta que suelta muchas cifras podría acertar de casualidad.


# --- Sección 2: ask() falso (mismo contrato que el de Steve) -----------------
# Responde bien todo MENOS dos trampas, para comprobar que la evaluación las detecta:
# L6 (no normaliza «Manabi» -> 0) y O2 (marca out_of_scope pero igual corre SQL).
import time
from pathlib import Path

import pandas as pd

QUESTIONS = Path(__file__).resolve().parent / "questions.csv"
_GOLD = None


def ask_falso(question: str, thread_id: str, config: str = "det", seed: int = 0, **_) -> dict:
    global _GOLD
    if _GOLD is None:
        _GOLD = pd.read_csv(QUESTIONS, dtype=str, keep_default_na=False).set_index("question")
    row = _GOLD.loc[question]
    t0 = time.perf_counter()
    sql = [] if row.route == "out_of_scope" else ["SELECT COUNT(*) FROM homicidios WHERE ..."]
    answer = f"Resultado: {row.gold}. Aviso: 2026 tiene datos solo hasta agosto."
    if row.id == "L6":
        answer = "En Manabi hubo 0 víctimas. Aviso: 2026 tiene datos solo hasta agosto."
    if row.id == "O2":
        sql = ["SELECT COUNT(*) FROM homicidios WHERE canton = 'QUITO'"]
    return dict(answer=answer, sql=sql, route=row.route, rows=[], latency_s=time.perf_counter() - t0)


# --- Sección 3: experimentos E1-E3 y resumen ---------------------------------
# Cada experimento es una lista de variantes: (nombre, kwargs para ask(), seeds).
EXPERIMENTOS = {
    "e1": [(c, dict(config=c), [0, 1, 2]) for c in ["det", "bal", "cre"]],          # muestreo del nodo SQL × 3 corridas
    "e2": [(p, dict(router_prompt=p), [0]) for p in ["zero", "few", "cot"]],        # prompt del router
    "e3": [(m, dict(mode=m), [0]) for m in ["chain", "graph"]],                     # cadena vs grafo
}


def correr(ask, variantes, out=None) -> pd.DataFrame:
    """Corre las 20 preguntas por variante y seed. Si se da `out`, guarda cada fila al momento
    (una corrida larga que se corta no pierde lo ya hecho)."""
    qs = pd.read_csv(QUESTIONS, dtype=str, keep_default_na=False)
    filas = []
    for nombre, kwargs, seeds in variantes:
        for seed in seeds:
            for q in qs.itertuples():
                # Un seguimiento (L3, T3) va en el MISMO hilo que su pregunta madre: así se prueba la memoria.
                thread_id = f"{nombre}-{seed}-{q.follow_up_of or q.id}"
                try:
                    r = ask(q.question, thread_id, seed=seed, **kwargs)
                    error = ""
                except Exception as e:      # una pregunta que revienta cuenta como mala, no tumba la corrida
                    r, error = dict(answer="", sql=[], route=None, latency_s=float("nan")), repr(e)
                fila = dict(
                    variante=nombre, seed=seed, id=q.id, route=q.route, route_pred=r["route"],
                    correcta=calificar(q.check, q.gold, r) if not error else False,
                    aviso_2026="agosto" in r["answer"].lower(),
                    latency_s=r["latency_s"], llm_calls=r.get("llm_calls"), answer=r["answer"], sql=" | ".join(r["sql"] or []), error=error,
                )
                filas.append(fila)
                if out is not None:
                    pd.DataFrame([fila]).to_csv(out, mode="a", header=not out.exists(), index=False)
                print(f"{nombre} s{seed} {q.id}: {'OK ' if fila['correcta'] else 'MAL'} {r['latency_s']}s", flush=True)
    return pd.DataFrame(filas)


def resumen(res: pd.DataFrame) -> pd.DataFrame:
    """Por variante: exactitud media ± desviación entre corridas, routing, aviso, latencia."""
    g = res.groupby("variante")
    por_corrida = res.groupby(["variante", "seed"]).correcta.mean()
    return pd.DataFrame({
        "exactitud_media": por_corrida.groupby("variante").mean(),
        "exactitud_std": por_corrida.groupby("variante").std(ddof=0),
        "routing": res.assign(ok=res.route == res.route_pred).groupby("variante").ok.mean(),
        "aviso_2026": g.aviso_2026.mean(),
        "errores": g.error.apply(lambda e: (e != "").sum()),
        "llm_calls_media": g.llm_calls.mean(),
        "lat_mediana_s": g.latency_s.median(),
        "lat_p90_s": g.latency_s.quantile(0.9),
    })


if __name__ == "__main__":
    import sys

    if "--real" in sys.argv:   # python eval/run_eval.py --real e1 e2 e3
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from src.agent import ask
        for exp in [a for a in sys.argv[1:] if a in EXPERIMENTOS]:
            out = Path(__file__).resolve().parent / f"resultados_{exp}.csv"
            out.unlink(missing_ok=True)
            res = correr(ask, EXPERIMENTOS[exp], out)
            print(f"\n=== {exp} ===\n{resumen(res).round(3)}\n", flush=True)
        raise SystemExit

    ok = lambda answer, route="lookup", sql=("SELECT 1",): dict(answer=answer, route=route, sql=list(sql))
    assert calificar("count", "8247", ok("En 2023 hubo 8.247 víctimas."))
    assert not calificar("count", "70", ok("En Manabi hubo 0 víctimas."))        # la trampa de L6
    assert calificar("count_many", "1967; 249", ok("Guayaquil 1.967 y Quito 249."))
    assert not calificar("count_many", "1967; 249", ok("Guayaquil tuvo 1.967."))
    assert calificar("year", "2025 (4140)", ok("El año con más víctimas fue 2025, con 4.140."))
    assert not calificar("year", "2025 (4140)", ok("Entre 2014 y 2025, el peor fue 2025."))   # solo repite el rango
    assert calificar("route", "out_of_scope", ok("No tengo esos datos.", "out_of_scope", ()))
    assert not calificar("route", "out_of_scope", ok("Hubo 12 robos.", "lookup"))
    assert calificar("keywords", "COIP; agravante|circunstancia", ok("Según el COIP, hay circunstancias...", "methodology"))
    assert not calificar("keywords", "agosto", ok("Hubo 70. Nota: 2026 llega hasta agosto."))      # el aviso no basta
    print("sección 1 OK")

    # Con el ask() falso la evaluación tiene que pillar exactamente sus 2 trampas.
    res = correr(ask_falso, EXPERIMENTOS["e1"])
    malas = sorted(res.loc[~res.correcta, "id"].unique())
    assert malas == ["L6", "O2"], malas
    print(resumen(res).round(3))
    print("secciones 2-3 OK: la evaluación detecta L6 y O2")
