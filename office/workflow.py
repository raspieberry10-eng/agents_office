"""The whole office as one LangChain chain: CEO plans -> departments in parallel -> CEO reports."""
from langchain_core.exceptions import OutputParserException
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.runnables import RunnableLambda, RunnableParallel, RunnablePassthrough

from .agents import make_agent
from .config import HEADS, SPECIALISTS


def build_office(emit):
    """Return a chain: .invoke({"objective": "..."}). `emit(event)` is told when each agent starts and ends."""

    def step(step_id, agent, ask, result=lambda state, answer: answer):
        """One agent as a chain step: ask(state) builds its input, result(state, answer) its output."""
        def run(state):
            emit({"id": step_id, "status": "start"})
            out = result(state, agent.invoke({"task": ask(state)}))
            emit({"id": step_id, "status": "done", "out": out})
            return out
        return RunnableLambda(run)

    # 1. CEO writes one task per department
    def to_tasks(state, answer):
        try:
            tasks = JsonOutputParser().parse(answer)
        except OutputParserException:  # CEO did not return valid JSON: give everyone the objective
            tasks = {}
        tasks = tasks if isinstance(tasks, dict) else {}
        return {role: str(tasks.get(role, state["objective"])) for role in HEADS}

    roles = "; ".join(f"{k} = {v}" for k, v in HEADS.items())
    plan = step("PLAN",
                make_agent("CEO", "Reply ONLY with JSON mapping each of these roles to one specific task sentence "
                                  f"fitting that role: {roles}. No markdown."),
                lambda s: f"Objective: {s['objective']}",
                to_tasks)

    # 2. in each department the specialists work one after another, then the head answers
    def specialist(sid):
        name, head_role, job = SPECIALISTS[sid]
        return step(sid,
                    make_agent(f"{name}, reporting to the {head_role} (your job: {job})"),
                    lambda s: f"Overall goal: {s['objective']}\nDepartment task: {s['tasks'][head_role]}\n"
                              f"Teammate notes: {s['notes'] or 'none'}",
                    lambda s, answer: answer)

    def department(role):
        chain = RunnablePassthrough.assign(notes=lambda s: "")
        for sid, (name, head_role, _) in SPECIALISTS.items():
            if head_role == role:
                add_note = RunnableLambda(lambda s, name=name: f"{s['notes']}{name}: {s['latest']}\n")
                chain = (chain
                         | RunnablePassthrough.assign(latest=specialist(sid))
                         | RunnablePassthrough.assign(notes=add_note))
        return chain | step(role,
                            make_agent(HEADS[role]),
                            lambda s: f"Overall goal: {s['objective']}\nYour task from the CEO: {s['tasks'][role]}\n"
                                      f"Your specialists' notes: {s['notes'] or 'none'}")

    # 3. CEO merges the department answers into a short report for the owner
    report = step("REPORT",
                  make_agent("CEO", "Write the report to the owner as exactly 5 bullets, one per department in this "
                                    "order: COO, CFO, CSO, CTO, CMO. Start each bullet with the role in bold. Max 20 "
                                    "words per bullet, simple words. Then one last bullet starting with "
                                    "**Needs from you:** listing the 3 most important missing inputs."),
                  lambda s: f"Objective: {s['objective']}\nDepartment answers: {s['reports']}")

    return (RunnablePassthrough.assign(tasks=plan)
            | RunnablePassthrough.assign(reports=RunnableParallel({role: department(role) for role in HEADS}))
            | report)
