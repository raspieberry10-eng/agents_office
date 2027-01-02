"""Settings: who works in the office and which model they use."""
import os

MODEL = os.getenv("OFFICE_MODEL", "openai/gpt-oss-120b")
# Tried in this order: when one reaches its limit, the next one takes over.
MODELS = list(dict.fromkeys([MODEL, "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b",
                            "openai/gpt-oss-safeguard-20b"]))
BASE_URL = os.getenv("OFFICE_BASE_URL", "https://api.groq.com/openai/v1")  # any OpenAI-compatible API
API_KEY_ENV = "GROQ_API_KEY"

# Optional free backups on OpenRouter, tried in this order after every Groq model.
# Used only when OPENROUTER_API_KEY is set.
BACKUP_URL = "https://openrouter.ai/api/v1"
BACKUP_KEY_ENV = "OPENROUTER_API_KEY"
BACKUP_MODELS = [
    "particle-ai/particle-1:free",
    "recursive/flint-v1.1:free",
    "nvidia/nemotron-3.5-lightning:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
    "liquid/lfm-3-1.7b:free",
]
# The Developer agent writes whole pages, so it starts with the coding models (then these Groq ones).
CODING_MODELS = BACKUP_MODELS[:4]
CODING_GROQ = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
# The Developer agent asks this one first (a paid OpenRouter model); the free ones above take over if it cannot.
# Set CODING_LEAD to an empty value to use only free models.
CODING_LEAD = os.getenv("CODING_LEAD", "moonshotai/kimi-k3.2-flash")
# Paid Llama models on OpenRouter: the planning agents ask them, in this order, when the Groq models are at their
# limit. llama-guard is left out: it only answers "safe" or "unsafe". Set PAID_BACKUP to a comma-separated list,
# or to an empty value to use only free models for planning.
PAID_BACKUPS = [name.strip() for name in os.getenv("PAID_BACKUP", ",".join((
    "meta-llama/llama-4-scout", "meta-llama/llama-3.1-8b-instruct", "meta-llama/llama-3.3-70b-instruct",
    "meta-llama/llama-4-maverick", "meta-llama/llama-3.1-70b-instruct", "meta-llama/llama-3.2-3b-instruct",
    "aion-labs/aion-rp-llama-3.1-8b"))).split(",") if name.strip()]

# Claude (paid). When ANTHROPIC_API_KEY is set, the Developer, Database and QA agents ask it first and it designs the
# websites. Set CLAUDE_MODEL to an empty value to switch it off.
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")

# The "Agent jobs" box (one extra instruction per agent). Off: the job files say what each agent does. Set AGENT_JOBS=1
# to show the box and use what was saved in it.
AGENT_JOBS = os.getenv("AGENT_JOBS", "") == "1"

HOST, PORT = "127.0.0.1", 8000

# Groq's free tier allows 8000 tokens a minute, so agents take turns. Raise this on a paid plan.
REQUESTS_PER_MINUTE = float(os.getenv("OFFICE_REQUESTS_PER_MINUTE", "12"))

# The five department heads: short name -> full role description used in prompts.
HEADS = {
    "COO": "Chief Operating Officer (operations, delivery plan)",
    "CFO": "Chief Financial Officer (budget, finance)",
    "CSO": "Chief Strategy Officer (market, competitors, growth - NOT security)",
    "CTO": "Chief Technology Officer (architecture, build, QA, security)",
    "CMO": "Chief Marketing Officer (brand, content, launch)",
}
# Short label shown in the dashboard under each head.
DEPARTMENTS = {"COO": "Operations", "CFO": "Finance", "CSO": "Strategy", "CTO": "Technology", "CMO": "Marketing"}

# The 28 specialists: id -> (name, head, job). Those under the same head work in the order listed,
# and each one sees the notes of the ones before (Architect -> Developer -> QA).
SPECIALISTS = {
    "OFFICE": ("Office Manager", "COO", "office processes and records"),
    "PM": ("Project Manager", "COO", "milestones, dependencies and timeline"),
    "TASKS": ("Task Coordinator", "COO", "task owners, deadlines and status"),
    "ASSIST": ("Executive Assistant", "COO", "meetings and documentation"),
    "AUTO": ("Workflow Automation Agent", "COO", "repeatable work that can be automated"),
    "BOOK": ("Bookkeeper", "CFO", "transactions, invoices and record keeping"),
    "FIN": ("Financial Analyst", "CFO", "financial performance and trends"),
    "AP": ("Accounts Payable Agent", "CFO", "supplier invoices and due dates"),
    "AR": ("Accounts Receivable Agent", "CFO", "customer invoices and collections"),
    "BUDGET": ("Budget Analyst", "CFO", "budget and spending against it"),
    "RESEARCH": ("Market Research Agent", "CSO", "markets, customer needs and trends"),
    "BA": ("Business Analyst", "CSO", "business requirements and opportunities"),
    "COMP": ("Competitor Analysis Agent", "CSO", "competitor positioning and products"),
    "STRAT": ("Strategic Planning Agent", "CSO", "turning research into a strategic plan"),
    "BI": ("Business Intelligence Agent", "CSO", "useful indicators to track"),
    "ARCH": ("Software Architect", "CTO", "application architecture and standards"),
    "DEV": ("Developer Agent", "CTO", "what to code first, following the architect's design"),
    "QA": ("QA Testing Agent", "CTO", "how to test what will be built"),
    "DEVOPS": ("DevOps Agent", "CTO", "build, deployment and monitoring"),
    "DB": ("Database Agent", "CTO", "database design and performance"),
    "SEC": ("Security Engineer Agent", "CTO", "security risks and fixes"),
    "WRITER": ("Content Writer Agent", "CMO", "marketing copy and content"),
    "SEO": ("SEO Specialist Agent", "CMO", "search visibility"),
    "SOCIAL": ("Social Media Agent", "CMO", "social posts for each channel"),
    "MKTR": ("Marketing Research Agent", "CMO", "audiences, feedback and campaign insights"),
    "ADS": ("Advertising Agent", "CMO", "advertising campaigns"),
    "BRAND": ("Brand Manager Agent", "CMO", "brand positioning and guidelines"),
    "MPLAN": ("Marketing Plan Agent", "CMO", "the full marketing plan, with a comparison with competitors"),
}

# The finished piece of work each specialist hands over.
DELIVERABLES = {
    "OFFICE": "the office procedure for this project, step by step, with who keeps each record",
    "PM": "the project timeline: each milestone in order, what it depends on and when it is done",
    "TASKS": "the task list: each task, the role that owns it, its priority and its status",
    "ASSIST": "the kickoff meeting agenda and the list of documents to prepare",
    "AUTO": "the automation workflows: for each one the trigger, the steps and the result",
    "BOOK": "the bookkeeping setup: the accounts, what is recorded in each and the invoice fields",
    "FIN": "the financial indicators to follow, with how each one is calculated",
    "AP": "the supplier payment process and a ready message asking a supplier for a missing invoice",
    "AR": "the customer invoice process and two ready payment reminder messages",
    "BUDGET": "the budget sheet: every cost line, what it covers and whether it is one-time or monthly",
    "RESEARCH": "the customer research: customer groups, what each one needs and survey questions to ask",
    "BA": "the requirements list: each feature written as 'As a ... I want ... so that ...'",
    "COMP": "the competitor comparison: each kind of competitor, its strength, its weakness and our answer",
    "STRAT": "the strategy: goals in order, the actions for each and how success is measured",
    "BI": "the dashboard design: each indicator, where its data comes from and how it is shown",
    "ARCH": "the architecture: each part of the system, what it does and how the parts connect",
    "DEV": "the full technical document: website, admin panel, frontend, backend and database explained in detail",
    "QA": "the test cases: for each one the steps and the expected result",
    "DEVOPS": "the deployment checklist: build, release, monitoring and how to roll back",
    "DB": "the database design: each table with its fields, types and links",
    "SEC": "the security checklist: each risk with its fix",
    "WRITER": "the finished copy: headline, introduction, three service texts and a call to action",
    "SEO": "the search plan: page titles, meta descriptions and the words to target",
    "SOCIAL": "five ready social media posts, each with its channel and hashtags",
    "MKTR": "the audience profiles and the feedback questions to ask them",
    "ADS": "three ready advertisements, each with headline, text, audience and channel",
    "BRAND": "the brand guide: message, tone, words to use, words to avoid and colours",
}

# What the websites built here really have, so that a detailed document describes them and invents nothing.
WEBSITE_FACTS = """Frontend: React with Vite, works on phone and computer. Pages: Home, About, Services, Contact, up to 4
extra pages fitting the business, and either a booking page or a shop with a cart. Claude designs Home, About, Services
and the styles for each project.
Booking website: visitors see the catalogs (such as doctors and services) with descriptions and send a booking with
date and time; past dates and double booking are refused; a confirmation email when an address is given.
Shop website: product list with search, cart, order with name, phone, address and optional email. No online payment.
Admin panel: password sign in, dashboard with totals and a 14 day chart, download as CSV, search, change the status of
bookings or orders, add, edit and delete catalog items or products, change password, sign out.
Backend: Convex functions and HTTP APIs: read catalogs, send a booking or order, admin actions with the password.
Database: Convex tables for the website, its catalog rows and bookings, or its products and orders. Only a hash of the
admin password is stored. Code is kept on GitHub and the website is hosted on Vercel."""
DETAILED = ("DEV",)  # these write a long document instead of a short list

RETRY_MARK = "failed these checks"  # in a task that is asked again

# Added to every agent so they do not make up facts.
RULES = (" Never invent figures, facts, names of people or companies, or dates. Where one is missing, leave it out"
         " and say what will be done; never write 'needs input' or 'TBD', and do not ask the Owner for anything."
         " Refer to people by their role.")
