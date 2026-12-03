## Table `homicidios` (one row per victim, Jan 2014 – Aug 2026, 45,497 rows)
| column | type | values |
|---|---|---|
| fecha | TEXT | 'YYYY-MM-DD' |
| anio | INTEGER | 2014–2026 |
| mes | INTEGER | 1–12 |
| codigo_provincia | TEXT | '01'–'24' |
| provincia | TEXT | uppercase, no accents: 'GUAYAS', 'MANABI', 'LOS RIOS', 'SANTO DOMINGO DE LOS TSACHILAS' |
| codigo_canton | TEXT | 4 digits, e.g. '0901' |
| canton | TEXT | uppercase, no accents: 'GUAYAQUIL', 'DURAN', 'MACHALA' |
| tipo_muerte | TEXT | 'ASESINATO', 'HOMICIDIO', 'FEMICIDIO', 'SICARIATO' |
| arma | TEXT | 'ARMA DE FUEGO', 'ARMA BLANCA', 'ARMA CONTUNDENTE', 'CONSTRICTORA', 'SUSTANCIAS', 'OTROS' |
| presunta_motivacion | TEXT | 'DELINCUENCIA COMÚN', 'VIOLENCIA COMUNITARIA', 'VIOLENCIA INTRAFAMILIAR', 'TRANSNACIONAL', 'TERRORISMO', 'VIOLENCIA SEXUAL', 'PSICOPATOLOGÍAS', 'SIN_DATO' |
| edad | REAL | years; NULL if unknown |
| grupo_edad | TEXT | '0-17', '18-29', '30-44', '45-64', '65+', 'SIN_DATO' |
| sexo | TEXT | 'HOMBRE', 'MUJER', 'NO DETERMINADO' |
| area_hecho | TEXT | 'URBANO', 'RURAL', 'SIN_DATO' |

## Table `poblacion` (INEC projection at June 30, 2010–2035)
| column | type | values |
|---|---|---|
| codigo_canton | TEXT | joins `homicidios.codigo_canton` |
| canton, provincia | TEXT | same spelling as `homicidios` |
| anio | INTEGER | 2010–2035 |
| poblacion | INTEGER | inhabitants |

## Rules
- Every row is an intentional homicide: the four `tipo_muerte` values are its legal sub-types. "Homicidios", "homicidios intencionales", "víctimas" or "muertes violentas" mean all rows: filter `tipo_muerte` only when the question names a sub-type (e.g. femicidios, sicariatos). A sub-type is a `tipo_muerte` value, not a motive: femicidios = `tipo_muerte = 'FEMICIDIO'`, never `presunta_motivacion`.
- Count victims with `COUNT(*)`. Rate per 100,000 = `COUNT(*) * 100000.0 / population`, where population is a scalar subquery on `poblacion` for the same place and `anio`. Never `SUM(poblacion)` after joining `homicidios`: it adds the population once per victim. Province population: `SELECT SUM(poblacion) FROM poblacion WHERE provincia = ... AND anio = ...`.
- Canton names repeat across provinces ('BOLIVAR', 'OLMEDO'): group by `codigo_canton`, not by `canton`.
- 2026 only covers January–August: never compare its total with full years; compare the same months instead.
- `presunta_motivacion` is a *presumed* motive recorded by the police, not a proven cause.
- Five small cantons (Oña, Marcabelí, Yacuambi, San Cristóbal, Isabela) recorded no homicides in 2014–2026 and have no row in `poblacion`.
- A city name means its canton: `canton = 'QUITO'`, not `provincia = 'QUITO'` (Quito's province is PICHINCHA, Guayaquil's GUAYAS, Cuenca's AZUAY). Use `provincia` only when the question says provincia or names a province.
- Match place names with `=`, never `LIKE` ('%QUITO%' also matches 'PUERTO QUITO').
