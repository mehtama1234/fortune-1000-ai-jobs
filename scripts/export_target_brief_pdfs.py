"""Render print-ready US-Letter Signal Desk PDFs for all 20 flagship F1000 target briefs."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BRIEFS_MD_DIR = REPO_ROOT / "reports" / "target-briefs"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "docs" / "briefs"
DEFAULT_MANIFEST_NAME = "briefs_pdf_manifest.json"
CONTRACT_ID = "fortune_1000_ai_jobs.target_brief_pdfs.v1"
MIN_PDF_BYTES = 10 * 1024

FLAGSHIP_PDF_SLUGS: tuple[str, ...] = (
    "nvidia",
    "booz-allen",
    "state-street",
    "adobe",
    "capital-one",
    "varian-medical",
    "hp",
    "mastercard",
    "micron",
    "mckesson",
    "intel",
    "merck",
    "general-mills",
    "hartford",
    "chubb",
    "visa",
    "coca-cola",
    "pall",
    "equinix",
    "honeywell",
)

_INLINE_TOKEN_RE = re.compile(
    r"(`[^`]+`|\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*|\*[^*]+\*)"
)


def _render_inline_markdown(text: str) -> str:
    """Convert inline Markdown (code, links, bold, italic) to escaped HTML."""
    parts: list[str] = []
    pos = 0
    for match in _INLINE_TOKEN_RE.finditer(text):
        start, end = match.span()
        if start > pos:
            parts.append(html.escape(text[pos:start], quote=True))
        token = match.group(0)
        if token.startswith("`") and token.endswith("`"):
            parts.append(f"<code>{html.escape(token[1:-1], quote=True)}</code>")
        elif token.startswith("[") and "](" in token and token.endswith(")"):
            mid = token.index("](")
            label = token[1:mid]
            href = token[mid + 2 : -1]
            parts.append(
                f'<a href="{html.escape(href, quote=True)}">'
                f"{html.escape(label, quote=True)}</a>"
            )
        elif token.startswith("**") and token.endswith("**"):
            parts.append(f"<strong>{html.escape(token[2:-2], quote=True)}</strong>")
        elif token.startswith("*") and token.endswith("*"):
            parts.append(f"<em>{html.escape(token[1:-1], quote=True)}</em>")
        else:
            parts.append(html.escape(token, quote=True))
        pos = end
    if pos < len(text):
        parts.append(html.escape(text[pos:], quote=True))
    return "".join(parts)


def _split_table_row(line: str) -> list[str]:
    """Split a Markdown pipe table row while honoring escaped pipes (\\|)."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(stripped)
    while i < n:
        ch = stripped[i]
        if ch == "\\" and i + 1 < n and stripped[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _is_table_separator(line: str) -> bool:
    cells = _split_table_row(line)
    if not cells:
        return False
    return all(bool(re.fullmatch(r":?-{3,}:?", c)) for c in cells)


def _markdown_to_html(md_text: str) -> tuple[str, str]:
    """Parse a target brief Markdown document into (h1_title, body_html)."""
    lines = md_text.splitlines()
    title = "Enterprise Target Brief"
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        raw = lines[i]
        stripped = raw.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("# ") and title == "Enterprise Target Brief":
            title = stripped[2:].strip()
            i += 1
            continue

        if stripped.startswith("## "):
            heading = _render_inline_markdown(stripped[3:].strip())
            out.append(f"<h2>{heading}</h2>")
            i += 1
            continue

        if stripped.startswith("### "):
            heading = _render_inline_markdown(stripped[4:].strip())
            out.append(f"<h3>{heading}</h3>")
            i += 1
            continue

        if stripped == "---":
            out.append("<hr />")
            i += 1
            continue

        # Markdown table
        if (
            stripped.startswith("|")
            and i + 1 < n
            and lines[i + 1].strip().startswith("|")
            and _is_table_separator(lines[i + 1])
        ):
            headers = _split_table_row(stripped)
            i += 2
            body_rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                body_rows.append(_split_table_row(lines[i]))
                i += 1

            is_kv = len(headers) == 2 and headers[0].lower() == "field"
            table_cls = "brief-table kv-table" if is_kv else "brief-table postings-table"
            th_html = "".join(
                f"<th>{_render_inline_markdown(h)}</th>" for h in headers
            )
            tr_blocks: list[str] = []
            for row in body_rows:
                padded = row + [""] * max(0, len(headers) - len(row))
                tds = "".join(
                    f"<td>{_render_inline_markdown(cell)}</td>"
                    for cell in padded[: len(headers)]
                )
                tr_blocks.append(f"<tr>{tds}</tr>")
            out.append(
                f'<div class="table-frame"><table class="{table_cls}">'
                f"<thead><tr>{th_html}</tr></thead>"
                f"<tbody>{''.join(tr_blocks)}</tbody>"
                "</table></div>"
            )
            continue

        # Unordered list
        if stripped.startswith("- "):
            items: list[str] = []
            while i < n and lines[i].strip().startswith("- "):
                items.append(
                    f"<li>{_render_inline_markdown(lines[i].strip()[2:].strip())}</li>"
                )
                i += 1
            out.append(f'<ul class="brief-list">{"".join(items)}</ul>')
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{_render_inline_markdown(item_text)}</li>")
                i += 1
            out.append(f'<ol class="brief-ol">{"".join(items)}</ol>')
            continue

        # Paragraph
        para_lines: list[str] = [stripped]
        i += 1
        while (
            i < n
            and lines[i].strip()
            and not lines[i].strip().startswith(("#", "|", "- ", "---"))
            and not re.match(r"^\d+\.\s+", lines[i].strip())
        ):
            para_lines.append(lines[i].strip())
            i += 1
        out.append(f"<p>{_render_inline_markdown(' '.join(para_lines))}</p>")

    return title, "\n".join(out)


def build_print_html(slug: str, md_text: str) -> str:
    """Wrap a target brief Markdown document in a zero-CDN Signal Desk print HTML template."""
    title, body_html = _markdown_to_html(md_text)
    esc_title = html.escape(title, quote=True)
    esc_slug = html.escape(slug, quote=True)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{esc_title} — Signal Desk Brief</title>
<style>
  @page {{
    size: letter;
    margin: 0.5in 0.55in 0.55in 0.55in;
  }}

  :root {{
    --paper: #f3ede2;
    --paper-card: #faf6ee;
    --paper-inset: #ebe2d3;
    --ink: #1f1b18;
    --ink-muted: #5a5148;
    --ink-faint: #7b7065;
    --rust: #9a4a22;
    --rust-dark: #783717;
    --rule: #d5c9b6;
    --rule-strong: #b9aa93;
    --font-serif: Georgia, "Iowan Old Style", "Palatino Linotype", "Times New Roman", serif;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  }}

  * {{ box-sizing: border-box; }}

  html, body {{
    margin: 0;
    padding: 0;
    background: var(--paper);
    color: var(--ink);
    font-family: var(--font-sans);
    font-size: 9.5pt;
    line-height: 1.44;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}

  .sheet {{
    background: var(--paper);
    padding: 2pt 0 6pt;
  }}

  .masthead {{
    background: var(--paper-card);
    border: 1px solid var(--rule-strong);
    border-top: 3px solid var(--ink);
    border-radius: 4px;
    padding: 12pt 14pt 11pt;
    margin-bottom: 12pt;
  }}

  .eyebrow {{
    font-family: var(--font-mono);
    font-size: 7.5pt;
    letter-spacing: 0.11em;
    text-transform: uppercase;
    color: var(--rust);
    font-weight: 700;
    margin-bottom: 4pt;
  }}

  h1 {{
    font-family: var(--font-serif);
    font-size: 16.5pt;
    line-height: 1.16;
    letter-spacing: -0.015em;
    margin: 0 0 4pt;
    color: var(--ink);
  }}

  .masthead-meta {{
    font-family: var(--font-mono);
    font-size: 7.5pt;
    color: var(--ink-muted);
    margin: 0;
  }}

  h2 {{
    font-family: var(--font-serif);
    font-size: 11.5pt;
    line-height: 1.25;
    color: var(--ink);
    margin: 13pt 0 6pt;
    padding-bottom: 3pt;
    border-bottom: 1.2px solid var(--rule-strong);
    page-break-after: avoid;
    break-after: avoid;
  }}

  h3 {{
    font-family: var(--font-serif);
    font-size: 10pt;
    color: var(--rust-dark);
    margin: 10pt 0 4pt;
    page-break-after: avoid;
    break-after: avoid;
  }}

  p {{
    margin: 5pt 0;
    color: var(--ink);
  }}

  a {{
    color: var(--rust);
    text-decoration: none;
    word-break: break-word;
  }}

  code {{
    font-family: var(--font-mono);
    font-size: 8.2pt;
    background: var(--paper-inset);
    color: var(--ink);
    padding: 0.5pt 3.5pt;
    border-radius: 2.5px;
  }}

  hr {{
    border: 0;
    border-top: 1px solid var(--rule);
    margin: 10pt 0;
  }}

  .table-frame {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-radius: 4px;
    padding: 0;
    margin: 6pt 0 10pt;
    overflow: hidden;
  }}

  table.brief-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 8.2pt;
    line-height: 1.32;
  }}

  table.brief-table thead {{
    display: table-header-group;
  }}

  table.brief-table tr {{
    break-inside: avoid;
    page-break-inside: avoid;
  }}

  table.brief-table th {{
    text-align: left;
    font-family: var(--font-mono);
    font-size: 7.2pt;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--ink-muted);
    background: var(--paper-inset);
    padding: 5pt 6pt;
    border-bottom: 1px solid var(--rule-strong);
  }}

  table.brief-table td {{
    padding: 4.2pt 6pt;
    border-bottom: 1px solid var(--rule);
    vertical-align: top;
    color: var(--ink);
    overflow-wrap: anywhere;
  }}

  table.brief-table tbody tr:last-child td {{
    border-bottom: 0;
  }}

  table.kv-table td:first-child {{
    width: 30%;
    font-family: var(--font-mono);
    font-size: 7.8pt;
    color: var(--ink-muted);
    font-weight: 600;
  }}

  table.postings-table th:nth-child(1),
  table.postings-table td:nth-child(1) {{ width: 37%; font-weight: 500; }}
  table.postings-table th:nth-child(2),
  table.postings-table td:nth-child(2) {{ width: 25%; color: var(--ink-muted); }}
  table.postings-table th:nth-child(3),
  table.postings-table td:nth-child(3) {{ width: 15%; color: var(--ink-muted); }}
  table.postings-table th:nth-child(4),
  table.postings-table td:nth-child(4) {{ width: 16%; font-family: var(--font-mono); font-size: 7.6pt; }}
  table.postings-table th:nth-child(5),
  table.postings-table td:nth-child(5) {{ width: 7%; font-family: var(--font-mono); font-size: 7.6pt; text-align: right; }}

  ul.brief-list, ol.brief-ol {{
    margin: 5pt 0 9pt;
    padding-left: 16pt;
  }}

  ul.brief-list li, ol.brief-ol li {{
    margin-bottom: 4pt;
    break-inside: avoid;
    page-break-inside: avoid;
  }}

  .boundary-footer {{
    margin-top: 14pt;
    background: var(--paper-card);
    border: 1px solid var(--rule-strong);
    border-top: 2.5px solid var(--rust);
    border-radius: 4px;
    padding: 10pt 12pt;
    break-inside: avoid;
    page-break-inside: avoid;
  }}

  .boundary-footer h2 {{
    margin: 0 0 5pt;
    padding-bottom: 3pt;
    font-size: 10pt;
    border-bottom: 1px solid var(--rule);
  }}

  .boundary-footer ul {{
    margin: 0 0 6pt;
    padding-left: 15pt;
    font-size: 8pt;
    color: var(--ink-muted);
    line-height: 1.38;
  }}

  .boundary-footer li {{
    margin-bottom: 3pt;
  }}

  .boundary-footer li strong {{
    color: var(--ink);
  }}

  .colophon {{
    font-family: var(--font-mono);
    font-size: 7.2pt;
    color: var(--ink-faint);
    border-top: 1px solid var(--rule);
    padding-top: 5pt;
    margin: 0;
  }}
</style>
</head>
<body>
<main class="sheet">
  <header class="masthead">
    <div class="eyebrow">Signal Desk · Fortune 1000 AI Hiring Audit · Flagship Target Brief</div>
    <h1>{esc_title}</h1>
    <p class="masthead-meta">Edition: 2027 · Brief ID: {esc_slug}_brief_2027 · Print-Ready US Letter · Zero-CDN Static Render</p>
  </header>

  <article class="brief-body">
    {body_html}
  </article>

  <footer class="boundary-footer">
    <h2>What This Does Not Show</h2>
    <ul>
      <li><strong>Internal headcount &amp; backfills:</strong> Public ATS and LinkedIn listings reflect externally advertised requisitions captured at snapshot time, not confidential internal transfers, executive search mandates, or closed requisitions.</li>
      <li><strong>Total compensation equity &amp; bonus:</strong> Disclosed salary ranges reflect base-salary bands stated in public job descriptions only; RSU grants, sign-on packages, and annual bonuses are excluded unless explicitly quoted.</li>
      <li><strong>Commercial endorsement:</strong> Inclusion of any enterprise in this brief represents independent public job-market research and technical interview preparation, not an existing vendor relationship or endorsement.</li>
      <li><strong>Unindexed private portals:</strong> Companies behind WAF or anti-bot gates are logged explicitly in the main audit ledger with zero bypass attempts.</li>
    </ul>
    <p class="colophon">
      Signal Desk · Fortune 1000 AI Jobs · Source: reports/target-briefs/{esc_slug}-brief.md
    </p>
  </footer>
</main>
</body>
</html>
"""


def export_target_brief_pdfs(
    briefs_md_dir: Path = DEFAULT_BRIEFS_MD_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    slugs: tuple[str, ...] = FLAGSHIP_PDF_SLUGS,
) -> dict[str, Any]:
    """Render all flagship Markdown target briefs to US-Letter PDFs and write manifest."""
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_entries: list[dict[str, Any]] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for slug in slugs:
                md_path = briefs_md_dir / f"{slug}-brief.md"
                if not md_path.is_file():
                    raise FileNotFoundError(f"Missing target brief Markdown: {md_path}")

                md_text = md_path.read_text(encoding="utf-8")
                html_doc = build_print_html(slug=slug, md_text=md_text)

                pdf_filename = f"{slug}_brief_2027.pdf"
                pdf_path = output_dir / pdf_filename

                context = browser.new_context(viewport={"width": 1024, "height": 1320})
                page = context.new_page()

                external_requests: list[str] = []
                page_errors: list[str] = []

                def _on_request(req: Any, ext: list[str] = external_requests) -> None:
                    if req.url.startswith(("http://", "https://")):
                        ext.append(req.url)

                def _on_pageerror(exc: Any, errs: list[str] = page_errors) -> None:
                    errs.append(str(exc))

                page.on("request", _on_request)
                page.on("pageerror", _on_pageerror)

                page.set_content(html_doc, wait_until="load")
                if external_requests:
                    raise RuntimeError(
                        f"External network requests detected while rendering {slug}: {external_requests}"
                    )
                if page_errors:
                    raise RuntimeError(
                        f"Page errors detected while rendering {slug}: {page_errors}"
                    )

                page.pdf(
                    path=str(pdf_path),
                    format="Letter",
                    print_background=True,
                )
                context.close()

                pdf_bytes = pdf_path.read_bytes()
                if not pdf_bytes.startswith(b"%PDF-"):
                    raise ValueError(
                        f"Generated file does not start with %PDF- header: {pdf_path}"
                    )
                if len(pdf_bytes) <= MIN_PDF_BYTES:
                    raise ValueError(
                        f"Generated PDF too small ({len(pdf_bytes)} bytes <= {MIN_PDF_BYTES} bytes): {pdf_path}"
                    )

                sha256 = hashlib.sha256(pdf_bytes).hexdigest()
                manifest_entries.append(
                    {
                        "slug": slug,
                        "filename": pdf_filename,
                        "relative_path": f"briefs/{pdf_filename}",
                        "source_markdown": f"reports/target-briefs/{slug}-brief.md",
                        "bytes": len(pdf_bytes),
                        "sha256": sha256,
                    }
                )
        finally:
            browser.close()

    manifest: dict[str, Any] = {
        "contract": CONTRACT_ID,
        "format": "Letter",
        "count": len(manifest_entries),
        "files": manifest_entries,
    }
    manifest_path = output_dir / DEFAULT_MANIFEST_NAME
    with manifest_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, indent=2) + "\n")

    return manifest


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render print-ready US-Letter Signal Desk PDFs for all 20 flagship F1000 target briefs.",
    )
    parser.add_argument(
        "--briefs-dir",
        type=Path,
        default=DEFAULT_BRIEFS_MD_DIR,
        help="Directory containing flagship Markdown briefs (default: reports/target-briefs/).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Output directory for PDFs and manifest (default: docs/briefs/).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    manifest = export_target_brief_pdfs(
        briefs_md_dir=args.briefs_dir,
        output_dir=args.output_dir,
    )
    for entry in manifest["files"]:
        print(
            f"[OK] {entry['relative_path']} "
            f"({entry['bytes']:,} bytes, sha256={entry['sha256']})"
        )
    print(
        f"[OK] Wrote {args.output_dir / DEFAULT_MANIFEST_NAME} "
        f"({manifest['count']} PDFs)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
