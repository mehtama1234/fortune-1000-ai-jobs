"""Playwright Chromium Browser QA runner for Signal Desk HTML pages in docs/."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import socketserver
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOCS_DIR = REPO_ROOT / "docs"
DEFAULT_RECEIPT_PATH = DEFAULT_DOCS_DIR / "browser_qa_receipt.json"

CONTRACT_ID = "fortune_1000_ai_jobs.browser_qa_receipt.v1"

PAGES: tuple[str, ...] = (
    "target-briefs.html",
    "sectors.html",
    "company-lookup.html",
    "trends.html",
    "open-data.html",
    "roles.html",
)


@dataclass(frozen=True)
class ViewportSpec:
    name: str
    width: int
    height: int


VIEWPORTS: tuple[ViewportSpec, ...] = (
    ViewportSpec(name="desktop", width=1280, height=800),
    ViewportSpec(name="mobile", width=390, height=844),
)

LOCAL_SCHEMES = frozenset({"data", "blob", "about"})


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Static file handler that suppresses request logging to stderr."""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class _LocalThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def _is_external_request(url: str, server_port: int) -> bool:
    parsed = urlparse(url)
    if parsed.scheme in LOCAL_SCHEMES:
        return False
    if parsed.scheme in {"http", "https"}:
        return not (parsed.hostname == "127.0.0.1" and parsed.port == server_port)
    return True


def _start_static_server(docs_dir: Path) -> tuple[_LocalThreadingTCPServer, threading.Thread, int]:
    handler = functools.partial(_QuietHandler, directory=str(docs_dir))
    server = _LocalThreadingTCPServer(("127.0.0.1", 0), handler)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, port


def run_browser_qa(
    docs_dir: Path = DEFAULT_DOCS_DIR,
    receipt_path: Path = DEFAULT_RECEIPT_PATH,
) -> dict[str, Any]:
    """Run headless Chromium QA across all Signal Desk pages and write a deterministic receipt."""
    server, _thread, port = _start_static_server(docs_dir)
    page_results: list[dict[str, Any]] = []

    total_viewports = 0
    total_passed = 0
    total_overflows = 0
    total_console_errors = 0
    total_page_errors = 0
    total_external_requests = 0

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                for page_name in PAGES:
                    viewport_results: list[dict[str, Any]] = []
                    page_all_passed = True

                    for vp in VIEWPORTS:
                        total_viewports += 1
                        context = browser.new_context(
                            viewport={"width": vp.width, "height": vp.height},
                        )
                        page = context.new_page()

                        console_errors: list[str] = []
                        page_errors: list[str] = []
                        external_requests: list[str] = []

                        def _on_console(msg: Any, errors: list[str] = console_errors) -> None:
                            if msg.type == "error":
                                errors.append(msg.text)

                        def _on_pageerror(exc: Any, errors: list[str] = page_errors) -> None:
                            errors.append(str(exc))

                        def _on_request(req: Any, ext: list[str] = external_requests) -> None:
                            if _is_external_request(req.url, port):
                                ext.append(req.url)

                        page.on("console", _on_console)
                        page.on("pageerror", _on_pageerror)
                        page.on("request", _on_request)

                        url = f"http://127.0.0.1:{port}/{page_name}"
                        response = page.goto(url, wait_until="networkidle", timeout=30_000)
                        http_status = int(response.status) if response is not None else 0

                        metrics = page.evaluate(
                            """() => ({
                                scrollWidth: Math.max(
                                    document.documentElement ? document.documentElement.scrollWidth : 0,
                                    document.body ? document.body.scrollWidth : 0
                                ),
                                innerWidth: window.innerWidth
                            })"""
                        )
                        scroll_width = int(metrics["scrollWidth"])
                        inner_width = int(metrics["innerWidth"])
                        has_overflow = scroll_width > inner_width + 1

                        context.close()

                        vp_passed = (
                            http_status == 200
                            and not console_errors
                            and not page_errors
                            and not external_requests
                            and not has_overflow
                        )

                        if vp_passed:
                            total_passed += 1
                        else:
                            page_all_passed = False

                        if has_overflow:
                            total_overflows += 1
                        total_console_errors += len(console_errors)
                        total_page_errors += len(page_errors)
                        total_external_requests += len(external_requests)

                        viewport_results.append(
                            {
                                "viewport": vp.name,
                                "width": vp.width,
                                "height": vp.height,
                                "http_status": http_status,
                                "scroll_width": scroll_width,
                                "inner_width": inner_width,
                                "horizontal_overflow": has_overflow,
                                "console_errors": console_errors,
                                "page_errors": page_errors,
                                "external_requests": external_requests,
                                "passed": vp_passed,
                            }
                        )

                    page_results.append(
                        {
                            "page": page_name,
                            "passed": page_all_passed,
                            "viewports": viewport_results,
                        }
                    )
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()

    receipt: dict[str, Any] = {
        "contract": CONTRACT_ID,
        "summary": {
            "pages": len(PAGES),
            "viewports": total_viewports,
            "passed": total_passed,
            "overflows": total_overflows,
            "console_errors": total_console_errors,
            "page_errors": total_page_errors,
            "external_requests": total_external_requests,
        },
        "pages": page_results,
    }

    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    with receipt_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(receipt, indent=2) + "\n")

    return receipt


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Playwright Chromium QA across all Signal Desk HTML pages in docs/.",
    )
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=DEFAULT_DOCS_DIR,
        help="Directory containing HTML pages to serve and audit (default: docs/).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_RECEIPT_PATH,
        help="Output path for the JSON receipt (default: docs/browser_qa_receipt.json).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    receipt = run_browser_qa(docs_dir=args.docs_dir, receipt_path=args.output)
    summary = receipt["summary"]

    for page_entry in receipt["pages"]:
        for vp in page_entry["viewports"]:
            status_label = "PASS" if vp["passed"] else "FAIL"
            print(
                f"[{status_label}] {page_entry['page']} ({vp['viewport']} {vp['width']}x{vp['height']}) "
                f"status={vp['http_status']} scroll={vp['scroll_width']}/{vp['inner_width']} "
                f"console_err={len(vp['console_errors'])} page_err={len(vp['page_errors'])} "
                f"ext_req={len(vp['external_requests'])}"
            )

    print(
        f"Summary: {summary['passed']}/{summary['viewports']} passed "
        f"(pages={summary['pages']}, overflows={summary['overflows']}, "
        f"console_errors={summary['console_errors']}, page_errors={summary['page_errors']}, "
        f"external_requests={summary['external_requests']})"
    )
    return 0 if summary["passed"] == summary["viewports"] else 1


if __name__ == "__main__":
    sys.exit(main())
