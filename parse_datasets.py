"""
parse_datasets.py
-----------------
Converts dataset files in raw/ (xlsx, csv) into markdown summaries.
"""

import pandas as pd
from pathlib import Path
import re

RAW_DIR = Path("raw")


def clean_col(col):
    """Normalize column name to lowercase snake_case."""
    return re.sub(r'\s+', '_', str(col).strip().lower())


def df_to_md_table(df, max_rows=100):
    """Convert dataframe to markdown table string."""
    df = df.head(max_rows)
    return df.to_markdown(index=False)


# ── DILIrank handler ──────────────────────────────────────────────────────────

def parse_dilirank(path: Path):
    print(f"  [+] Parsing DILIrank: {path.name}")

    if path.suffix == ".xlsx":
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path)

    df.columns = [clean_col(c) for c in df.columns]
    print(f"      Columns: {list(df.columns)}")
    print(f"      Rows: {len(df)}")

    # Try to find key columns flexibly
    drug_col  = next((c for c in df.columns if 'drug' in c or 'compound' in c or 'name' in c), df.columns[0])
    rank_col  = next((c for c in df.columns if 'rank' in c or 'dili' in c or 'severity' in c or 'label' in c), None)

    # Summary stats
    summary = f"## DILIrank 2.0 Dataset Summary\n\n"
    summary += f"- **Total drugs:** {len(df)}\n"

    if rank_col:
        counts = df[rank_col].value_counts()
        summary += f"- **DILI concern categories:**\n"
        for cat, count in counts.items():
            summary += f"  - {cat}: {count}\n"

    summary += f"\n---\n\n"

    # High concern drugs table
    if rank_col:
        high = df[df[rank_col].astype(str).str.contains('Most-DILI|High|Severe|most', case=False, na=False)]
        if not high.empty:
            summary += f"## Most DILI-Concern Drugs ({len(high)} total)\n\n"
            summary += df_to_md_table(high[[drug_col, rank_col] + [c for c in df.columns if c not in [drug_col, rank_col]][:4]])
            summary += "\n\n---\n\n"

    # Full table (first 200 rows)
    summary += f"## Full Dataset (first 200 rows)\n\n"
    summary += df_to_md_table(df, max_rows=200)

    # Save
    out_path = RAW_DIR / "dilirank-dataset.md"
    header = """---
source: FDA DILIrank 2.0 Dataset
title: Drug-Induced Liver Injury Rank (DILIrank 2.0)
type: dataset
ingested: auto
---

# DILIrank 2.0 — FDA Drug-Induced Liver Injury Rankings

"""
    out_path.write_text(header + summary, encoding="utf-8")
    print(f"      → saved as dilirank-dataset.md")
    return True


# ── CTD handler ───────────────────────────────────────────────────────────────

def parse_ctd(path: Path):
    print(f"  [+] Parsing CTD dataset: {path.name}")

    # CTD files often have comment lines starting with #
    df = pd.read_csv(path, comment='#', low_memory=False)
    df.columns = [clean_col(c) for c in df.columns]
    print(f"      Columns: {list(df.columns)}")
    print(f"      Rows: {len(df)}")

    summary = ""

    # Detect what kind of CTD export this is
    if any('gene' in c for c in df.columns):
        gene_col = next((c for c in df.columns if 'gene' in c and 'symbol' in c), 
                        next((c for c in df.columns if 'gene' in c), df.columns[0]))
        summary += f"## CTD Gene Dataset Summary\n\n"
        summary += f"- **Total entries:** {len(df)}\n"
        summary += f"- **Unique genes:** {df[gene_col].nunique() if gene_col in df.columns else 'N/A'}\n\n"
        summary += "---\n\n"
        summary += f"## Data (first 200 rows)\n\n"
        summary += df_to_md_table(df, max_rows=200)
    else:
        summary += f"## CTD Dataset Summary\n\n"
        summary += f"- **Total entries:** {len(df)}\n\n"
        summary += "---\n\n"
        summary += f"## Data (first 200 rows)\n\n"
        summary += df_to_md_table(df, max_rows=200)

    # Save with filename based on original
    stem    = re.sub(r'[^a-z0-9]+', '-', path.stem.lower())[:50]
    out_path = RAW_DIR / f"ctd-{stem}.md"
    header = f"""---
source: CTD (Comparative Toxicogenomics Database)
title: CTD Export — {path.name}
type: dataset
ingested: auto
---

# CTD Dataset — {path.name}

"""
    out_path.write_text(header + summary, encoding="utf-8")
    print(f"      → saved as ctd-{stem}.md")
    return True


# ── Generic CSV/XLSX handler ──────────────────────────────────────────────────

def parse_generic(path: Path):
    print(f"  [+] Parsing generic dataset: {path.name}")

    if path.suffix == ".xlsx":
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path, low_memory=False)

    df.columns = [clean_col(c) for c in df.columns]

    summary  = f"## Dataset Summary\n\n"
    summary += f"- **Rows:** {len(df)}\n"
    summary += f"- **Columns:** {', '.join(df.columns)}\n\n"
    summary += "---\n\n"
    summary += f"## Data (first 200 rows)\n\n"
    summary += df_to_md_table(df, max_rows=200)

    stem     = re.sub(r'[^a-z0-9]+', '-', path.stem.lower())[:50]
    out_path = RAW_DIR / f"dataset-{stem}.md"
    header   = f"""---
source: local file
title: {path.name}
type: dataset
ingested: auto
---

# {path.name}

"""
    out_path.write_text(header + summary, encoding="utf-8")
    print(f"      → saved as dataset-{stem}.md")
    return True


# ── Main ──────────────────────────────────────────────────────────────────────

def parse_all_datasets():
    # Find all xlsx and csv files in raw/
    files = list(RAW_DIR.glob("*.xlsx")) + list(RAW_DIR.glob("*.csv"))

    if not files:
        print("[!] No .xlsx or .csv files found in raw/")
        print("    Drop your dataset files into raw/ and run again.")
        return

    print(f"[+] Found {len(files)} dataset files in raw/\n")

    for path in files:
        name_lower = path.name.lower()
        try:
            if 'dili' in name_lower and ('rank' in name_lower or 'xlsx' in name_lower):
                parse_dilirank(path)
            elif 'ctd' in name_lower:
                parse_ctd(path)
            else:
                parse_generic(path)
        except Exception as e:
            print(f"  [!] Failed: {path.name} — {e}")

    print(f"\n✓ Done — markdown files saved in raw/")


if __name__ == "__main__":
    parse_all_datasets()