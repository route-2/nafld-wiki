"""

Generates Marp-format slide decks from wiki content or a custom topic.
Output slides are saved to wiki/slides/ and viewable in Obsidian with Marp plugin.

Usage:
  python3 slides.py "NAFLD progression to NASH"         # topic-based
  python3 slides.py --query "high risk drugs in NAFLD"  # query + slides
  python3 slides.py --concept nafld                     # from concept article
  python3 slides.py --interactive                       # interactive mode
"""

import os
import re
import sys
import datetime
import argparse
from openai import OpenAI
from pathlib import Path


WIKI_DIR   = Path("wiki")
SLIDES_DIR = WIKI_DIR / "slides"
SLIDES_DIR.mkdir(parents=True, exist_ok=True)

MODEL      = "gpt-4o"
MAX_TOKENS = 4096

client = OpenAI(api_key=os.environ.get("OPEN_AI_KEY"))




def load_wiki_context(topic: str = "") -> str:
    """Load relevant wiki context for a topic."""
    parts = []

    # Always load concepts
    concepts_dir = WIKI_DIR / "concepts"
    if concepts_dir.exists():
        for path in sorted(concepts_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            # If topic given, only load relevant ones
            if not topic or any(w in text.lower() for w in topic.lower().split()):
                parts.append(f"=== CONCEPT: {path.stem} ===\n{text[:3000]}")

    # Load drug profiles
    drugs_dir = WIKI_DIR / "drugs"
    if drugs_dir.exists():
        for path in sorted(drugs_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            parts.append(f"=== DRUGS: {path.stem} ===\n{text[:2000]}")

    # Load relevant summaries
    summaries_dir = WIKI_DIR / "summaries"
    if summaries_dir.exists():
        for path in sorted(summaries_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="ignore")
            if not topic or any(w in text.lower() for w in topic.lower().split()):
                parts.append(f"=== SUMMARY: {path.stem} ===\n{text[:1500]}")

    return "\n\n---\n\n".join(parts[:20])


def load_concept(concept_name: str) -> str:
    """Load a specific concept article."""
    concepts_dir = WIKI_DIR / "concepts"
    for path in concepts_dir.glob("*.md"):
        if concept_name.lower() in path.stem.lower():
            return path.read_text(encoding="utf-8", errors="ignore")
    return ""


def topic_to_filename(topic: str) -> str:
    slug = re.sub(r'[^a-z0-9]+', '-', topic.lower())[:50].strip('-')
    date = datetime.date.today().isoformat()
    return f"{date}-{slug}.md"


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




MARP_SYSTEM = """You are a biomedical presentation designer creating Marp slide decks
for NAFLD/DILI research. 

Marp is a markdown-based slide format. Here are the rules:
- Start with the Marp frontmatter
- Use --- to separate slides
- Use # for slide titles
- Use ## for section headers within slides  
- Keep each slide focused — max 5-6 bullet points
- Use **bold** for key terms
- Use tables where comparing data
- Include a references slide at the end

CRITICAL: Output ONLY valid Marp markdown. No explanation before or after.
Start directly with the --- frontmatter block.

Marp frontmatter template:
---
marp: true
theme: default
paginate: true
backgroundColor: #ffffff
color: #333333
---
"""

def generate_slides(topic: str, context: str, n_slides: int = 12) -> str:
    """Generate a Marp slide deck for a topic."""

    user = f"""Create a {n_slides}-slide Marp presentation on this topic:

TOPIC: {topic}

RESEARCH CONTEXT:
{context}

Requirements:
- Slide 1: Title slide with topic, subtitle "NAFLD/DILI Research Wiki", date
- Slide 2: Agenda / Overview
- Slides 3-{n_slides-2}: Content slides covering the topic thoroughly
- Second to last slide: Key Takeaways (3-5 bullets)
- Last slide: References (cite the wiki source documents used)

Make it scientifically rigorous and suitable for a research presentation.
Output ONLY the Marp markdown:"""

    return call_gpt(MARP_SYSTEM, user)


def save_slides(topic: str, content: str) -> Path:
    """Save slide deck to wiki/slides/."""
    filename = topic_to_filename(topic)
    path     = SLIDES_DIR / filename

    # Ensure valid Marp frontmatter at top
    if not content.strip().startswith("---"):
        content = "---\nmarp: true\ntheme: default\npaginate: true\n---\n\n" + content

    path.write_text(content, encoding="utf-8")
    return path




def slides_from_topic(topic: str, n_slides: int = 12):
    """Generate slides from a topic using wiki context."""
    print(f"\n[+] Loading wiki context for: '{topic}'...")
    context = load_wiki_context(topic)
    print(f"    Loaded {len(context):,} chars of context")

    print(f"[+] Generating {n_slides} slides with {MODEL}...")
    slides  = generate_slides(topic, context, n_slides)

    path    = save_slides(topic, slides)
    print(f"\n✓ Slides saved: {path}")
    print(f"  Open in Obsidian with Marp plugin to preview")
    print(f"\n--- PREVIEW (first 500 chars) ---")
    print(slides[:500])
    return path


def slides_from_concept(concept_name: str, n_slides: int = 12):
    """Generate slides from a specific concept article."""
    print(f"\n[+] Loading concept: '{concept_name}'...")
    concept_text = load_concept(concept_name)

    if not concept_text:
        print(f"  [!] Concept '{concept_name}' not found in wiki/concepts/")
        print(f"      Available: {[p.stem for p in (WIKI_DIR/'concepts').glob('*.md')]}")
        return

    print(f"    Loaded {len(concept_text):,} chars")
    print(f"[+] Generating {n_slides} slides...")

    slides = generate_slides(concept_name, concept_text, n_slides)
    path   = save_slides(concept_name, slides)

    print(f"\n✓ Slides saved: {path}")
    print(f"  Open in Obsidian with Marp plugin to preview")
    return path


def slides_from_query(question: str, n_slides: int = 10):
    """Run a query then generate slides from the answer."""
    from query import ask, save_query

    print(f"\n[+] Running query: '{question}'...")
    context = load_wiki_context(question)
    answer  = ask(question)
    save_query(question, answer)
    print(f"    Query answered and saved to wiki/queries/")

    print(f"\n[+] Generating slides from answer...")
    slides  = generate_slides(question, answer, n_slides)
    path    = save_slides(f"query-{question}", slides)

    print(f"\n✓ Slides saved: {path}")
    return path


def interactive_mode():
    print("=" * 60)
    print("  NAFLD/DILI Wiki — Slide Generator")
    print("=" * 60)
    print("\nOptions:")
    print("  1. Topic-based slides (uses full wiki context)")
    print("  2. Concept slides (from a specific concept article)")
    print("  3. Query + slides (answer a question, then make slides)")
    print("  Type 'exit' to quit\n")

    while True:
        choice = input("Choose [1/2/3]: ").strip()

        if choice.lower() in ["exit", "quit"]:
            break

        elif choice == "1":
            topic    = input("Topic: ").strip()
            n_slides = input("Number of slides [12]: ").strip()
            n_slides = int(n_slides) if n_slides.isdigit() else 12
            slides_from_topic(topic, n_slides)

        elif choice == "2":
            concepts = [p.stem for p in (WIKI_DIR / "concepts").glob("*.md")]
            print(f"Available concepts: {', '.join(concepts)}")
            concept  = input("Concept name: ").strip()
            n_slides = input("Number of slides [12]: ").strip()
            n_slides = int(n_slides) if n_slides.isdigit() else 12
            slides_from_concept(concept, n_slides)

        elif choice == "3":
            question = input("Question: ").strip()
            n_slides = input("Number of slides [10]: ").strip()
            n_slides = int(n_slides) if n_slides.isdigit() else 10
            slides_from_query(question, n_slides)

        else:
            print("  Enter 1, 2, or 3")

        print()




def main():
    parser = argparse.ArgumentParser(description="Generate Marp slides from wiki")
    parser.add_argument("topic",         nargs="?", help="Topic for slides")
    parser.add_argument("--concept",     help="Generate from a concept article")
    parser.add_argument("--query",       help="Run a query then generate slides")
    parser.add_argument("--slides",      type=int, default=12, help="Number of slides")
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args()

    if args.interactive or (not args.topic and not args.concept and not args.query):
        interactive_mode()
    elif args.concept:
        slides_from_concept(args.concept, args.slides)
    elif args.query:
        slides_from_query(args.query, args.slides)
    elif args.topic:
        slides_from_topic(args.topic, args.slides)


if __name__ == "__main__":
    main()