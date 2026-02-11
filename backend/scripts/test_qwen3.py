import os
import sys
from pathlib import Path
from typing import Iterable, Tuple

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_community.utilities import SQLDatabase
from langchain_experimental.sql import SQLDatabaseChain


def load_env() -> None:
    project_root = Path(__file__).resolve().parents[2]
    backend_dir = Path(__file__).resolve().parents[1]
    for env_path in (project_root / ".env", backend_dir / ".env"):
        if env_path.exists():
            load_dotenv(env_path.as_posix())
            break


def normalize_key(value: str | None) -> str | None:
    if not value:
        return None
    return value.strip().strip('"').strip("'")


def build_messages(prompt: str) -> Iterable[Tuple[str, str]]:
    return [
        ("system", "You are a helpful assistant."),
        ("human", prompt),
    ]


def ensure_provider_env(provider: str) -> Tuple[bool, str | None]:
    key_map = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
        "google_genai": "GOOGLE_API_KEY",
        "huggingface": "HUGGINGFACEHUB_API_TOKEN",
        "azure_openai": "AZURE_OPENAI_API_KEY",
        "tongyi": "DASHSCOPE_API_KEY",
        "dashscope": "DASHSCOPE_API_KEY",
    }
    key_name = key_map.get(provider)
    # print(f"provider={provider} key_name={key_name}")
    if not key_name:
        return False, None
    api_key = normalize_key(os.getenv(key_name))
    # print(f"provider={provider} key_name={key_name} api_key={api_key}")
    if api_key:
        os.environ[key_name] = api_key
        return True, key_name
    return False, key_name


def get_sqlite_uri() -> str:
    backend_dir = Path(__file__).resolve().parents[1]
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))
    from app.db import ensure_schema, get_db_path

    ensure_schema()
    db_path = get_db_path()
    return f"sqlite:///{db_path.as_posix()}"


def main() -> int:
    load_env()

    provider = (os.getenv("LLM_PROVIDER") or "tongyi").lower()
    prompt = os.getenv("LLM_PROMPT", os.getenv("QWEN_PROMPT", "用一句话介绍Qwen3模型。"))
    model_name = os.getenv("LLM_MODEL", os.getenv("QWEN_MODEL", "qwen-plus"))
    base_url = os.getenv("LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    nl2sql_question = os.getenv("NL2SQL_QUESTION", "请给出 sample_sales 表中每月销售额。")

    ok, key_name = ensure_provider_env(provider)
    print(f"provider={provider} key_name={key_name} ok={ok}")
    if not ok and key_name:
        print(f"请先设置环境变量 {key_name}")
        return 1
    if not ok and not key_name:
        print(f"不支持的 LLM_PROVIDER: {provider}")
        return 1

    print(f"使用模型={model_name} provider={provider}")

    fallback_used = False
    try:
        model_provider = "openai" if provider in {"tongyi", "dashscope"} else provider
        llm = init_chat_model(model_name, model_provider=model_provider, base_url=base_url)
    except Exception as e:
        if provider in {"tongyi", "dashscope"}:
            from langchain_community.chat_models.tongyi import ChatTongyi

            llm = ChatTongyi(model=model_name)
            fallback_used = True
        else:
            print(f"模型初始化失败: {e}")
            return 2
    try:
        messages = build_messages(prompt)
        if fallback_used:
            print("init_chat_model 不支持该 provider，已回退到 ChatTongyi")
        ai_msg = llm.invoke(messages)
        response_meta = getattr(ai_msg, "response_metadata", {}) or {}
        model_used = response_meta.get("model_name", model_name)
        content = getattr(ai_msg, "content", ai_msg)
        print(f"[model={model_used}] {content}")
    except Exception as e:
        print(f"调用失败: {e}")
        return 2

    try:
        db_uri = get_sqlite_uri()
        db = SQLDatabase.from_uri(db_uri)
        try:
            db_chain = SQLDatabaseChain.from_llm(llm, db, verbose=True, return_intermediate_steps=True)
            result = db_chain.invoke({"query": nl2sql_question})
            sql = None
            if isinstance(result, dict):
                steps = result.get("intermediate_steps") or []
                sql = None
                for step in steps:
                    if isinstance(step, str) and "SQLQuery:" in step:
                        sql = step.split("SQLQuery:", 1)[1].strip()
                        break
                    if isinstance(step, dict):
                        sql = step.get("sql") or step.get("query") or sql
                output = result.get("result", result)
            else:
                output = result
            print(f"[nl2sql_input] {nl2sql_question}")
            if sql:
                print(f"[nl2sql_sql] {sql}")
            print(f"[nl2sql_output] {output}")
        except TypeError:
            db_chain = SQLDatabaseChain.from_llm(llm, db, verbose=True)
            output = db_chain.run(nl2sql_question)
            print(f"[nl2sql_input] {nl2sql_question}")
            print(f"[nl2sql_output] {output}")
        return 0
    except Exception as e:
        print(f"调用失败: {e}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
