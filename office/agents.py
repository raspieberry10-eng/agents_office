"""Agent factory: an agent = role prompt | model | text parser (LangChain)."""
import os
import re
import time
from functools import lru_cache

from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI

from . import config


def make_model(name, key, base_url=config.BASE_URL):
    # each model has its own Groq limit, so each one gets its own pace
    limiter = InMemoryRateLimiter(requests_per_second=config.REQUESTS_PER_MINUTE / 60, max_bucket_size=2)
    extra = {}
    if "gpt-oss" in name:
        extra = {"reasoning_effort": "low"}  # fewer tokens per answer
    elif "qwen" in name:
        extra = {"max_tokens": 500, "reasoning_effort": "none"}  # free plan: under 1000 output tokens a minute
    if name == config.CODING_LEAD:  # paid: a cap on the answer keeps the cost of one call small
        extra = {"timeout": 60, "max_tokens": 4000, "extra_body": {"reasoning": {"effort": "low"}}}
    if name in config.PAID_BACKUPS:
        extra = {"timeout": 60, "max_tokens": 2000}
    if name.endswith(":free"):
        extra = {"timeout": 90}  # some free models are slow; give up and try the next one
    return ChatOpenAI(model=name, base_url=base_url, api_key=key, rate_limiter=limiter,
                      max_retries=1, **extra)


def make_claude():
    """Claude through Anthropic's own library, used like the other models."""
    import anthropic  # only needed when a Claude key is set
    client = anthropic.Anthropic(timeout=180, max_retries=2)

    def call(prompt):
        messages = prompt.to_messages()
        with client.messages.stream(
                model=config.CLAUDE_MODEL, max_tokens=32000,
                system="\n\n".join(m.content for m in messages if m.type == "system"),
                messages=[{"role": "user", "content": m.content} for m in messages if m.type != "system"]) as stream:
            reply = stream.get_final_message()
        if reply.stop_reason in ("refusal", "max_tokens"):
            raise ValueError(f"Claude stopped early: {reply.stop_reason}")
        return AIMessage("".join(block.text for block in reply.content if block.type == "text"))

    return RunnableLambda(call)


def claude(instructions):
    """An agent that only Claude answers: .invoke({"task": "..."}) -> text."""
    prompt = ChatPromptTemplate.from_messages([SystemMessage(content=instructions), ('human', '{task}')])
    return prompt | make_claude() | StrOutputParser()


def with_switching(models):
    """One model for the agents: when a model reaches its limit or fails in any way, carry on with the next one."""
    resting = {}  # model name -> time when it may be tried again

    def call(prompt):
        error = None
        # an answer that failed the checks is asked again from another model, not the same one
        retries = str(prompt).count(config.RETRY_MARK)
        for _ in range(4):
            ready = [m for m in models if resting.get(m[0], 0) <= time.time()]
            turn = retries % len(ready) if ready else 0
            for name, model in ready[turn:] + ready[:turn]:
                try:
                    answer = model.invoke(prompt)
                    if not remove_thinking(str(answer.content)):
                        raise ValueError("empty answer")
                    return answer
                except Exception as e:  # a limit, a bad key, no reply or an unreadable one: another model can still answer
                    status = getattr(e, "status_code", None)
                    long_rest = "per day" in str(e) or status in (401, 402, 403, 404)  # not over in half a minute
                    resting[name] = time.time() + (600 if long_rest else 30)
                    error = e
                    print(f"{name}: {type(e).__name__}, switching model", flush=True)
            wait = min(resting.values()) - time.time()
            if wait > 60:  # every model is out for the day
                break
            time.sleep(max(wait, 0) + 1)
        if error is not None and getattr(error, "status_code", None) not in (402, 413, 429):
            raise error  # not a limit: report what really went wrong
        raise RuntimeError("429: every model is at its limit" + (" per day" if min(resting.values()) - time.time() > 60 else ""))

    return RunnableLambda(call)


# the kinds of model the Owner can tick before a run
GROUPS = {"gpt": "gpt-oss and Qwen (Groq, free)", "llama": "Llama (OpenRouter, paid)",
          "free": "Other free models (OpenRouter)"}


def model_groups():
    """The kinds that can be used with the keys that are set."""
    has_backup = bool(os.environ.get(config.BACKUP_KEY_ENV))
    return {key: name for key, name in GROUPS.items()
            if key == "gpt" or has_backup and (key == "free" or config.PAID_BACKUPS)}


@lru_cache(maxsize=32)
def get_llm(coding=False, fast=False, lead=False, long=False, use=()):
    key = os.environ.get(config.API_KEY_ENV)
    if not key:
        raise RuntimeError(f"Set the {config.API_KEY_ENV} environment variable first.")
    groq = [(name, make_model(name, key)) for name in (config.CODING_GROQ if coding else config.MODELS)
            if not (long and "qwen" in name)]  # its answers are cut at 500 tokens: too short for a long one
    backup_key = os.environ.get(config.BACKUP_KEY_ENV)
    paid_claude = ([(config.CLAUDE_MODEL, make_claude())]
                   if coding and config.CLAUDE_MODEL and os.environ.get("ANTHROPIC_API_KEY") else [])
    if not backup_key:
        return with_switching(paid_claude + groq)
    free = [(name, make_model(name, backup_key, config.BACKUP_URL))
            for name in (config.CODING_MODELS if coding else config.BACKUP_MODELS)]
    order = free + groq if coding and not fast else groq + free
    if config.PAID_BACKUPS and not coding:  # after Groq, before the free ones that are often busy
        paid = [(name, make_model(name, backup_key, config.BACKUP_URL)) for name in config.PAID_BACKUPS]
        order = groq + paid + free
    if lead and config.CODING_LEAD:
        order = [(config.CODING_LEAD, make_model(config.CODING_LEAD, backup_key, config.BACKUP_URL))] + order
    if use:  # the ticked kinds answer first; the others stay behind them, so a run never stops for a limit
        mine = {name for name, _ in groq}
        kind = lambda name: "gpt" if name in mine else "llama" if name in config.PAID_BACKUPS else "free"
        order = sorted(order, key=lambda model: kind(model[0]) not in use)
    return with_switching(paid_claude + order)  # Claude, where it is used, is not one of the ticked kinds


def remove_thinking(text):
    """Some models write their reasoning inside <think> tags; keep only the answer."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def make_agent(role, style="Answer in 2 short bullets.", coding=False, fast=False, lead=False, long=False, use=()):
    """Return a runnable: .invoke({"task": "..."}) -> text answer."""
    # the instructions are passed as a ready message, so braces in them (JSON examples) stay as written
    prompt = ChatPromptTemplate.from_messages(
        [SystemMessage(content=f'You are the {role}. {style}{config.RULES}'), ('human', '{task}')])
    return prompt | get_llm(coding, fast, lead, long, use) | StrOutputParser() | remove_thinking
