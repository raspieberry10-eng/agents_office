"""pip install -U langchain-openai ; set GROQ_API_KEY=... ; python demo.py"""
import os
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

llm = ChatOpenAI(model="openai/gpt-oss-20b", base_url="https://api.groq.com/openai/v1",
                 api_key=os.environ["GROQ_API_KEY"])
agent = lambda role: ChatPromptTemplate.from_messages(
    [("system", f"You are the {role}. Answer in 2 short bullets."), ("human", "{task}")]) | llm | StrOutputParser()

objective = "Launch an anatomy learning app"
reports = {r: agent(r).invoke({"task": f"Your part of: {objective}"}) for r in ["COO", "CFO", "CSO", "CTO", "CMO"]}
print(agent("CEO").invoke({"task": f"Write a 3-line report to the owner on '{objective}' from: {reports}"}))
