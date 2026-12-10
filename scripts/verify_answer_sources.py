"""Audit that PMID citations in generated answers came from retrieved sources."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PMID_PATTERN = re.compile(r"(?i)\bPMID\s*:\s*(\d{4,9})\b")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    source_path = Path(args.results)
    output_path = Path(args.output)
    if not source_path.is_absolute():
        source_path = ROOT / source_path
    if not output_path.is_absolute():
        output_path = ROOT / output_path
    data = json.loads(source_path.read_text(encoding="utf-8"))
    rows = ((data.get("generation") or {}).get("per_question") or [])
    audited = []
    for row in rows:
        if row.get("status") != "ok":
            continue
        answer = str(row.get("answer") or row.get("generated_answer") or "")
        cited = sorted(set(PMID_PATTERN.findall(answer)))
        retrieved = {
            str(value).split(":", 1)[-1]
            for value in (row.get("source_article_ids") or [])
            if str(value).split(":", 1)[-1].isdigit()
        }
        unsupported = sorted(set(cited) - retrieved)
        audited.append(
            {
                "index": row.get("index"),
                "question_id": row.get("question_id"),
                "citation_pmids": cited,
                "retrieved_source_pmids": sorted(retrieved),
                "unsupported_citation_pmids": unsupported,
                "has_pmid_citation": bool(cited),
                "all_citations_retrieved": not unsupported,
            }
        )
    payload = {
        "results_path": str(source_path),
        "questions_audited": len(audited),
        "questions_with_pmid_citation": sum(r["has_pmid_citation"] for r in audited),
        "questions_with_only_retrieved_citations": sum(
            r["has_pmid_citation"] and r["all_citations_retrieved"] for r in audited
        ),
        "unsupported_citation_count": sum(
            len(r["unsupported_citation_pmids"]) for r in audited
        ),
        "per_question": audited,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in payload.items() if k != "per_question"}, indent=2))
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
