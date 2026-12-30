"""Decides from the title whether an item is about software, and under which heading it goes."""
import re

from .models import Category


def _words(*latin: str, persian: tuple[str, ...] = ()) -> re.Pattern[str]:
    # Latin words must stand alone ("rust" is not "trust"); Persian ones take suffixes, so they may not.
    return re.compile(rf"(?<![a-z0-9])(?:{'|'.join(latin)})(?![a-z0-9])|{'|'.join(persian) or '(?!)'}", re.IGNORECASE)


SECURITY = _words(
    "security", r"vulnerabilit(?:y|ies)", r"exploit(?:s|ed)?", "malware", "ransomware", r"hack(?:s|ed|ers?|ing)?",
    r"(?:data )?breach(?:es|ed)?", "zero-days?", "0-days?", r"cve-[\d-]+", "backdoors?", "phishing", "botnet",
    "privilege escalation", "rce", r"cyber[- ]?(?:security|attacks?|crime|criminals?|espionage)", "exfiltration", "supply chain attack",
    persian=("امنیتی", "بدافزار", "باج‌افزار", "هکر", "هک ", "آسیب‌پذیری", "فیشینگ", "سایبری"),
)
AI = _words(
    "ai", r"llms?", r"gpt[-\w.]*", "chatgpt", "openai", "anthropic", "claude", "gemini", "copilot", "deepseek",
    "mistral", "llama", "qwen", "gemma", "hugging ?face", "machine learning", "neural", r"agents?", "agentic", "mcp",
    r"chatbots?", "rag",
    persian=("هوش مصنوعی", "چت‌بات", "چت‌جی‌پی‌تی", "یادگیری ماشین", "مدل زبانی", "جمینای", "کلاد", "اوپن‌ای‌آی",
             "ایجنت"),
)
DEV = _words(
    r"program(?:mer|mers|ming)", r"developers?", r"cod(?:e|ing|ers?)", "software", "open[- ]source", "github",
    "gitlab", "git", "python", "javascript", "typescript", "rust", "golang", "java", "kotlin", "swift", "php",
    "laravel", "ruby", "zig", r"c\+\+", "c#", r"\.net", "node(?:\\.js)?", "deno", "bun", "react", "vue", "angular",
    "svelte", r"next\.js", "css", "html", "wasm", "webassembly", r"compilers?", r"databases?", "sql", "sqlite",
    "postgres(?:ql)?", "mysql", "redis", "docker", "kubernetes", "linux", "kernel", "glibc", "ubuntu", "debian",
    "apis?", "sdk", r"frameworks?", r"librar(?:y|ies)", "npm", "pypi", "vs ?code", "ide", "debug(?:ging|ger)?",
    "bugs?", r"algorithms?", "devops", "aws", "cloudflare", "serverless", r"servers?", "terminal", "cli", "shell",
    "browsers?", "chrome", "firefox", "android studio", "xcode", "vim", "neovim", "emacs", "raspberry pi", "gpu",
    persian=("برنامه‌نویس", "برنامه نویس", "توسعه‌دهنده", "توسعه دهنده", "متن‌باز", "متن باز", "گیت‌هاب", "گیت هاب",
             "پایتون", "جاوااسکریپت", "لینوکس", "نرم‌افزار", "کدنویسی", "دیتابیس", "پایگاه داده", "مایکروسافت",
             "سرور", "مرورگر"),
)


def is_relevant(title: str) -> bool:
    return any(pattern.search(title) for pattern in (SECURITY, AI, DEV))


def categorize(title: str, default: Category) -> Category:
    if SECURITY.search(title):
        return Category.SECURITY
    if AI.search(title):
        return Category.AI
    if default is Category.TECH and DEV.search(title):
        return Category.DEV
    return default
