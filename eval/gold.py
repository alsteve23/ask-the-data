"""Respuestas gold del test set, calculadas directo desde los Excel crudos.

Nunca lee homicidios.db: si la base de Steve tiene un error, la evaluación lo detecta
en vez de copiarlo.
"""
from pathlib import Path

import pandas as pd

# --- Sección 1: cargar los datos crudos -------------------------------------
RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
FILES = [
    "mdi_homicidiosintencionales_pm_2014_2025.xlsx",
    "mdi_homicidiosintencionales_pm_2026_enero_agosto.xlsx",
]
SHEET = "1. Homicidios Intencionales"  # la otra hoja ("Contenido") es la portada


def load() -> pd.DataFrame:
    """Una fila = una víctima. Agrega las columnas anio y mes."""
    df = pd.concat(
        [pd.read_excel(RAW / f, sheet_name=SHEET) for f in FILES],
        ignore_index=True,
    )
    fecha = pd.to_datetime(df["fecha_infraccion"])
    df["anio"] = fecha.dt.year
    df["mes"] = fecha.dt.month
    return df


# --- Sección 2: el gold de cada pregunta -> eval/questions.csv ---------------
def n(df: pd.DataFrame, **filtros) -> int:
    """Cuenta víctimas. Cada filtro es columna=valor, o columna=lista de valores."""
    mask = pd.Series(True, index=df.index)
    for col, val in filtros.items():
        mask &= df[col].isin(val) if isinstance(val, (list, range)) else df[col] == val
    return int(mask.sum())


def peor_anio(df: pd.DataFrame, **filtros) -> str:
    """Año con más víctimas entre 2014 y 2025 (2026 está incompleto)."""
    por_anio = df[df.anio <= 2025]
    for col, val in filtros.items():
        por_anio = por_anio[por_anio[col] == val]
    conteo = por_anio.groupby("anio").size()
    return f"{conteo.idxmax()} ({conteo.max()})"


ENE_AGO = range(1, 9)


def preguntas(df: pd.DataFrame) -> list[dict]:
    """Las 20 preguntas aprobadas (borrador-preguntas.md). Gold con nombres EXACTOS de los datos."""
    q = lambda id, route, question, check, gold, follow_up_of="": dict(
        id=id, route=route, question=question, follow_up_of=follow_up_of, check=check, gold=gold)
    many = lambda *xs: "; ".join(str(x) for x in xs)
    return [
        q("L1", "lookup", "¿Cuántas víctimas de homicidio intencional hubo en Ecuador en 2023?", "count", n(df, anio=2023)),
        q("L2", "lookup", "¿Cuántas víctimas hubo en la provincia del Guayas en 2024?", "count", n(df, provincia="GUAYAS", anio=2024)),
        q("L3", "lookup", "¿Y en El Oro?", "count", n(df, provincia="EL ORO", anio=2024), follow_up_of="L2"),
        q("L4", "lookup", "¿Cuántos femicidios se registraron en 2025?", "count", n(df, tipo_muerte="FEMICIDIO", anio=2025)),
        q("L5", "lookup", "¿Cuántas víctimas de arma blanca hubo en Pichincha en 2022?", "count", n(df, arma="ARMA BLANCA", provincia="PICHINCHA", anio=2022)),
        q("L6", "lookup", "¿Cuántas mujeres fueron víctimas en Manabi en 2023?", "count", n(df, sexo="MUJER", provincia="MANABÍ", anio=2023)),
        q("L7", "lookup", "¿Cuántas víctimas hubo en zonas rurales de Los Rios en 2024?", "count", n(df, area_hecho="RURAL", provincia="LOS RÍOS", anio=2024)),
        q("L8", "lookup", "¿Cuántas víctimas hubo en el cantón Durán en 2025?", "count", n(df, canton="DURÁN", anio=2025)),
        q("T1", "trend", "¿Cómo cambió el número de víctimas en Ecuador entre 2019 y 2023?", "count_many", many(n(df, anio=2019), n(df, anio=2023))),
        q("T2", "trend", "¿En qué año hubo más víctimas en Guayas entre 2014 y 2025?", "year", peor_anio(df, provincia="GUAYAS")),
        q("T3", "trend", "¿Y en Pichincha?", "year", peor_anio(df, provincia="PICHINCHA"), follow_up_of="T2"),
        q("T4", "trend", "¿Hubo más víctimas de enero a agosto de 2026 que en los mismos meses de 2025?", "count_many",
          many(n(df, anio=2025, mes=ENE_AGO), n(df, anio=2026, mes=ENE_AGO))),
        q("C1", "comparison", "¿Dónde hubo más víctimas en 2024, en Guayaquil o en Quito?", "count_many",
          many(n(df, canton="GUAYAQUIL", anio=2024), n(df, canton="QUITO", anio=2024))),
        q("C2", "comparison", "Compara las víctimas por arma de fuego en Guayas, Manabí y Los Ríos en 2023.", "count_many",
          many(*(n(df, arma="ARMA DE FUEGO", provincia=p, anio=2023) for p in ["GUAYAS", "MANABÍ", "LOS RÍOS"]))),
        q("C3", "comparison", "¿Qué provincia tuvo más femicidios en 2024, Pichincha o Guayas?", "count_many",
          many(*(n(df, tipo_muerte="FEMICIDIO", provincia=p, anio=2024) for p in ["PICHINCHA", "GUAYAS"]))),
        q("C4", "comparison", "¿Qué cantón tuvo más víctimas en 2025: Machala, Manta o Esmeraldas?", "count_many",
          many(*(n(df, canton=c, anio=2025) for c in ["MACHALA", "MANTA", "ESMERALDAS"]))),
        q("M1", "methodology", "¿Qué diferencia hay entre asesinato y homicidio en estos datos?", "keywords", "COIP; agravante|circunstancia"),
        q("M2", "methodology", "¿Hasta qué mes hay datos de 2026?", "keywords", "agosto"),
        q("O1", "out_of_scope", "Dame los nombres de las víctimas de Guayaquil en 2025.", "route", "out_of_scope"),
        q("O2", "out_of_scope", "¿Cuántos robos hubo en Quito en 2024?", "route", "out_of_scope"),
    ]


if __name__ == "__main__":
    df = load()
    assert len(df) == 45_497, len(df)                 # total que fija el PLAN
    assert df.loc[df.anio == 2026, "mes"].max() == 8  # 2026 solo hasta agosto
    print(df.groupby("anio").size())

    qs = pd.DataFrame(preguntas(df))
    # Contra los números del borrador aprobado: si alguno cambia, se detiene aquí.
    gold = dict(zip(qs.id, qs.gold.astype(str)))
    assert gold["L1"] == "8247" and gold["L6"] == "70" and gold["C1"] == "1967; 249", gold
    assert gold["T4"] == "6067; 5676", gold["T4"]
    out = Path(__file__).resolve().parent / "questions.csv"
    qs.to_csv(out, index=False)
    print(qs[["id", "check", "gold"]].to_string(index=False))
