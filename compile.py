"""
compile.py
----------
Reads all .md files in raw/, uses Claude to compile a structured wiki in wiki/.
Run: python3 compile.py
"""

import os
import re
import time
from openai import OpenAI
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────
RAW_DIR   = Path("raw")
WIKI_DIR  = Path("wiki")
MODEL     = "gpt-4o"
MAX_TOKENS = 4096

# Create wiki subdirectories
for d in ["concepts", "drugs", "summaries"]:
    (WIKI_DIR / d).mkdir(parents=True, exist_ok=True)

client = OpenAI(api_key=os.environ.get("OPEN_AI_KEY"))




def read_raw_files() -> list[dict]:
    """Read all .md files from raw/."""
    files = []
    for path in sorted(RAW_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        files.append({"filename": path.name, "content": text})
    return files


def call_claude(system: str, user: str) -> str:
    """Call OpenAI and return response text."""
    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user}
        ]
    )
    return response.choices[0].message.content


def save_wiki(path: Path, content: str):
    """Save a wiki article."""
    path.write_text(content, encoding="utf-8")
    print(f"  → saved {path}")


def truncate(text: str, max_chars: int = 6000) -> str:
    """Truncate text to avoid token limits."""
    return text[:max_chars] + "\n...[truncated]" if len(text) > max_chars else text




SUMMARY_SYSTEM = """You are a biomedical research assistant specializing in 
NAFLD (Non-Alcoholic Fatty Liver Disease) and DILI (Drug-Induced Liver Injury).

Your job is to read a research document and produce a structured summary in markdown.

Always output in this exact format:

# [Title of Paper/Document]

**Source:** [journal/database name if identifiable]
**Type:** [research paper / review / guideline / dataset / database entry]
**Key Topics:** [comma separated list of main topics]

## Summary
[2-3 paragraph summary of the key content]

## Key Findings
- [bullet point key findings, max 8]

## Concepts Mentioned
- [list of biomedical concepts, diseases, drugs, biomarkers mentioned]

## Relevance to NAFLD/DILI
[1 paragraph on how this relates to NAFLD and/or DILI research]
"""

def compile_summaries(files: list[dict]):
    print("\n[1/4] Compiling summaries for each raw file...")
    for f in files:
        out_path = WIKI_DIR / "summaries" / f["filename"]
        if out_path.exists():
            print(f"  [skip] {f['filename']}")
            continue

        print(f"  [+] Summarizing {f['filename']}...")
        try:
            content = call_claude(
                system=SUMMARY_SYSTEM,
                user=f"Summarize this document:\n\n{truncate(f['content'])}"
            )
            save_wiki(out_path, content)
            time.sleep(1)  # rate limit buffer
        except Exception as e:
            print(f"  [!] Failed {f['filename']}: {e}")




CONCEPTS = [
    ("nafld.md",               "NAFLD (Non-Alcoholic Fatty Liver Disease) — definition, epidemiology, pathophysiology, staging, progression to NASH and cirrhosis"),
    ("nash.md",                "NASH (Non-Alcoholic Steatohepatitis) — definition, diagnosis, histology, NAS score, progression, treatment"),
    ("dili.md",                "DILI (Drug-Induced Liver Injury) — definition, incidence, mechanisms, phenotypes, outcomes, causality assessment"),
    ("fibrosis-staging.md",    "Liver Fibrosis Staging — METAVIR score, Ishak score, NAS score, elastography, fibrosis biomarkers"),
    ("biomarkers.md",          "Liver Biomarkers — ALT, AST, ALP, bilirubin, GGT, RUCAM score, role in NAFLD and DILI diagnosis"),
    ("dili-mechanisms.md",     "DILI Mechanisms — mitochondrial dysfunction, oxidative stress, immune-mediated, reactive metabolites, cholestasis"),
    ("nafld-dili-overlap.md",  "NAFLD as DILI Risk Factor — how pre-existing NAFLD affects DILI susceptibility, shared mechanisms, diagnostic challenges"),
    ("rucam.md",               "RUCAM/CIOMS Causality Assessment — scoring system for DILI, how to apply it, limitations"),
    ("gut-microbiome.md",      "Gut Microbiome in NAFLD — dysbiosis, leaky gut, bacterial metabolites, microbiome-liver axis"),
    ("genetic-risk.md",        "Genetic Risk Factors — HLA associations in DILI, PNPLA3 in NAFLD, pharmacogenomics"),
]

CONCEPT_SYSTEM = """You are a biomedical research assistant specializing in 
NAFLD and DILI. You are writing a comprehensive wiki article based on 
provided research summaries.

Write a thorough, well-structured markdown article. Use this format:

# [Concept Title]

## Overview
[2-3 paragraph introduction]

## Key Definitions
[define key terms]

## Mechanisms / Pathophysiology
[explain the underlying biology]

## Clinical Features
[symptoms, diagnosis, staging if relevant]

## Current Research Findings
[what the literature says, cite document titles where relevant]

## Connections to NAFLD/DILI
[how this concept connects to the broader research area]

## Key References
[list source document filenames that informed this article]

---
*Auto-compiled from research corpus. Last updated: {date}*
"""

def compile_concepts(files: list[dict]):
    print("\n[2/4] Compiling concept articles...")

    # Build a combined context from all summaries
    summary_dir = WIKI_DIR / "summaries"
    summaries   = []
    for path in sorted(summary_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        summaries.append(f"=== {path.name} ===\n{truncate(text, 2000)}")

    combined_context = "\n\n".join(summaries[:20])  # use top 20 summaries as context

    import datetime
    date = datetime.date.today().isoformat()

    for filename, topic in CONCEPTS:
        out_path = WIKI_DIR / "concepts" / filename
        if out_path.exists():
            print(f"  [skip] {filename}")
            continue

        print(f"  [+] Writing concept article: {filename}...")
        try:
            prompt = f"""Based on the following research summaries, write a comprehensive wiki article about:

TOPIC: {topic}

RESEARCH SUMMARIES:
{combined_context}

Write the article now:"""

            content = call_claude(
                system=CONCEPT_SYSTEM.format(date=date),
                user=prompt
            )
            save_wiki(out_path, content)
            time.sleep(1.5)
        except Exception as e:
            print(f"  [!] Failed {filename}: {e}")




DRUG_SYSTEM = """You are a biomedical research assistant specializing in DILI.
Write a structured wiki article about drugs and their liver injury profiles.
Use this format:

# Drug DILI Profiles

## Overview

## High DILI Concern Drugs
[drugs with most-DILI-concern label, mechanisms, clinical features]

## Moderate DILI Concern Drugs

## Low/No DILI Concern Drugs

## DILI Risk in NAFLD Patients
[which drugs are especially risky in patients with pre-existing NAFLD]

## Key References
"""

def compile_drug_article(files: list[dict]):
    print("\n[3/4] Compiling drug DILI article...")

    out_path = WIKI_DIR / "drugs" / "dili-profiles.md"
    if out_path.exists():
        print("  [skip] dili-profiles.md")
        return

    # Find dilirank and livertox summaries
    relevant = [
        f for f in files
        if any(k in f["filename"].lower() for k in ["dili", "livertox", "drug", "nkb"])
    ]

    context = "\n\n".join(
        f"=== {f['filename']} ===\n{truncate(f['content'], 3000)}"
        for f in relevant[:10]
    )

    try:
        content = call_claude(
            system=DRUG_SYSTEM,
            user=f"Based on these documents, write the drug DILI profiles article:\n\n{context}"
        )
        save_wiki(out_path, content)
        time.sleep(1)
    except Exception as e:
        print(f"  [!] Failed drug article: {e}")




INDEX_SYSTEM = """You are a biomedical wiki editor. 
Write a master index page for a NAFLD/DILI research wiki in markdown.
Include sections for: Overview, Concepts, Drugs, Summaries, Key Questions the wiki can answer.
Make it welcoming and useful as a starting point for research queries.
"""

def compile_index(files: list[dict]):
    print("\n[4/4] Compiling master index...")

    out_path = WIKI_DIR / "index.md"

    concept_list  = "\n".join(f"- [[concepts/{f}]]" for f in sorted(os.listdir(WIKI_DIR / "concepts")))
    drug_list     = "\n".join(f"- [[drugs/{f}]]"    for f in sorted(os.listdir(WIKI_DIR / "drugs")))
    summary_list  = "\n".join(f"- [[summaries/{f}]]" for f in sorted(os.listdir(WIKI_DIR / "summaries")))
    raw_count     = len(files)

    prompt = f"""Create a master index for this NAFLD/DILI research wiki.

Stats:
- {raw_count} source documents ingested
- Concept articles: {concept_list}
- Drug articles: {drug_list}
- Source summaries: {summary_list}

Write the index.md now:"""

    try:
        content = call_claude(system=INDEX_SYSTEM, user=prompt)
        save_wiki(out_path, content)
    except Exception as e:
        print(f"  [!] Failed index: {e}")




def main():
    print("=" * 60)
    print("  NAFLD/DILI Wiki Compiler")
    print("=" * 60)

    files = read_raw_files()
    print(f"\n[+] Found {len(files)} files in raw/")

    if not files:
        print("[!] No files in raw/ — run ingest.py first")
        return

    compile_summaries(files)
    compile_concepts(files)
    compile_drug_article(files)
    compile_index(files)

    print("\n" + "=" * 60)
    print("✓ Wiki compiled successfully!")
    print(f"  Open wiki/index.md in Obsidian to explore")
    print("=" * 60)


if __name__ == "__main__":
    main()