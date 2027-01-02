"""The office as one LangChain chain:
CEO plans -> departments work in parallel (heads review) -> heads talk to each other -> CEO reports.
"""
import os
import time
from functools import partial
from concurrent.futures import ThreadPoolExecutor, TimeoutError as TooSlow

from langchain_core.exceptions import OutputParserException
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.runnables import RunnableLambda, RunnableParallel, RunnablePassthrough

from . import cloud, db, errors, marketing, mcp, research, roles
from .agents import make_agent
from .config import AGENT_JOBS, DELIVERABLES, DETAILED, HEADS, SPECIALISTS, WEBSITE_FACTS

CLAUDE_AGENTS = ("QA", "DB", "DEV")
MAX_MESSAGES = 3  # questions between departments in one run

# Vercel cuts a request off after 300 seconds, so online each stage must be over by its own second
STOP_AT = {"specialist": 190, "head": 225, "message": 235, "report": 262}
SHORT = "No answer in time: the AI models were too slow."


def parse_json(text):
    try:
        data = JsonOutputParser().parse(text)
    except OutputParserException:
        return {}
    return data if isinstance(data, dict) else {}


def can_message(sender, receiver):
    """Only department heads may talk across departments, and not to themselves."""
    return sender in HEADS and receiver in HEADS and sender != receiver


def specialist_task(objective, task, job, teammates, feedback=""):
    """What one specialist is asked. Teammates' notes are there to build on, not to copy."""
    return (f"Overall goal: {objective}\nDepartment task: {task}\n"
            f"Already covered by teammates (never repeat or reword any of it):\n{teammates}\n\n"
            f"Now do ONLY your own task, about {job}, and hand over the finished work, specific to "
            f"this goal.{feedback}")


def memory(objective):
    """The last few goals of this office, so it can build on what it did before. Empty if History was cleared."""
    try:
        goals = [r["goal"] for r in cloud.history()["runs"] if r["goal"] != objective]
    except Exception as e:
        errors.record("memory", e)
        return ""
    goals = list(dict.fromkeys(goals))[:5]
    if not goals:
        return ""
    return ("\nEarlier goals of this office (background only, the new objective comes first): "
            + "; ".join(g[:120] for g in goals))


def build_office(emit, run_id, chosen=None, studied="", use=()):
    """Return a chain: .invoke({"objective": "..."}). `emit(event)` is told what happens, as it happens.
    `chosen`: the specialists the Owner picked (None = all). `studied`: what the research said the goal needs."""
    staff = {sid: s for sid, s in SPECIALISTS.items() if chosen is None or sid in chosen}
    heads = {k: v for k, v in HEADS.items() if any(s[1] == k for s in staff.values())}  # only those with work
    extra = f"\nResearch on this goal (advice, not facts about the Owner's business): {studied}" if studied else ""
    started = time.time()
    agent_of = partial(make_agent, use=use)  # every agent of this run asks the ticked models first
    online = bool(os.getenv("VERCEL"))
    pool = ThreadPoolExecutor(24) if online else None

    def ask(agent, task, stage):
        """One model call. Online it is given up when the time of its stage is over."""
        if not online:
            return agent.invoke({"task": task})
        left = STOP_AT[stage] - (time.time() - started)
        if left <= 1:
            raise TooSlow()
        return pool.submit(agent.invoke, {"task": task}).result(timeout=left)

    jobs = mcp.jobs() if AGENT_JOBS else {}  # what the Owner once told each agent to do; remembered on the MCP memory server

    job_files = roles.files()

    def job_file(agent_id):
        return roles.note(job_files, agent_id)

    def standing(agent_id):
        return f"\nStanding job the Owner gave you, always follow it: {jobs[agent_id]}" if agent_id in jobs else ""

    goal = {}

    def work(step_id, agent, task, finished="COMPLETED", show=None, stage="specialist", spare=None):
        """One agent does one task; its status is recorded and shown."""
        emit({"id": step_id, "status": "start"})
        db.set_task(run_id, step_id, "IN_PROGRESS")
        answer = None
        for attempt in (1, 2):
            try:
                answer = ask(agent, task, stage)
                break
            except TooSlow:  # carry on, the run must reach its report
                db.log(run_id, step_id, "skipped", SHORT)
                break
            except Exception as e:
                errors.record(f"{step_id} (attempt {attempt})", e)
                if errors.fatal(e):
                    raise
                db.log(run_id, step_id, "error", e)
        if answer is None and spare is not None:
            answer = spare
        elif answer is None:  # carry on without this one
            answer, finished = SHORT, "FAILED"
        out = show(answer) if show else answer
        db.set_task(run_id, step_id, finished, result=str(out))
        roles.save_output(run_id, {"PLAN": "", "REPORT": "CEO"}.get(step_id, step_id), goal.get("text", ""), out)
        emit({"id": step_id, "status": "done", "out": out})
        return answer

    # 1. CEO writes one task per department
    def plan(state):
        goal["text"] = state["objective"]
        roles = "; ".join(f"{k} = {v}" for k, v in heads.items())
        ceo = agent_of("CEO", "Reply ONLY with JSON mapping each of these roles to one specific task sentence "
                                f"fitting that role: {roles}. No markdown.")

        def to_tasks(answer):
            tasks = parse_json(answer)
            return {role: str(tasks.get(role, state["objective"])) for role in heads}

        tasks = to_tasks(work("PLAN", ceo, f"Objective: {state['objective']}{extra}{memory(state['objective'])}{job_file('CEO')}{standing('CEO')}",
                              show=to_tasks, spare="{}"))
        for role in heads:
            db.set_task(run_id, role, "ASSIGNED")
        for sid in staff:
            db.set_task(run_id, sid, "PENDING")
        return tasks

    # 2. specialists work one after another; their head reviews, may send one back, and answers
    plans = {}  # the Marketing Plan, once its agent has written it

    def department(role):
        def run(state):
            objective, task = state["objective"], state["tasks"][role]
            members = {sid: s for sid, s in staff.items() if s[1] == role}
            notes = {}

            def all_notes():
                # shortened: every agent after this one reads them, and the free models take little text
                return "\n".join(f"{members[s][0]}: {n[:400]}" for s, n in list(notes.items())) or "none"

            def write_plan(sid):
                """The seventh marketing agent: it turns the others' notes into the Marketing Plan."""
                emit({"id": sid, "status": "start"})
                db.set_task(run_id, sid, "IN_PROGRESS")
                found = None
                try:
                    side = ThreadPoolExecutor(1)
                    due = side.submit(marketing.write, objective,
                                      f"Task from the CEO: {task}{extra}\nMarketing agents' notes:\n{all_notes()}",
                                      job_file(sid) + standing("CMO") + standing(sid), use)
                    side.shutdown(wait=False)
                    found = due.result(timeout=max(STOP_AT["head"] - (time.time() - started), 1) if online else None)
                except TooSlow:
                    db.log(run_id, sid, "skipped", SHORT)
                except Exception as e:
                    errors.record("marketing plan", e)
                if not found:  # never an empty box: a shorter plan is made from the team's notes
                    found = {"plan": marketing.from_notes(objective, notes), "sources": []}
                shown = f"- {found['plan']['summary']}\n- {found['plan']['message']}"
                plans[role] = found["plan"]
                notes[sid] = shown
                db.set_task(run_id, sid, "UNDER_REVIEW", result=shown)
                roles.save_output(run_id, sid, objective, shown)
                emit({"id": sid, "status": "done", "out": shown})
                emit({"type": "marketing", "parts": marketing.PARTS, **found})

            def ask_specialist(sid, feedback=""):
                if sid == "MPLAN":
                    return write_plan(sid)
                name, _, job = members[sid]
                agent = agent_of(f"{name}, reporting to the {role} (your job: {job})",
                                   "Do the work yourself and hand over the finished item, never a description of "
                                   "what you will do. First line: its title in bold. Then 6 to 10 lines, one item "
                                   "per line, each at most 30 words. No tables and no headings. "
                                   f"Your item: {DELIVERABLES[sid]}. Never invent offers, discounts or prices, and add no feature the "
                                   "goal does not ask for, such as online payment.",
                                   coding=sid in CLAUDE_AGENTS)  # these two are answered by Claude when there is a key
                if sid in DETAILED:
                    agent = agent_of(
                        f"{name}, reporting to the {role} (your job: {job})",
                        "Write a very detailed, professional technical document that a business owner can also follow. "
                        "Use these section titles, each alone on its line in bold: Overview, Website pages, Frontend, "
                        "Admin panel, Backend and APIs, Database, Security, Testing, Publishing, Not included. Under "
                        "each title write 4 to 10 full sentences or items, one per line, applied to this goal. Explain "
                        "what each part does and how a person uses it. No tables, no # headings, no code blocks. "
                        f"Describe only what is really built:\n{WEBSITE_FACTS}", coding=True)
                found, sources = research.for_agent(sid, objective)
                cite = (lambda text: f"{text}\nSources: {', '.join(sources)}") if sources else None
                notes[sid] = work(sid, agent, specialist_task(objective, task, job, all_notes(), feedback) + extra + found + job_file(sid) + standing(sid),
                                  finished="UNDER_REVIEW", show=cite)

            if online and role == "CMO":  # six agents in turn left no time for the plan: online they work together
                with ThreadPoolExecutor(6) as team:
                    list(team.map(ask_specialist, [sid for sid in members if sid != "MPLAN"]))
                if "MPLAN" in members:
                    ask_specialist("MPLAN")
            else:
                for sid in members:
                    ask_specialist(sid)

            others = ", ".join(r for r in heads if r != role) or "nobody, so leave ask null"
            head = agent_of(HEADS[role], (
                'Review your specialists\' notes, then answer. Reply ONLY with JSON: {"answer": "2 short bullets, '
                'one per line", "redo": null, "ask": null}. If one note is clearly weak or off-task, set redo to '
                '{"agent": "<specialist name>", "reason": "<what to fix>"}. If you need information from another '
                f'department, set ask to {{"to": one of {others}, "question": "<one question>"}}.'))

            def to_answer(raw):
                data = parse_json(raw)
                text = data.get("answer", raw)
                return "\n".join(map(str, text)) if isinstance(text, list) else str(text)

            raw = work(role, head, f"Overall goal: {objective}\nYour task from the CEO: {task}\n"
                                   f"Your specialists' notes:\n{all_notes()}{extra}{job_file(role)}{standing(role)}", show=to_answer, stage="head",
                       spare="\n".join(list(notes.values())[:2])[:300])
            data = parse_json(raw)

            redo = data.get("redo") if isinstance(data.get("redo"), dict) else {}
            target = next((sid for sid, s in members.items() if s[0] == redo.get("agent") and sid != "MPLAN"), None)
            revised = ""
            for sid in members:
                if sid != target:
                    db.set_task(run_id, sid, "COMPLETED")
            if target and (not online or time.time() - started < STOP_AT["specialist"]):  # no time: keep the note
                reason = str(redo.get("reason", ""))[:200]
                db.set_task(run_id, target, "REVISION", note=reason)
                emit({"type": "review", "head": role, "target": target, "note": reason})
                ask_specialist(target, f"\nYour manager sent your note back. Fix this: {reason}")
                db.set_task(run_id, target, "COMPLETED")
                emit({"type": "reviewed", "target": target})
                revised = f"\nRevised after review, {members[target][0]}: {notes[target]}"

            ask = data.get("ask") if isinstance(data.get("ask"), dict) else None
            plan = plans.get(role)
            if plan:  # the CMO answer box says what the plan says
                shown = f"- {plan['summary']}\n- {plan['message']}"
                db.set_task(run_id, role, "COMPLETED", result=shown)
                emit({"id": role, "status": "done", "out": shown})
                return {"answer": shown, "ask": ask, "plan": plan}
            return {"answer": to_answer(raw) + revised, "ask": ask}
        return RunnableLambda(run)

    # 3. heads ask each other questions, through a permission check
    def collaborate(state):
        sent = []
        for sender, result in state["departments"].items():
            wanted = result["ask"]
            if not wanted or len(sent) >= MAX_MESSAGES:
                continue
            receiver, question = str(wanted.get("to", "")), str(wanted.get("question", ""))[:300]
            if not can_message(sender, receiver) or receiver not in state["departments"] or not question:
                db.log(run_id, sender, "message blocked", f"to {receiver}")
                continue
            try:
                reply = ask(agent_of(HEADS[receiver]),
                            f"Overall goal: {state['objective']}\nYour department answer: "
                            f"{state['departments'][receiver]['answer']}\nThe {sender} asks: {question}", "message")
            except Exception as e:
                errors.record(f"message {sender} to {receiver}", e)
                continue
            db.query("INSERT INTO messages VALUES (?,?,?,?,?,?)", run_id, sender, receiver, question, reply, db.now())
            db.log(run_id, sender, "message to " + receiver, question)
            emit({"type": "message", "from": sender, "to": receiver, "question": question, "reply": reply})
            sent.append(f"{sender} asked {receiver}: {question} Reply: {reply}")
        return "\n".join(sent) or "none"

    # 4. CEO merges everything into a short report for the owner
    def report(state):
        ceo = agent_of("CEO", f"Write the report to the owner as exactly {len(heads) + 1} bullets, each on a single line, each starting "
                                "with its label in bold. First bullet, label Summary: one sentence of at most 30 words saying what "
                                "we will build or do, and for whom. Then one bullet per department in this order: "
                                f"{', '.join(heads)}, each with 2 or 3 short sentences, 30 to 45 words together, saying what that department "
                                "will do, how, and why it helps the owner. Never say what is missing. Write for a business owner who "
                                "knows no technical or business jargon: no words such as MVP, sprint, CI/CD, micro-frontend or "
                                "variance. No numbers, dates, days, distances or money unless the objective itself states them. "
                                "Promise no feature the objective does not ask for: department answers often suggest extras (add-ons, offers, checks, AI tools), leave every one of them out. Start each department bullet with 'We will', never with a team name."
                                + (" The CMO bullet says which customers we want and where we will advertise, with no marketing words such as branding, premium or positioning." if "CMO" in heads else ""))
        answers = {role: r["answer"] for role, r in state["departments"].items()}
        plan = state["departments"].get("CMO", {}).get("plan")
        if plan:  # the CMO line of the report comes from the Marketing Plan
            answers["CMO"] = (f"Customers: {'; '.join(plan['customers'])}. "
                              f"Where we advertise: {', '.join(plan['channels'])}.")
        written = work("REPORT", ceo, f"Objective: {state['objective']}\nDepartment answers: {answers}\n"
                                   f"Messages between departments: {state['messages']}", stage="report",
                    spare="\n".join(f"- **{role}:** {' '.join(a.split())[:300]}" for role, a in answers.items()))
        return written

    return (RunnablePassthrough.assign(tasks=RunnableLambda(plan))
            | RunnablePassthrough.assign(departments=RunnableParallel({role: department(role) for role in heads}))
            | RunnablePassthrough.assign(messages=RunnableLambda(collaborate))
            | RunnableLambda(report))
