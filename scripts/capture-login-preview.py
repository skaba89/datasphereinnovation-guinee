"""Capture signed-out login from tracked static assets, with no live credentials or network."""
import argparse
import functools
import hashlib
import http.server
import json
from pathlib import Path
import subprocess
import threading
from playwright.sync_api import sync_playwright

CSP = "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"

class PreviewHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path.split("?", 1)[0].startswith("/api/"):
            self.send_error(401)
            return
        super().do_GET()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "scope": "signed-out static login; no live authentication",
              "human_review": "PENDING", "deployment_authorized": False, "checks": []}
    handler = functools.partial(PreviewHandler, directory=str(root / "dist"))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                for width, height in ((360, 800), (768, 1024), (1280, 900), (1440, 900)):
                    context = browser.new_context(viewport={"width": width, "height": height},
                                                  service_workers="block", reduced_motion="reduce")
                    context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
                    page = context.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(type(error).__name__))
                    response = page.goto(base + "/connexion.html", wait_until="networkidle")
                    page.evaluate("document.fonts.ready")
                    name = f"login-{width}.png"
                    visible = page.locator("#signin").is_visible() and page.locator("#activate").is_visible()
                    safe = page.locator("#workspace").is_hidden() and page.locator("#recovery").is_hidden()
                    overflow = page.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
                    if not safe:
                        raise RuntimeError("Unexpected authenticated state; no screenshot recorded")
                    page.screenshot(path=str(args.output / name), full_page=True, animations="disabled")
                    report["checks"].append({"width": width, "height": height, "http": response.status,
                        "forms_visible": visible, "horizontal_overflow": overflow, "page_errors": errors,
                        "screenshot": name, "sha256": hashlib.sha256((args.output / name).read_bytes()).hexdigest()})
                    context.close()
                browser.close()
        finally:
            server.shutdown()
            thread.join()
    report["status"] = "PASS" if all(c["http"] == 200 and c["forms_visible"] and not c["horizontal_overflow"] and not c["page_errors"] for c in report["checks"]) else "FAIL"
    (args.output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Login visual evidence:", report["status"], "; human review pending")
    return 0 if report["status"] == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
