"""LCEL chains: structured steps (R3, R9), parallel classification (R4) and the simple chain of E3."""
import json

from langchain_core.output_parsers import PydanticOutputParser, StrOutputParser
from langchain_core.runnables import RunnableLambda, RunnableParallel

import prompts as P
from config import SCHEMA, WARNING_2026, llm
from tools import run_sql


def structured(prompt, node: str, model, seed: int = 0, options: dict | None = None):
    """prompt | llm | parser (R3). Ollama constrains decoding to the JSON schema and the
    Pydantic parser validates the result (R9); a small model needs both."""
    parser = PydanticOutputParser(pydantic_object=model)
    chat = llm(node, seed, options, format=model.model_json_schema())
    return prompt.partial(format_instructions=parser.get_format_instructions()) | chat | parser


def classify_chain(router_mode: str = "few", seed: int = 0):
    """Router and relevance check run in parallel (R4); the question goes on only if both
    say it is in scope (an AND), otherwise it is out_of_scope."""
    router_model = P.RouteDecisionCoT if router_mode == "cot" else P.RouteDecision
    both = RunnableParallel(
        decision=structured(P.router_prompt(router_mode), "router", router_model, seed),
        relevance=structured(P.RELEVANCE, "relevance", P.Relevance, seed),
    )
    return both | RunnableLambda(
        lambda r: r["decision"].route if r["relevance"].about_homicide_data else "out_of_scope")


def sql_chain(seed: int = 0, options: dict | None = None):
    return structured(P.SQL.partial(schema=SCHEMA, sql_examples=P.SQL_EXAMPLES), "sql", P.SQLQuery, seed, options)


def answer_chain(seed: int = 0):
    return P.ANSWER | llm("answer", seed) | StrOutputParser()


def format_results(results: list[dict]) -> str:
    """[{'sql':..., 'rows':[...]}] -> text for the answer prompt."""
    return "\n\n".join(f"SQL: {r['sql']}\nRows: {json.dumps(r['rows'], ensure_ascii=False)}"
                       for r in results)


def simple_chain(seed: int = 0, options: dict | None = None):
    """E3 baseline: question -> SQL -> run_sql -> answer. No router, planner, memory or repair."""
    def run(inputs: dict) -> dict:
        q = inputs["question"]
        sql = sql_chain(seed, options).invoke({"question": q, "history": "", "feedback": ""}).sql
        out = run_sql.invoke(sql)
        results = [{"sql": sql, "rows": out["rows"] if not out["error"] else [{"error": out["error"]}]}]
        text = answer_chain(seed).invoke({"question": q, "results": format_results(results)})
        return {"answer": f"{text}\n\n{WARNING_2026}", "sql": [sql], "rows": out["rows"], "route": None}
    return RunnableLambda(run)
