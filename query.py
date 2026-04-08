

import os
import re
import sys
import time
import datetime
from openai import OpenAI
from pathlib import Path


WIKI_DIR    = Path("wiki")
QUERIES_DIR = WIKI_DIR / "queries"
QUERIES_DIR.mkdir(parents=True, exist_ok=True)

MODEL      = "gpt-4o"
MAX_TOKENS = 4096

client = OpenAI(api_key=os.environ.get("OPEN_AI_KEY"))



def load_wiki_context() -> str:
    """
    Load wiki context intelligently:
    1. Always load index.md
    2. Load all concept articles
    3. Load drug profiles
    4. Load summaries (truncated)
    """
    context_parts = []

    # 1. Index
    index = WIKI_DIR / "index.md"
    if index.exists():
        context_parts.append(f"=== INDEX ===\n{index.read_text(encoding='utf-8')}")

    # 2. All concept articles (full)
    concepts_dir = WIKI_DIR / "concepts"
    if concepts_dir.exists():
        for path in sorted(concepts_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            context_parts.append(f"=== CONCEPT: {path.stem} ===\n{text}")

    # 3. Drug profiles (full)
    drugs_dir = WIKI_DIR / "drugs"
    if drugs_dir.exists():
        for path in sorted(drugs_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            context_parts.append(f"=== DRUGS: {path.stem} ===\n{text}")

    # 4. Summaries (truncated to 1500 chars each to save tokens)
    summaries_dir = WIKI_DIR / "summaries"
    if summaries_dir.exists():
        for path in sorted(summaries_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            truncated = text[:1500] + "\n...[truncated]" if len(text) > 1500 else text
            context_parts.append(f"=== SUMMARY: {path.stem} ===\n{truncated}")

    # 5. Previous queries (for continuity)
    if QUERIES_DIR.exists():
        prev_queries = sorted(QUERIES_DIR.glob("*.md"))[-5:]  # last 5 queries
        for path in prev_queries:
            text = path.read_text(encoding="utf-8", errors="ignore")
            truncated = text[:1000] + "\n...[truncated]" if len(text) > 1000 else text
            context_parts.append(f"=== PREVIOUS QUERY: {path.stem} ===\n{truncated}")

    return "\n\n---\n\n".join(context_parts)


def question_to_filename(question: str) -> str:
    """Convert question to a safe filename."""
    slug = re.sub(r'[^a-z0-9]+', '-', question.lower())[:60].strip('-')
    date = datetime.date.today().isoformat()
    return f"{date}-{slug}.md"


def ask(question: str) -> str:
    """Ask a question against the wiki and return the answer."""

    print(f"\n[+] Loading wiki context...")
    context = load_wiki_context()
    print(f"    Loaded {len(context):,} chars of wiki context")

    system = """You are a biomedical research assistant with deep expertise in 
NAFLD (Non-Alcoholic Fatty Liver Disease) and DILI (Drug-Induced Liver Injury).

You have been given a comprehensive research wiki compiled from scientific papers, 
LiverTox entries, datasets, and clinical guidelines.

When answering questions:
- Be specific and cite which wiki articles or source documents support your answer
- Use precise medical terminology
- Note any conflicts or gaps in the evidence
- Suggest follow-up questions where relevant
- Structure your answer in clear markdown with headers

Always end your answer with:
## Follow-up Questions
- [3 suggested follow-up questions based on your answer]

## Sources Used
- [list which wiki articles/summaries you drew from]
"""

    user = f"""WIKI CONTEXT:
{context}

---

QUESTION: {question}

Please answer based on the wiki context above."""

    print(f"[+] Querying {MODEL}...")
    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user}
        ]
    )
    return response.choices[0].message.content


def save_query(question: str, answer: str) -> Path:
    """Save Q&A as a wiki article in wiki/queries/."""
    filename = question_to_filename(question)
    path     = QUERIES_DIR / filename

    content = f"""---
type: query
date: {datetime.date.today().isoformat()}
question: "{question}"
---

# Q: {question}

*Asked: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}*

---

{answer}
"""
    path.write_text(content, encoding="utf-8")
    return path


def interactive_mode():
    """Run in interactive loop — keep asking questions."""
    print("=" * 60)
    print("  NAFLD/DILI Wiki Q&A")
    print("  Type 'exit' to quit")
    print("=" * 60)

    while True:
        print()
        question = input("❓ Ask a question: ").strip()

        if not question:
            continue
        if question.lower() in ["exit", "quit", "q"]:
            print("Bye!")
            break

        answer   = ask(question)
        saved_at = save_query(question, answer)

        print(f"\n{'='*60}")
        print(answer)
        print(f"{'='*60}")
        print(f"\n✓ Answer saved to: {saved_at}")
        print(f"  (Open in Obsidian to view with formatting)")




if __name__ == "__main__":
    if len(sys.argv) > 1:
        
        question = " ".join(sys.argv[1:])
        answer   = ask(question)
        saved_at = save_query(question, answer)
        print(f"\n{'='*60}")
        print(answer)
        print(f"{'='*60}")
        print(f"\n✓ Saved to: {saved_at}")
    else:
        # Interactive mode
        interactive_mode()