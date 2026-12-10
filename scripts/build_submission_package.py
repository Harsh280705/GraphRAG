"""Build a clean, review-safe GraphRAG submission package.

The package is created under ``submission/`` and intentionally excludes the
real ``.env``, the local Neo4j database, the virtual environment, logs, caches,
agent tooling, and nested submission archives.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import zipfile
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SUBMISSION_ROOT = PROJECT_ROOT / "submission"

TOP_LEVEL_FILES = [
    "README.md",
    ".env.example",
    ".gitignore",
    "requirements.txt",
    "app.py",
    "conftest.py",
    "pytest.ini",
]
SOURCE_DIRS = [
    "config",
    "src",
    "scripts",
    "tests",
    "notebooks",
    "reports",
]
DATA_FILES = [
    "data/README.md",
    "data/raw/pubmedqa_articles_200.json",
    "data/processed/pubmedqa_matched_by_pubid_200.json",
    "data/chunks/pubmedqa_200_fixed_chunks.jsonl",
    "data/chunks/pubmedqa_200_sentence_chunks.jsonl",
    "data/chunks/pubmedqa_200_semantic_chunks.jsonl",
    "data/raw/pubmed_5000_verified.json",
    "data/processed/pubmed_5000_verified.json",
    "data/chunks/pubmed_verified_fixed_chunks.jsonl",
    "data/chunks/pubmed_verified_sentence_chunks.jsonl",
    "data/chunks/pubmed_verified_semantic_chunks.jsonl",
]
REQUIRED_FILES = [
    "README.md",
    ".env.example",
    "requirements.txt",
    "app.py",
    "pytest.ini",
    "config/settings.py",
    "src/evaluation/evaluation.py",
    "scripts/run_evaluation.py",
    "tests/test_evaluation.py",
    "reports/evaluation/final_evaluation_report.md",
    "reports/evaluation/final_evaluation_report_20261210.md",
    "reports/evaluation/uniform_generation_pubmed_verified_20261210.json",
    "reports/evaluation/uniform_generation_pubmed_verified_20261210_verification.json",
    "reports/evaluation/current_graph_retrieval_comparison_200_20261210.json",
    "reports/compliance/FINAL_COMPLETION_AUDIT_20261210.md",
    "reports/compliance/FINAL_SUBMISSION_CHECKLIST_20261210.md",
    "reports/compliance/neo4j_final_verification_20261210.json",
    "reports/compliance/source_attribution_uniform_20261210.json",
    "reports/compliance/fixed_chunk_reconstruction_20261210.json",
    "reports/compliance/UI_TRANSFORMATION_PLAN.md",
    "reports/compliance/FINAL_UI_AND_PRODUCT_QUALITY_AUDIT.md",
    "reports/compliance/FINAL_LIVE_APPLICATION_VERIFICATION.md",
    "reports/compliance/LIVE_VERIFICATION_PROGRESS.md",
    "tests/test_citations_graph3d.py",
    "data/processed/pubmedqa_matched_by_pubid_200.json",
    "data/chunks/pubmedqa_200_semantic_chunks.jsonl",
]
IGNORE_PATTERNS = [
    "__pycache__",
    ".pytest_cache",
    ".evaluation_cache",
    ".venv",
    ".neo4j",
    ".git",
    ".github",
    "logs",
    "submission",
    "*.pyc",
    "*.pyo",
    "*.log",
    "*.checkpoint.json",
    "*.tmp",
    ".env",
    "auth.ini",
    "audit_results.json",
    "FINAL_COMPLETION_AUDIT.md",
    "FINAL_COMPLETION_RESULTS.json",
    "FINAL_REMEDIATION_PLAN.md",
    "FINAL_SUBMISSION_CHECKLIST.md",
    "GRAPHRAG_IMPLEMENTATION_AUDIT.md",
]
FORBIDDEN_PARTS = {
    ".neo4j",
    ".venv",
    ".git",
    ".github",
    "logs",
    "submission",
    "__pycache__",
    ".pytest_cache",
}
FORBIDDEN_NAMES = {".env", "auth.ini"}
SKIP_SECRET_SCAN = {"scripts/build_submission_package.py"}
PLACEHOLDER_VALUES = {
    "",
    "...",
    "your_password_here",
    "your_openai_api_key_here",
    "changeme",
    "<your-password>",
    "<your-key>",
}
KEY_LINE_PATTERN = re.compile(
    r"^(?P<key>NEO4J_PASSWORD|OPENAI_API_KEY|NCBI_API_KEY)\s*=\s*(?P<value>.*)$",
    re.IGNORECASE,
)
GENERIC_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"neo4j:SHA-256,[0-9a-f]{20,}"),
]


def _ignore(directory: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name in IGNORE_PATTERNS
        or name.endswith((".pyc", ".pyo", ".checkpoint.json"))
    }


def _copy_dir(relative: str, package_dir: Path) -> None:
    source = PROJECT_ROOT / relative
    if not source.is_dir():
        raise FileNotFoundError(f"Missing source directory: {source}")
    destination = package_dir / relative
    shutil.copytree(source, destination, dirs_exist_ok=True, ignore=_ignore)


def _copy_file(relative: str, package_dir: Path) -> None:
    source = PROJECT_ROOT / relative
    if not source.is_file():
        raise FileNotFoundError(f"Missing source file: {source}")
    destination = package_dir / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _scan_for_secrets(package_dir: Path) -> list[str]:
    issues: list[str] = []
    for path in sorted(package_dir.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(package_dir).as_posix()
        if relative in SKIP_SECRET_SCAN:
            continue
        if set(Path(relative).parts) & FORBIDDEN_PARTS:
            issues.append(f"forbidden path: {relative}")
            continue
        if path.name in FORBIDDEN_NAMES:
            issues.append(f"forbidden file: {relative}")
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            match = KEY_LINE_PATTERN.match(line.strip())
            if match:
                value = match.group("value").strip().strip("\"'")
                is_code_reference = value.startswith(
                    ("settings.", "self.", "os.", "config.", "_get_", "getenv(")
                )
                if value.lower() not in PLACEHOLDER_VALUES and not is_code_reference:
                    issues.append(f"credential-like value in {relative}")
            for pattern in GENERIC_SECRET_PATTERNS:
                if pattern.search(line):
                    issues.append(f"secret pattern in {relative}")
                    break
    return sorted(set(issues))


def _write_manifest(package_dir: Path, zip_path: Path | None = None) -> None:
    files = sorted(
        path for path in package_dir.rglob("*") if path.is_file()
    )
    lines = [
        "# GraphRAG Submission Manifest",
        "",
        f"- Generated: {date.today().isoformat()}",
        f"- File count including this manifest: {len(files) + 1}",
        f"- Files listed below (manifest does not hash itself): {len(files)}",
        "",
        "## Files",
        "",
        "| Path | Bytes | SHA-256 |",
        "|---|---:|---|",
    ]
    for path in files:
        relative = path.relative_to(package_dir).as_posix()
        lines.append(
            f"| `{relative}` | {path.stat().st_size} | `{_sha256(path)}` |"
        )
    lines.extend(
        [
            "",
            "## Excluded by design",
            "",
            "- `.env` (real credentials)",
            "- `.neo4j/` (local database and credential hashes)",
            "- `.venv/` (local environment)",
            "- `logs/`, `__pycache__/`, `.pytest_cache/`",
            "- `.github/` (agent tooling)",
            "- nested `submission/` archives",
            "",
        ]
    )
    (package_dir / "SUBMISSION_MANIFEST.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def _zip_package(package_dir: Path) -> Path:
    zip_path = SUBMISSION_ROOT / f"{package_dir.name}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(package_dir.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(SUBMISSION_ROOT))
    return zip_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--name",
        default=f"GraphRAG_submission_{date.today().isoformat()}",
        help="Package directory name under submission/.",
    )
    args = parser.parse_args()

    package_dir = SUBMISSION_ROOT / args.name
    if package_dir.exists():
        shutil.rmtree(package_dir)
    package_dir.mkdir(parents=True)

    for relative in TOP_LEVEL_FILES:
        _copy_file(relative, package_dir)
    for relative in SOURCE_DIRS:
        _copy_dir(relative, package_dir)
    for relative in DATA_FILES:
        _copy_file(relative, package_dir)

    missing = [
        relative
        for relative in REQUIRED_FILES
        if not (package_dir / relative).is_file()
    ]
    if missing:
        raise SystemExit("Package is missing required files: " + ", ".join(missing))

    issues = _scan_for_secrets(package_dir)
    if issues:
        raise SystemExit(
            "Secret/security scan failed:\n- " + "\n- ".join(issues)
        )

    _write_manifest(package_dir)
    zip_path = _zip_package(package_dir)
    zip_hash = _sha256(zip_path)
    (zip_path.parent / (zip_path.name + ".sha256")).write_text(
        f"{zip_hash}  {zip_path.name}\n", encoding="utf-8"
    )
    print(f"PACKAGE={package_dir}")
    print(f"ZIP={zip_path}")
    print(f"ZIP_SHA256={zip_hash}")
    print(f"FILES={sum(1 for p in package_dir.rglob('*') if p.is_file())}")
    print(f"BYTES={zip_path.stat().st_size}")


if __name__ == "__main__":
    main()

