

import os
import re
import sys
import math
import datetime
import argparse
from openai import OpenAI
from pathlib import Path
from collections import defaultdict


WIKI_DIR    = Path("wiki")
RAW_DIR     = Path("raw")
MODEL       = "gpt-4o"
MAX_RESULTS = 10

client = OpenAI(api_key=os.environ.get("OPEN_AI_KEY"))



def build_index() -> list[dict]:
    """
    Load all wiki + raw .md files into a searchable index.
    Each entry: {path, section, content, tokens}
    """
    index = []

    dirs = [
        (WIKI_DIR / "concepts",  "concept"),
        (WIKI_DIR / "drugs",     "drug"),
        (WIKI_DIR / "summaries", "summary"),
        (WIKI_DIR / "queries",   "query"),
        (WIKI_DIR / "lint",      "lint"),
    ]

    for directory, doc_type in dirs:
        if not directory.exists():
            continue
        for path in sorted(directory.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            # Split into sections by headers
            sections = split_into_sections(text, path.name)
            for section in sections:
                index.append({
                    "path":     path,
                    "type":     doc_type,
                    "name":     path.stem,
                    "section":  section["title"],
                    "content":  section["content"],
                    "tokens":   tokenize(section["content"]),
                })

    return index


def split_into_sections(text: str, filename: str) -> list[dict]:
    """Split markdown into sections by ## headers."""
    sections = []
    current_title   = filename
    current_content = []

    for line in text.split("\n"):
        if line.startswith("## "):
            if current_content:
                sections.append({
                    "title":   current_title,
                    "content": "\n".join(current_content).strip()
                })
            current_title   = line.lstrip("#").strip()
            current_content = []
        else:
            current_content.append(line)

    if current_content:
        sections.append({
            "title":   current_title,
            "content": "\n".join(current_content).strip()
        })

    return sections if sections else [{"title": filename, "content": text}]


def tokenize(text: str) -> set[str]:
    """Simple tokenizer — lowercase words, remove stopwords."""
    stopwords = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to",
        "for", "of", "with", "by", "from", "is", "are", "was", "were",
        "be", "been", "has", "have", "had", "that", "this", "these",
        "those", "it", "its", "as", "can", "may", "also", "which"
    }
    words = re.findall(r'\b[a-z]{2,}\b', text.lower())
    return set(w for w in words if w not in stopwords)




def keyword_search(query: str, index: list[dict], top_n: int = MAX_RESULTS) -> list[dict]:
    """
    TF-IDF style keyword search over the index.
    Returns top_n results sorted by relevance score.
    """
    query_tokens = tokenize(query)
    if not query_tokens:
        return []

    # Document frequency
    df = defaultdict(int)
    for entry in index:
        for token in entry["tokens"]:
            df[token] += 1

    N = len(index)
    scored = []

    for entry in index:
        if not entry["content"].strip():
            continue

        score = 0.0
        for token in query_tokens:
            if token in entry["tokens"]:
                tf  = entry["content"].lower().count(token) / max(len(entry["tokens"]), 1)
                idf = math.log(N / (df[token] + 1)) + 1
                score += tf * idf

        # Boost concept articles
        if entry["type"] == "concept":
            score *= 1.5
        # Boost exact phrase match
        if query.lower() in entry["content"].lower():
            score *= 2.0

        if score > 0:
            scored.append({**entry, "score": round(score, 4)})

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_n]




def semantic_search(query: str, index: list[dict], top_n: int = MAX_RESULTS) -> list[dict]:
    """
    LLM-powered semantic search — finds conceptually related content
    even if keywords don't match exactly.
    """
    # First narrow with keyword search to save tokens
    candidates = keyword_search(query, index, top_n=30)

    if not candidates:
        # Fall back to all concepts + summaries
        candidates = [e for e in index if e["type"] in ["concept", "summary"]][:30]

    # Build context from candidates
    context = ""
    for i, c in enumerate(candidates):
        snippet = c["content"][:500]
        context += f"\n[{i}] ({c['type']}) {c['name']} — {c['section']}:\n{snippet}\n"

    system = """You are a biomedical search engine for a NAFLD/DILI research wiki.
Given a query and candidate passages, rank the most relevant ones.

Respond ONLY with a JSON array of indices in order of relevance, like:
[3, 0, 7, 1, 5]

Only include indices of genuinely relevant passages. Max 8 results."""

    user = f"""Query: {query}

Candidates:
{context}

Return JSON array of most relevant indices:"""

    try:
        response = client.chat.completions.create(
            model=MODEL,
            max_tokens=100,
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": user}
            ]
        )
        raw     = response.choices[0].message.content.strip()
        indices = [int(x) for x in re.findall(r'\d+', raw) if int(x) < len(candidates)]
        return [candidates[i] for i in indices[:top_n]]
    except Exception as e:
        print(f"  [!] Semantic ranking failed: {e}, falling back to keyword results")
        return candidates[:top_n]




TYPE_EMOJI = {
    "concept": "💡",
    "drug":    "💊",
    "summary": "📄",
    "query":   "❓",
    "lint":    "🔍",
}

def display_results(results: list[dict], query: str):
    if not results:
        print(f"\n  No results found for: '{query}'")
        return

    print(f"\n{'='*60}")
    print(f"  Results for: '{query}' ({len(results)} found)")
    print(f"{'='*60}\n")

    for i, r in enumerate(results, 1):
        emoji   = TYPE_EMOJI.get(r["type"], "📝")
        snippet = r["content"][:200].replace("\n", " ").strip()
        score   = r.get("score", "")
        score_str = f"  [score: {score}]" if score else ""

        print(f"{i}. {emoji} [{r['type'].upper()}] {r['name']}")
        print(f"   Section: {r['section']}{score_str}")
        print(f"   {snippet}...")
        print(f"   📁 {r['path']}\n")




def interactive_mode():
    print("=" * 60)
    print("  NAFLD/DILI Wiki Search")
    print("  Commands: 'exit' to quit, '--semantic' for LLM search")
    print("=" * 60)

    print("\n[+] Building search index...")
    index = build_index()
    print(f"    Indexed {len(index)} sections from wiki\n")

    while True:
        query = input("🔍 Search: ").strip()

        if not query:
            continue
        if query.lower() in ["exit", "quit", "q"]:
            print("Bye!")
            break

        semantic = "--semantic" in query
        query    = query.replace("--semantic", "").strip()

        if semantic:
            print("  [semantic mode]")
            results = semantic_search(query, index)
        else:
            results = keyword_search(query, index)

        display_results(results, query)




def main():
    parser = argparse.ArgumentParser(description="Search the NAFLD/DILI wiki")
    parser.add_argument("query",       nargs="?", help="Search query")
    parser.add_argument("--semantic",  action="store_true", help="Use LLM semantic search")
    parser.add_argument("--interactive", action="store_true", help="Interactive mode")
    parser.add_argument("--top",       type=int, default=MAX_RESULTS, help="Number of results")
    args = parser.parse_args()

    if args.interactive or not args.query:
        interactive_mode()
        return

    print("\n[+] Building search index...")
    index = build_index()
    print(f"    Indexed {len(index)} sections\n")

    if args.semantic:
        print("  [semantic mode]")
        results = semantic_search(args.query, index, top_n=args.top)
    else:
        results = keyword_search(args.query, index, top_n=args.top)

    display_results(results, args.query)


if __name__ == "__main__":
    main()