from __future__ import annotations

import argparse
import asyncio
import json
import time
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import async_playwright

_TEXTUAL_CT_TOKENS = ("json", "text", "xml", "html", "javascript", "css")
_BODY_TRUNCATE_AT = 500_000
_PAYLOAD_TRUNCATE_AT = 10_000


@dataclass
class ReqLog:
    id: int
    ts: str
    method: str
    url: str
    resource_type: str
    headers: dict[str, str] = field(default_factory=dict)
    post_data: str | None = None
    post_data_json: Any = None


@dataclass
class RespLog:
    request_id: int
    ts: str
    url: str
    status: int
    status_text: str
    headers: dict[str, str] = field(default_factory=dict)
    body: str | None = None
    body_size: int = 0
    timing_ms: float = 0.0


@dataclass
class WSFrame:
    ts: str
    url: str
    direction: str
    payload: str


@dataclass
class ConsoleLog:
    ts: str
    type: str
    text: str


@dataclass
class FailLog:
    ts: str
    url: str
    method: str
    error: str


class Sniffer:
    def __init__(self, url_filter: str = "", capture_body: bool = True) -> None:
        self.url_filter = url_filter.lower()
        self.capture_body = capture_body

        self.requests: list[ReqLog] = []
        self.responses: list[RespLog] = []
        self.ws_frames: list[WSFrame] = []
        self.console: list[ConsoleLog] = []
        self.failed: list[FailLog] = []
        self.cookies: list[dict[str, Any]] = []

        self._counter = 0
        self._timings: dict[str, float] = {}

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

    def _match(self, url: str) -> bool:
        return not self.url_filter or self.url_filter in url.lower()

    @staticmethod
    def _short(url: str, n: int = 80) -> str:
        return url if len(url) <= n else url[:n] + "..."

    def on_request(self, req: Any) -> None:
        if not self._match(req.url):
            return
        self._counter += 1
        rid = self._counter
        self._timings[req.url] = time.monotonic()

        post: str | None = None
        post_json: Any = None
        with suppress(Exception):  # post_data access can fail on some requests
            post = req.post_data
            if post:
                with suppress(json.JSONDecodeError):
                    post_json = json.loads(post)

        self.requests.append(
            ReqLog(
                id=rid,
                ts=self._now(),
                method=req.method,
                url=req.url,
                resource_type=req.resource_type,
                headers=dict(req.headers),
                post_data=post,
                post_data_json=post_json,
            )
        )
        print(f"  -> {req.method:6s} {req.resource_type:12s} {self._short(req.url)}")

    async def on_response(self, resp: Any) -> None:
        if not self._match(resp.url):
            return

        timing = 0.0
        if resp.url in self._timings:
            timing = round((time.monotonic() - self._timings.pop(resp.url)) * 1000, 1)

        body, body_size = await self._capture_body(resp) if self.capture_body else (None, 0)

        rid = 0
        for r in reversed(self.requests):
            if r.url == resp.url:
                rid = r.id
                break

        self.responses.append(
            RespLog(
                request_id=rid,
                ts=self._now(),
                url=resp.url,
                status=resp.status,
                status_text=resp.status_text,
                headers=dict(resp.headers),
                body=body,
                body_size=body_size,
                timing_ms=timing,
            )
        )
        marker = "OK " if 200 <= resp.status < 400 else "ERR"
        print(f"  <- [{marker}] {resp.status} {timing:>7.1f}ms  {self._short(resp.url)}")

    async def _capture_body(self, resp: Any) -> tuple[str | None, int]:
        try:
            raw = await resp.body()
        except Exception:
            return "<unable to read>", 0

        body_size = len(raw)
        ct = resp.headers.get("content-type", "")
        if any(token in ct for token in _TEXTUAL_CT_TOKENS):
            body = raw.decode("utf-8", errors="replace")
            if len(body) > _BODY_TRUNCATE_AT:
                body = body[:_BODY_TRUNCATE_AT] + "\n...[TRUNCATED]"
            return body, body_size
        return f"<binary {body_size} bytes>", body_size

    def on_failed(self, req: Any) -> None:
        if not self._match(req.url):
            return
        err = str(req.failure or "Unknown")
        self.failed.append(FailLog(ts=self._now(), url=req.url, method=req.method, error=err))
        print(f"  [FAIL] {req.method} {self._short(req.url)} - {err}")

    def on_ws(self, ws: Any) -> None:
        url = ws.url
        print(f"  [WS] open: {self._short(url)}")
        ws.on(
            "framesent",
            lambda p: self.ws_frames.append(
                WSFrame(
                    ts=self._now(), url=url, direction="sent", payload=str(p)[:_PAYLOAD_TRUNCATE_AT]
                )
            ),
        )
        ws.on(
            "framereceived",
            lambda p: self.ws_frames.append(
                WSFrame(
                    ts=self._now(), url=url, direction="recv", payload=str(p)[:_PAYLOAD_TRUNCATE_AT]
                )
            ),
        )
        ws.on("close", lambda _: print(f"  [WS] closed: {self._short(url)}"))

    def on_console(self, msg: Any) -> None:
        self.console.append(ConsoleLog(ts=self._now(), type=msg.type, text=msg.text))

    def hook_page(self, page: Any) -> None:
        page.on("request", self.on_request)
        page.on("response", self.on_response)
        page.on("requestfailed", self.on_failed)
        page.on("websocket", self.on_ws)
        page.on("console", self.on_console)

    def save(self, output_dir: str = "") -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_dir = Path(output_dir) if output_dir else Path("logs") / ts
        log_dir.mkdir(parents=True, exist_ok=True)

        def dump(name: str, data: Any) -> None:
            (log_dir / name).write_text(
                json.dumps(data, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )

        dump("requests.json", [asdict(r) for r in self.requests])
        dump(
            "responses.json",
            [{k: v for k, v in asdict(r).items() if k != "body"} for r in self.responses],
        )
        dump("responses_full.json", [asdict(r) for r in self.responses])

        if self.ws_frames:
            dump("websocket.json", [asdict(f) for f in self.ws_frames])
        if self.console:
            dump("console.json", [asdict(c) for c in self.console])
        if self.failed:
            dump("failed.json", [asdict(f) for f in self.failed])
        if self.cookies:
            dump("cookies.json", self.cookies)

        summary = self._build_summary()
        dump("summary.json", summary)
        (log_dir / "report.txt").write_text(self._render_report(summary), encoding="utf-8")

        print(f"\n  Saved to {log_dir.resolve()}/")
        print(f"     requests.json       - {len(self.requests)}")
        print(f"     responses.json      - {len(self.responses)} (without body)")
        print("     responses_full.json - with body")
        print("     summary.json + report.txt")

        return log_dir

    def _build_summary(self) -> dict[str, Any]:
        domains: dict[str, int] = {}
        for r in self.requests:
            d = urlparse(r.url).netloc
            domains[d] = domains.get(d, 0) + 1

        resource_types: dict[str, int] = {}
        for r in self.requests:
            resource_types[r.resource_type] = resource_types.get(r.resource_type, 0) + 1

        status_codes: dict[str, int] = {}
        for resp in self.responses:
            k = str(resp.status)
            status_codes[k] = status_codes.get(k, 0) + 1

        top_slow = sorted(self.responses, key=lambda r: -r.timing_ms)[:15]

        return {
            "saved_at": self._now(),
            "requests": len(self.requests),
            "responses": len(self.responses),
            "ws_frames": len(self.ws_frames),
            "failed": len(self.failed),
            "console": len(self.console),
            "cookies": len(self.cookies),
            "domains": dict(sorted(domains.items(), key=lambda x: -x[1])),
            "resource_types": dict(sorted(resource_types.items(), key=lambda x: -x[1])),
            "status_codes": dict(sorted(status_codes.items(), key=lambda x: -x[1])),
            "top_slow": [
                {"url": r.url[:150], "status": r.status, "ms": r.timing_ms, "size": r.body_size}
                for r in top_slow
            ],
        }

    def _render_report(self, summary: dict[str, Any]) -> str:
        lines = [
            "Traffic Sniffer Report",
            "=" * 60,
            f"Saved: {summary['saved_at']}",
            (
                f"Requests: {summary['requests']}  |  Responses: {summary['responses']}  |  "
                f"WS: {summary['ws_frames']}  |  Failed: {summary['failed']}  |  "
                f"Cookies: {summary['cookies']}"
            ),
            "",
            "DOMAINS:",
            *[f"  {d:45s} {c}" for d, c in summary["domains"].items()],
            "",
            "RESOURCE TYPES:",
            *[f"  {t:25s} {c}" for t, c in summary["resource_types"].items()],
            "",
            "STATUS CODES:",
            *[f"  {s:8s} {c}" for s, c in summary["status_codes"].items()],
            "",
            "TOP SLOW:",
            *[
                f"  {r['ms']:>8.1f}ms [{r['status']}] {r['size']:>8d}b  {r['url']}"
                for r in summary["top_slow"]
            ],
            "",
            "ALL REQUESTS:",
            "-" * 60,
            *[
                f"  #{r.id:04d} {r.ts} {r.method:6s} [{r.resource_type:12s}] {r.url}"
                for r in self.requests
            ],
        ]
        return "\n".join(lines)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive Traffic Sniffer")
    parser.add_argument("--url", default="about:blank", help="Start page")
    parser.add_argument("--filter", default="", help="URL substring filter")
    parser.add_argument("--no-body", action="store_true", help="Skip response body capture")
    parser.add_argument("--output", default="", help="Output directory for logs")
    args = parser.parse_args()

    sniffer = Sniffer(url_filter=args.filter, capture_body=not args.no_body)

    print(f"\n{'-' * 60}")
    print("  Traffic Sniffer - interactive mode")
    print("  Browse as usual. Logs are saved when the browser closes.")
    if args.filter:
        print(f"  Filter: *{args.filter}*")
    print(f"{'-' * 60}\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=["--start-maximized"])
        context = await browser.new_context(no_viewport=True, ignore_https_errors=True)

        page = await context.new_page()
        sniffer.hook_page(page)
        context.on("page", sniffer.hook_page)

        if args.url != "about:blank":
            try:
                await page.goto(args.url, wait_until="domcontentloaded", timeout=60_000)
            except Exception as exc:
                print(f"  [WARN] {exc}")

        # ASYNC110 suggests asyncio.Event, but `context.pages` shrinks only when
        # the human closes tabs outside our code — polling is the simplest signal.
        with suppress(Exception):
            while context.pages:  # noqa: ASYNC110
                await asyncio.sleep(0.5)

        with suppress(Exception):
            sniffer.cookies = await context.cookies()

        with suppress(Exception):
            await browser.close()

    sniffer.save(output_dir=args.output)


if __name__ == "__main__":
    asyncio.run(main())
