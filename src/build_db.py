"""Builds data/homicidios.db (SQLite) from the raw Excel files.

Usage: python src/build_db.py [--keep-accents]

Place names are stored uppercase without accents ('MANABI', 'DURAN') so the LLM's
WHERE clauses match. --keep-accents keeps the raw Ministry names, only to reproduce the
failure documented in the report (the model writes 'MANABI' and gets 0 rows).
"""
import sys
import sqlite3
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "homicidios.db"

HOMICIDE_FILES = [
    "mdi_homicidiosintencionales_pm_2014_2025.xlsx",
    "mdi_homicidiosintencionales_pm_2026_enero_agosto.xlsx",
]
POP_FILE = "Tabulado_cantonal_2010-2035_rev2024.xlsx"
KEEP = ["fecha_infraccion", "codigo_provincia", "provincia", "codigo_canton", "canton",
        "tipo_muerte", "arma", "presunta_motivacion", "edad", "sexo", "area_hecho"]
# INEC name -> Ministry name, where they differ.
ALIASES = {"DISTRITO METROPOLITANO DE QUITO": "QUITO",
           "SANTO DOMINGO DE LOS TSACHILAS": "STO DGO DE LOS TSACHILAS"}
FULL_SANTO_DOMINGO = "SANTO DOMINGO DE LOS TSACHILAS"
AGE_BINS = [0, 18, 30, 45, 65, 200]
AGE_LABELS = ["0-17", "18-29", "30-44", "45-64", "65+"]


def norm(s: str) -> str:
    """'Sevilla De Oro' -> 'SEVILLA DE ORO', 'Manabí' -> 'MANABI'."""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = " ".join(s.upper().replace(".", " ").split())
    return ALIASES.get(s, s)


def load_homicides() -> pd.DataFrame:
    df = pd.concat([pd.read_excel(RAW / f, sheet_name=1, dtype=str) for f in HOMICIDE_FILES],
                   ignore_index=True)
    df["edad"] = pd.to_numeric(df["edad"], errors="coerce")  # unit is always years or SIN_DATO
    df = df[KEEP].copy()
    fecha = pd.to_datetime(df["fecha_infraccion"])
    df["fecha"] = fecha.dt.strftime("%Y-%m-%d")
    df["anio"] = fecha.dt.year
    df["mes"] = fecha.dt.month
    df["grupo_edad"] = pd.cut(df["edad"], AGE_BINS, right=False, labels=AGE_LABELS) \
        .astype(object).fillna("SIN_DATO")
    return df.drop(columns="fecha_infraccion")


def load_population(cantons: pd.DataFrame) -> pd.DataFrame:
    """Wide INEC sheets (one per province, cantons as rows, years as columns) -> long table."""
    sheets = pd.read_excel(RAW / POP_FILE, sheet_name=None, header=None)
    key = {(norm(r.provincia), norm(r.canton)): r for r in cantons.itertuples()}
    rows, unmatched = [], []
    for name, sh in sheets.items():
        if name == "Indice":
            continue
        hdr = sh.index[sh[2].astype(str).str.startswith("2010")][0]  # row with the years
        years = sh.loc[hdr, 2:].dropna().astype(int)
        body = sh.loc[hdr + 1:, [1, *years.index]].dropna(subset=[1])
        body = body[pd.to_numeric(body[2], errors="coerce").notna()]
        prov = norm(body.iloc[0, 0])  # first row is the province total
        for _, r in body.iloc[1:].iterrows():
            hit = key.get((prov, norm(r[1])))
            if hit is None:
                unmatched.append(f"{prov} / {r[1]}")
                continue
            for col, year in years.items():
                rows.append((hit.codigo_canton, hit.canton, hit.provincia, year, int(r[col])))
    if unmatched:  # expected: the 5 cantons with zero homicides in 2014-2026 (no Ministry code)
        print(f"Population rows without a matching canton ({len(unmatched)}):", unmatched)
    return pd.DataFrame(rows, columns=["codigo_canton", "canton", "provincia", "anio", "poblacion"])


def main():
    hom = load_homicides()
    cantons = hom[["codigo_canton", "canton", "provincia"]].drop_duplicates("codigo_canton")
    pop = load_population(cantons)
    if "--keep-accents" not in sys.argv:
        for t in (hom, pop):
            for col in ("provincia", "canton"):
                t[col] = t[col].map(norm).replace({"STO DGO DE LOS TSACHILAS": FULL_SANTO_DOMINGO})

    assert len(hom) == 45_497, len(hom)
    assert hom.loc[hom.anio == 2026, "mes"].max() == 8, "2026 should end in August"

    DB.unlink(missing_ok=True)
    with sqlite3.connect(DB) as con:
        hom.to_sql("homicidios", con, index=False)
        pop.to_sql("poblacion", con, index=False)
        con.execute("CREATE INDEX ix_hom ON homicidios (anio, codigo_canton)")
        con.execute("CREATE UNIQUE INDEX ix_pop ON poblacion (codigo_canton, anio)")
    print(f"{DB.name}: {len(hom)} homicides, {pop.codigo_canton.nunique()} cantons with population, "
          f"{len(cantons) - pop.codigo_canton.nunique()} cantons in homicides without population")


if __name__ == "__main__":
    main()
