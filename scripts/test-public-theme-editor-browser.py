"""Browser qualification for the standalone public theme editor."""
import functools
import http.server
import json
import pathlib
import tempfile
import threading
import unittest
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]

class PublicThemeEditorTests(unittest.TestCase):
    def test_editor(self):
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    for width in (390, 1366):
                        with self.subTest(width=width):
                            context = browser.new_context(viewport={"width": width, "height": 900}, accept_downloads=True)
                            context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
                            page = context.new_page()
                            errors = []
                            page.on("pageerror", lambda error: errors.append(str(error)))
                            response = page.goto(base + "/public-theme-editor/")
                            self.assertEqual(response.status, 200)
                            page.locator("#hex-night").wait_for()
                            self.assertEqual(page.locator("#preset").locator("option").count(), 5)
                            page.select_option("#preset", "forest")
                            self.assertEqual(page.locator("#hex-night").input_value().upper(), "#102C26")
                            page.locator("#hex-accent").fill("#006E69")
                            self.assertTrue(page.locator("#export").is_enabled())
                            self.assertEqual(page.locator("#checks li").count(), 5)
                            page.locator("#hex-night").fill("#FFFFFF")
                            self.assertTrue(page.locator("#export").is_disabled())
                            page.locator("#hex-night").fill("#102C26")
                            self.assertTrue(page.locator("#export").is_enabled())
                            with tempfile.TemporaryDirectory() as tmp:
                                with page.expect_download() as event:
                                    page.locator("#export").click()
                                target = pathlib.Path(tmp) / "draft.json"
                                event.value.save_as(target)
                                colors = json.loads(target.read_text(encoding="utf-8"))
                                self.assertEqual(colors, {"night":"#102C26","primary":"#245B43","accent":"#006E69","gold":"#C6A467","surface":"#F1F6F2"})
                            page.locator("#import-draft").set_input_files({"name":"draft.json","mimeType":"application/json","buffer":json.dumps({**colors,"gold":"#FFFFFF"}).encode()})
                            page.wait_for_function("document.querySelector('#import-status').textContent.includes('Brouillon importé')")
                            self.assertEqual(page.locator("#hex-gold").input_value().upper(), "#FFFFFF")
                            page.locator("#import-draft").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":b'{}'})
                            page.wait_for_function("document.querySelector('#import-status').textContent.includes('Import refusé')")
                            self.assertEqual(page.locator("#hex-gold").input_value().upper(), "#FFFFFF")
                            page.locator("#reset").click()
                            self.assertEqual(page.locator("#preset").input_value(), "corporate")
                            self.assertEqual(page.locator("#hex-night").input_value().upper(), "#08182F")
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
                            self.assertEqual(errors, [])
                            context.close()
                    browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)

if __name__ == "__main__":
    unittest.main()
