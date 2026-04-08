

import os
import re
import datetime
from openai import OpenAI
from pathlib import Path

WIKI_DIR    = Path("wiki")
LINT_DIR    = WIKI_DIR / "lint"
LINT_DIR.mkdir(parents=True, exist_ok=True)

MODEL      = "gpt-4o"
MAX_TOKENS = 4096

client = OpenAI(api_key=os.environ.get("OPEN_AI_KEY"))




def load_all_concepts() -> str:
    concepts_dir = WIKI_DIR / "concepts"
    parts = []
    for path in sorted(concepts_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        parts.append(f"=== CONCEPT: {path.stem} ===\n{text}")
    return "\n\n---\n\n".join(parts)


def load_all_summaries(max_chars=1000) -> str:
    summaries_dir = WIKI_DIR / "summaries"
    parts = []
    for path in sorted(summaries_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        truncated = text[:max_chars] + "\n...[truncated]" if len(text) > max_chars else text
        parts.append(f"=== SUMMARY: {path.stem} ===\n{truncated}")
    return "\n\n---\n\n".join(parts)


def load_drug_profiles() -> str:
    drugs_dir = WIKI_DIR / "drugs"
    parts = []
    for path in sorted(drugs_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        parts.append(f"=== DRUGS: {path.stem} ===\n{text}")
    return "\n\n---\n\n".join(parts)


def call_gpt(system: str, user: str) -> str:
    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user}
        ]
    )
    return response.choices[0].message.content


def save_lint(filename: str, content: str) -> Path:
    date    = datetime.date.today().isoformat()
    path    = LINT_DIR / f"{date}-{filename}"
    header  = f"""---
type: lint
date: {date}
check: {filename}
---

"""
    path.write_text(header + content, encoding="utf-8")
    print(f"  → saved {path}")
    return path




def check_inconsistencies():
    print("\n[1/5] Checking for inconsistencies across concept articles...")

    context = load_all_concepts()

    system = """You are a biomedical research editor reviewing a NAFLD/DILI wiki.
Your job is to find inconsistencies, contradictions, or conflicting information 
across different wiki articles.

Output a markdown report with this structure:

# Inconsistency Report

## Critical Inconsistencies
[conflicts that could mislead research — list each with which articles conflict]

## Minor Inconsistencies  
[small discrepancies in terminology, numbers, classifications]

## Terminology Drift
[cases where the same concept is named differently across articles]

## Recommendation
[how to resolve each inconsistency]
"""

    user = f"""Review these wiki articles for inconsistencies:

{context}

Find all inconsistencies, contradictions, and conflicts."""

    result = call_gpt(system, user)
    save_lint("inconsistencies.md", result)
    print("    ✓ Inconsistency check done")




def check_missing_data():
    print("\n[2/5] Checking for missing data and gaps...")

    concepts  = load_all_concepts()
    summaries = load_all_summaries()

    system = """You are a biomedical research editor reviewing a NAFLD/DILI wiki.
Identify gaps, missing data, and areas that need more coverage.

Output a markdown report:

# Missing Data Report

## Critical Gaps
[important topics that are completely missing or severely undercovered]

## Incomplete Articles
[articles that exist but are missing key sections or data]

## Missing Drug Entries
[drugs that should have entries based on the research but don't]

## Missing Biomarker Coverage
[biomarkers mentioned in summaries but not covered in concepts]

## Suggested Data Sources
[specific databases, papers, or resources that would fill these gaps]
"""

    user = f"""Review this wiki for missing data and gaps.

CONCEPT ARTICLES:
{concepts}

SOURCE SUMMARIES:
{summaries}

Identify all gaps and missing information."""

    result = call_gpt(system, user)
    save_lint("missing-data.md", result)
    print("    ✓ Missing data check done")




def check_new_articles():
    print("\n[3/5] Finding new article candidates...")

    concepts  = load_all_concepts()
    summaries = load_all_summaries()
    drugs     = load_drug_profiles()

    system = """You are a biomedical research editor building a NAFLD/DILI wiki.
Suggest new articles that should be written based on what's in the source documents
but not yet covered as standalone articles.

Output a markdown report:

# New Article Candidates

## High Priority (write these first)
For each candidate:
### [Article Title]
- **Why needed:** [reason]
- **Key content:** [what it should cover]
- **Source documents:** [which summaries contain relevant info]

## Medium Priority

## Low Priority / Future

## New Drug Articles Needed
[specific drugs that appear in sources but lack dedicated entries]
"""

    user = f"""Based on these existing articles and source summaries, 
suggest new wiki articles that should be written:

EXISTING CONCEPTS:
{concepts}

DRUG PROFILES:
{drugs}

SOURCE SUMMARIES:
{summaries}

Suggest new articles needed."""

    result = call_gpt(system, user)
    save_lint("new-article-candidates.md", result)
    print("    ✓ New article candidates done")




def check_connections():
    print("\n[4/5] Finding interesting connections...")

    concepts = load_all_concepts()
    drugs    = load_drug_profiles()

    system = """You are a biomedical research analyst specializing in NAFLD and DILI.
Find non-obvious, interesting connections between concepts, drugs, and mechanisms
in this wiki that could lead to new research insights or hypotheses.

Output a markdown report:

# Interesting Connections

## Mechanistic Links
[non-obvious shared mechanisms between NAFLD and DILI]

## Drug-Disease Interactions
[interesting patterns in how specific drugs interact with NAFLD pathophysiology]

## Research Hypotheses
[testable hypotheses suggested by the connections you found]

## Cross-Concept Patterns
[patterns that emerge when looking across multiple articles]

## Potential Research Questions
[questions this wiki raises that aren't yet answered]
"""

    user = f"""Find interesting connections and patterns in this NAFLD/DILI wiki:

CONCEPTS:
{concepts}

DRUG PROFILES:
{drugs}

Identify non-obvious connections and generate research hypotheses."""

    result = call_gpt(system, user)
    save_lint("connections.md", result)
    print("    ✓ Connections analysis done")



def check_health_score():
    print("\n[5/5] Computing overall wiki health score...")

    concepts  = load_all_concepts()
    summaries = load_all_summaries(max_chars=500)

    system = """You are a biomedical wiki editor. 
Give an overall health assessment of this research wiki.

Output a markdown report:

# Wiki Health Report

## Overall Score: [X/10]

## Coverage Score: [X/10]
[how well does the wiki cover NAFLD and DILI research]

## Consistency Score: [X/10]
[how internally consistent are the articles]

## Depth Score: [X/10]
[how deep and detailed are the articles]

## Linkage Score: [X/10]
[how well connected are the concepts]

## Strengths
- [list what the wiki does well]

## Weaknesses  
- [list main gaps and problems]

## Top 5 Priority Actions
1. [most important thing to fix or add]
2.
3.
4.
5.
"""

    user = f"""Assess the overall health of this NAFLD/DILI research wiki:

CONCEPTS:
{concepts}

SUMMARIES (truncated):
{summaries}

Give an honest health assessment."""

    result = call_gpt(system, user)
    save_lint("health-score.md", result)
    print("    ✓ Health score done")




def compile_lint_index():
    date  = datetime.date.today().isoformat()
    files = sorted(LINT_DIR.glob(f"{date}-*.md"))

    index = f"""# Lint Report — {date}

> Auto-generated health check over the NAFLD/DILI wiki.

## Checks Run

"""
    for f in files:
        index += f"- [[lint/{f.name}]]\n"

    index += f"""
## Summary
Run `python3 lint.py` again at any time to refresh these checks.
Each run creates a new dated set of reports.
"""
    path = LINT_DIR / f"{date}-index.md"
    path.write_text(index, encoding="utf-8")
    print(f"\n  → Lint index saved: {path}")




def main():
    print("=" * 60)
    print("  NAFLD/DILI Wiki Linter")
    print("=" * 60)

    check_inconsistencies()
    check_missing_data()
    check_new_articles()
    check_connections()
    check_health_score()
    compile_lint_index()

    print("\n" + "=" * 60)
    print("✓ Lint complete — open wiki/lint/ in Obsidian to review")
    print("=" * 60)


if __name__ == "__main__":
    main()