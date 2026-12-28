"""Agent factory: an agent = role prompt | model | text parser (LangChain)."""
import os
from functools import lru_cache

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_openai import ChatOpenAI

from . import config


@lru_cache(maxsize=1)
def get_llm():
    key = os.environ.get(config.API_KEY_ENV)
    if not key:
        raise RuntimeError(f"Set the {config.API_KEY_ENV} environment variable first.")
    limiter = InMemoryRateLimiter(requests_per_second=config.REQUESTS_PER_MINUTE / 60, max_bucket_size=2)
    extra = {"reasoning_effort": "low"} if "gpt-oss" in config.MODEL else {}  # fewer tokens per answer
    return ChatOpenAI(model=config.MODEL, base_url=config.BASE_URL, api_key=key, rate_limiter=limiter,
                      max_retries=8, **extra)  # retries rate limits


def make_agent(role, style="Answer in 2 short bullets."):
    """Return a runnable: .invoke({"task": "..."}) -> text answer."""
    prompt = ChatPromptTemplate.from_messages(
        [("system", f"You are the {role}. {style}{config.RULES}"), ("human", "{task}")])
    return prompt | get_llm() | StrOutputParser()
