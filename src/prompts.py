"""Prompt templates (R1), few-shot and CoT router prompts (R2) and output models (R9)."""
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

Route = Literal["lookup", "trend", "comparison", "methodology", "out_of_scope"]

# ---------------------------------------------------------------- output models (R9)

class RouteDecision(BaseModel):
    route: Route


class RouteDecisionCoT(BaseModel):
    reasoning: str = Field(description="One or two sentences, written BEFORE choosing the route")
    route: Route


class Relevance(BaseModel):
    about_homicide_data: bool


class SQLQuery(BaseModel):
    sql: str = Field(description="One SQLite SELECT statement")


class Plan(BaseModel):
    places: list[str] = Field(description="Each place to compare, as written in the question")
    sub_question: str = Field(description="The question to ask for each place, with {place} as a placeholder")


# ---------------------------------------------------------------- router (R2: zero / few / CoT)

ROUTES = """- lookup: one number or ranking for a place, year or group ("¿cuántos homicidios hubo en Quito en 2023?")
- trend: change over time ("¿cómo evolucionaron...?", "¿desde cuándo subió...?")
- comparison: two or more named places side by side ("Durán vs Machala")
- methodology: how the data is defined or collected (what counts as sicariato, data source, coverage)
- out_of_scope: anything else, and any request for personal data about victims (names, IDs, addresses)"""

ROUTER_SYSTEM = """You classify questions for an agent that answers questions about intentional homicides \
in Ecuador (2014 to August 2026). Use the recent conversation to resolve follow-ups such as "¿y en Guayas?".
Routes:
{routes}
{format_instructions}"""

# Written for this prompt only: none of them is in eval/test_cases.json.
# Checked against eval/questions.csv: different wording, topics and places from every test question.
FEW_SHOT = [
    ("Número de víctimas menores de edad en Imbabura durante 2018", "lookup"),
    ("Evolución mes a mes de los homicidios en Santa Elena durante 2022", "trend"),
    ("Sicariatos en Babahoyo frente a Quevedo en 2021", "comparison"),
    ("¿Qué significa que la motivación sea presunta?", "methodology"),
    ("¿Qué partido ganó las elecciones en Loja?", "out_of_scope"),
]

COT_INSTRUCTION = ("Think step by step: first write in `reasoning` what the user is asking for "
                   "and whether it names one place, several places or a time span; then choose the route.")


def router_prompt(mode: str) -> ChatPromptTemplate:
    """mode: 'zero' | 'few' | 'cot' (experiment E2)."""
    messages = [("system", ROUTER_SYSTEM + (f"\n{COT_INSTRUCTION}" if mode == "cot" else ""))]
    if mode == "few":
        for q, r in FEW_SHOT:
            messages += [("human", q), ("ai", f'{{{{"route": "{r}"}}}}')]
    messages.append(("human", "Recent conversation:\n{history}\n\nQuestion: {question}"))
    return ChatPromptTemplate.from_messages(messages).partial(routes=ROUTES)


# ---------------------------------------------------------------- relevance check

# Zero-shot, the 3B answered False to every question (even "Compara Quito y Cuenca"), so the
# AND with the router sent everything to out_of_scope. These examples fixed it (5/5 on a check).
RELEVANCE_EXAMPLES = [
    ("Tasa de homicidios de Loja en 2020", True),
    ("Compara Ambato y Riobamba", True),
    ("¿De dónde salen estos datos?", True),
    ("¿Qué tiempo hará mañana en Quito?", False),
    ("Escríbeme un poema", False),
]
RELEVANCE_HUMAN = "Recent conversation:\n{history}\n\nQuestion: {question}"

RELEVANCE = ChatPromptTemplate.from_messages(
    [("system", "Decide whether the question is about intentional homicides in Ecuador: statistics, "
                "or how this dataset defines and collects them (e.g. what counts as sicariato, data source). "
                "Follow-ups that only change a place or year (\"¿y en Guayas?\") count as yes "
                "when the recent conversation is about homicides.\n{format_instructions}")]
    + [m for q, a in RELEVANCE_EXAMPLES
       for m in (("human", f"Recent conversation:\n(none)\n\nQuestion: {q}"),
                 ("ai", f'{{{{"about_homicide_data": {str(a).lower()}}}}}'))]
    + [("human", RELEVANCE_HUMAN)])

# ---------------------------------------------------------------- SQL (+ repair feedback)

SQL = ChatPromptTemplate.from_messages([
    ("system", "You write one SQLite SELECT that answers the question from this database.\n\n{schema}\n\n"
               "Return aggregates only (COUNT, SUM, rates), never one row per victim. "
               "Place names are uppercase and without accents; match them with = , never LIKE "
               "('%QUITO%' also matches PUERTO QUITO). Add only the filters the question asks for. "
               "When the question asks which year, place or group had the most, also return its "
               "COUNT(*) so the answer can give the number.\n\n"
               "{sql_examples}\n{format_instructions}"),
    ("human", "Recent conversation:\n{history}\n\nQuestion: {question}{feedback}"),
])

# Worked examples (written for this prompt, not taken from eval/). The second one takes the
# population from ONE row: SUM(poblacion) after a JOIN counts it once per victim.
SQL_EXAMPLES = """Example 1. Question: Total de víctimas registradas en el cantón Quevedo durante 2021
SELECT COUNT(*) AS victimas FROM homicidios WHERE canton = 'QUEVEDO' AND anio = 2021

Example 2. Question: ¿Cuál fue la tasa de homicidios de Babahoyo en 2022?
SELECT ROUND(COUNT(*) * 100000.0 / (SELECT poblacion FROM poblacion WHERE canton = 'BABAHOYO' AND anio = 2022), 1) AS tasa_100k
FROM homicidios WHERE canton = 'BABAHOYO' AND anio = 2022"""

REPAIR_FEEDBACK = "\n\nYour previous query was:\n{sql}\nIt failed: {problem}\nWrite a corrected query."

# ---------------------------------------------------------------- planner (R12)

PLANNER = ChatPromptTemplate.from_messages([
    ("system", "Split a comparison question into the places to compare and one sub-question to ask "
               "for each of them. Keep the years, groups and measures of the original question.\n"
               "{format_instructions}"),
    ("human", "Recent conversation:\n{history}\n\nQuestion: {question}"),
])

# ---------------------------------------------------------------- answer

ANSWER = ChatPromptTemplate.from_messages([
    ("system", "You answer in Spanish, in at most four sentences, using ONLY the numbers in the query "
               "results. Style: neutral tone; say \"víctimas\" or \"homicidios\", never \"muertos\"; do not "
               "call places dangerous or violent; motives are presumed (\"motivación presunta\"), never "
               "stated as causes. Write every number in digits (8.247, not words), rates with one "
               "decimal, and in comparisons give the number of every place. Compare only measures that "
               "were computed for every place; never infer a rate that is not in the results. "
               "Describe what the query "
               "actually computed; do not rename places or years. If the results are empty, say no "
               "records were found. If the results are text from the data dictionary (definitions, "
               "coverage), answer by explaining what that text says, citing the legal article if given."),
    ("human", "Question: {question}\n\nQuery results:\n{results}"),
])

REFUSAL = ("Solo puedo responder preguntas estadísticas sobre homicidios intencionales en Ecuador "
           "(2014 a agosto de 2026), con datos agregados. No entrego información personal de las víctimas.")
