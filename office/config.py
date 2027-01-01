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

RETRY_MARK = "failed these checks"  # in a task that is asked again

# Added to every agent so they do not make up facts.
RULES = (" Never invent figures, facts, names of people or companies, or dates. Where one is missing, leave it out"
         " and say what will be done; never write 'needs input' or 'TBD', and do not ask the Owner for anything."
         " Refer to people by their role.")
