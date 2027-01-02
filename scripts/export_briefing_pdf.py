"""Deterministic Playwright Chromium PDF exporter for docs/briefing.html."""

from __future__ import annotations

import argparse
import functools
import hashlib
import http.server
import socketserver
import sys
import threading
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOCS_DIR = REPO_ROOT / "docs"
DEFAULT_PAGE_NAME = "briefing.html"
DEFAULT_OUTPUT_PATH = DEFAULT_DOCS_DIR / "F1000_EXECUTIVE_BRIEFING_2027.pdf"
MIN_PDF_BYTES = 10 * 1024


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Static file handler that suppresses request logging to stderr."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class _LocalThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def _start_static_server(docs_dir: Path) -> tuple[_LocalThreadingTCPServer, threading.Thread, int]:
    handler = functools.partial(_QuietHandler, directory=str(docs_dir))
    server = _LocalThreadingTCPServer(("127.0.0.1", 0), handler)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, port


def export_briefing_pdf(
    docs_dir: Path = DEFAULT_DOCS_DIR,
    page_name: str = DEFAULT_PAGE_NAME,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> dict[str, Any]:
    """Serve docs_dir on 127.0.0.1 and render page_name to a print-ready US Letter PDF."""
    source_path = docs_dir / page_name
    if not source_path.is_file():
        raise FileNotFoundError(f"Missing briefing HTML: {source_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    server, _thread, port = _start_static_server(docs_dir)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context(viewport={"width": 1280, "height": 900})
                page = context.new_page()

                page_errors: list[str] = []
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))

                url = f"http://127.0.0.1:{port}/{page_name}"
                response = page.goto(url, wait_until="networkidle", timeout=30_000)
                http_status = int(response.status) if response is not None else 0
                if http_status != 200:
                    raise RuntimeError(f"Unexpected HTTP status {http_status} loading {url}")
                if page_errors:
                    raise RuntimeError(f"Page errors while loading {url}: {page_errors}")

                page.pdf(
                    path=str(output_path),
                    format="Letter",
                    print_background=True,
                )
                context.close()
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()

    pdf_bytes = output_path.read_bytes()
    if len(pdf_bytes) <= MIN_PDF_BYTES:
        raise ValueError(
            f"Generated PDF too small ({len(pdf_bytes)} bytes <= {MIN_PDF_BYTES} bytes): {output_path}"
        )
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError(f"Generated file does not start with %PDF- header: {output_path}")

    sha256 = hashlib.sha256(pdf_bytes).hexdigest()
    return {
        "output_path": str(output_path),
        "bytes": len(pdf_bytes),
        "sha256": sha256,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render docs/briefing.html to a print-ready US Letter PDF via Playwright Chromium.",
    )
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=DEFAULT_DOCS_DIR,
        help="Directory to serve locally (default: docs/).",
    )
    parser.add_argument(
        "--page",
        type=str,
        default=DEFAULT_PAGE_NAME,
        help="HTML filename inside docs/ to render (default: briefing.html).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Destination PDF path (default: docs/F1000_EXECUTIVE_BRIEFING_2027.pdf).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    result = export_briefing_pdf(
        docs_dir=args.docs_dir,
        page_name=args.page,
        output_path=args.output,
    )
    print(
        f"[OK] Exported {result['output_path']} "
        f"({result['bytes']:,} bytes, sha256={result['sha256']})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
