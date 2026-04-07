"""
ingest.py
---------
A simple script to ingest content from a list of URLs specified in `sources.md`.
"""

import os
import re
import time
import hashlib
import requests
import trafilatura
from pathlib import Path
from tqdm import tqdm
from urllib.parse import urlparse


SOURCES_FILE = "sources.md"
RAW_DIR      = Path("raw")
RAW_DIR.mkdir(exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (research bot; contact: you@email.com)"
}



def extract_links_from_md(filepath: str) -> list[dict]:
    """
    Extracts all URLs from a markdown file.
    Supports:
      - [Title](url)
      - bare https://... links
      - PubMed IDs: PMID:12345678
    Returns list of {"url": ..., "title": ...}
    """
    links = []
    seen  = set()

    with open(filepath, "r") as f:
        content = f.read()

    # Named markdown links: [Title](url)
    for title, url in re.findall(r'\[([^\]]+)\]\((https?://[^\)]+)\)', content):
        if url not in seen:
            links.append({"url": url, "title": title.strip()})
            seen.add(url)

    # Bare URLs
    for url in re.findall(r'(?<!\()(https?://[^\s\)]+)', content):
        if url not in seen:
            links.append({"url": url, "title": ""})
            seen.add(url)

    
    for pmid in re.findall(r'PMID[:\s]+(\d{7,8})', content):
        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        if url not in seen:
            links.append({"url": url, "title": f"PMID {pmid}"})
            seen.add(url)

    return links


def url_to_filename(url: str, title: str = "") -> str:
    """Deterministic filename from URL slug + hash suffix."""
    parsed = urlparse(url)
    slug   = re.sub(r'[^a-z0-9]+', '-', parsed.path.lower()).strip('-')
    slug   = slug[:60] if slug else "doc"
    suffix = hashlib.md5(url.encode()).hexdigest()[:6]
    return f"{slug}-{suffix}.md"


def fetch_pubmed(pmid: str) -> dict | None:
    """
    Fetch structured metadata from NCBI eutils (free, no API key needed).
    Returns dict with title, abstract, authors, journal, year.
    """
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    try:
        # Get metadata as JSON
        r = requests.get(
            f"{base}/esummary.fcgi",
            params={"db": "pubmed", "id": pmid, "retmode": "json"},
            headers=HEADERS, timeout=15
        )
        r.raise_for_status()
        data    = r.json()["result"][pmid]
        title   = data.get("title", "")
        journal = data.get("source", "")
        year    = data.get("pubdate", "")[:4]
        authors = ", ".join(
            a["name"] for a in data.get("authors", [])[:5]
        )

        # Get abstract
        r2 = requests.get(
            f"{base}/efetch.fcgi",
            params={"db": "pubmed", "id": pmid, "rettype": "abstract", "retmode": "text"},
            headers=HEADERS, timeout=15
        )
        r2.raise_for_status()
        abstract_raw = r2.text

        return {
            "title":    title,
            "authors":  authors,
            "journal":  journal,
            "year":     year,
            "abstract": abstract_raw.strip(),
            "pmid":     pmid,
        }
    except Exception as e:
        print(f"  [!] PubMed fetch failed for PMID {pmid}: {e}")
        return None


def fetch_generic_url(url: str) -> str | None:
    """Fetch and clean any URL using trafilatura."""
    try:
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return None
        text = trafilatura.extract(
            downloaded,
            include_tables=True,
            include_links=True,
            output_format="markdown"
        )
        return text
    except Exception as e:
        print(f"  [!] Failed to fetch {url}: {e}")
        return None


def pubmed_id_from_url(url: str) -> str | None:
    """Extract PMID from a PubMed URL."""
    m = re.search(r'pubmed\.ncbi\.nlm\.nih\.gov/(\d+)', url)
    return m.group(1) if m else None


def format_pubmed_md(meta: dict) -> str:
    """Render PubMed metadata as a clean markdown document."""
    return f"""# {meta['title']}

**Authors:** {meta['authors']}
**Journal:** {meta['journal']} ({meta['year']})
**PMID:** {meta['pmid']}
**Source:** https://pubmed.ncbi.nlm.nih.gov/{meta['pmid']}/

---

## Abstract

{meta['abstract']}

---

*Ingested by ingest.py*
"""


def save_raw(filename: str, content: str, url: str, title: str):
    """Save content to raw/ with a metadata header."""
    header = f"""---
source: {url}
title: {title or 'Untitled'}
ingested: {time.strftime('%Y-%m-%d')}
---

"""
    path = RAW_DIR / filename
    path.write_text(header + content, encoding="utf-8")
    return path




def ingest_all():
    if not os.path.exists(SOURCES_FILE):
        print(f"[!] {SOURCES_FILE} not found. Create it and add your links.")
        return

    links = extract_links_from_md(SOURCES_FILE)
    print(f"[+] Found {len(links)} links in {SOURCES_FILE}\n")

    skipped  = 0
    success  = 0
    failed   = 0

    for item in tqdm(links, desc="Ingesting"):
        url   = item["url"]
        title = item["title"]

        filename = url_to_filename(url, title)
        outpath  = RAW_DIR / filename

        # Skip already ingested
        if outpath.exists():
            skipped += 1
            continue

        # PubMed: use structured API
        pmid = pubmed_id_from_url(url)
        if pmid:
            meta = fetch_pubmed(pmid)
            if meta:
                content = format_pubmed_md(meta)
                title   = title or meta["title"]
                save_raw(filename, content, url, title)
                success += 1
            else:
                failed += 1
        else:
            # Generic URL
            content = fetch_generic_url(url)
            if content:
                save_raw(filename, content, url, title)
                success += 1
            else:
                failed += 1

        time.sleep(0.5)  # be polite

    print(f"\n✓ Done — {success} saved, {skipped} skipped, {failed} failed")
    print(f"  Raw files in: {RAW_DIR.resolve()}")


if __name__ == "__main__":
    ingest_all()