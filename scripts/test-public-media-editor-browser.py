"""Browser qualification of the local public media editor."""
import functools
import hashlib
import http.server
import io
import json
import pathlib
import tempfile
import threading
import unittest
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]

class PublicMediaEditorTests(unittest.TestCase):
    def test_editor(self):
        stream = io.BytesIO()
        Image.new("RGB", (64, 48), "navy").save(stream, format="PNG")
        data = stream.getvalue()
        digest = hashlib.sha256(data).hexdigest()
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
                            self.assertEqual(page.goto(base + "/public-media-editor/").status, 200)
                            self.assertTrue(page.locator("#export").is_disabled())
                            page.locator("#file").set_input_files({"name":"photo.png","mimeType":"image/png","buffer":data})
                            page.wait_for_function("(digest) => document.querySelector('#checksum').textContent.includes(digest)", arg=digest)
                            self.assertTrue(page.locator("#export").is_disabled())
                            for key, value in {"id":"transport","sourceUrl":"https://example.com/photo.png","altFr":"Camion","altEn":"Truck"}.items():
                                page.locator("#"+key).fill(value)
                            page.select_option("#kind","sector")
                            page.select_option("#rights","licensed")
                            self.assertTrue(page.locator("#export").is_enabled())
                            with tempfile.TemporaryDirectory() as tmp:
                                with page.expect_download() as event:
                                    page.locator("#export").click()
                                target = pathlib.Path(tmp) / "metadata.json"
                                event.value.save_as(target)
                                self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"id":"transport","kind":"sector","sourceUrl":"https://example.com/photo.png","rights":"licensed","altFr":"Camion","altEn":"Truck","sha256":digest})
                            page.locator("#sourceUrl").fill("http://example.com/photo.png")
                            page.locator("#export").click()
                            self.assertIn("HTTPS", page.locator("#status").inner_text())
                            page.locator("#sourceUrl").fill("https://example.com/photo.png")
                            page.locator("#file").set_input_files({"name":"bad.png","mimeType":"image/png","buffer":b"x"*64})
                            page.wait_for_function("document.querySelector('#status').textContent.includes('Fichier refusé')")
                            self.assertTrue(page.locator("#export").is_disabled())
                            page.locator("#file").set_input_files({"name":"large.png","mimeType":"image/png","buffer":b"x"*(2*1024*1024+1)})
                            page.wait_for_function("document.querySelector('#status').textContent.includes('Taille non conforme')")
                            self.assertTrue(page.locator("#export").is_disabled())
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
                            self.assertEqual(errors, [])
                            context.close()
                    browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)

if __name__ == "__main__":
    unittest.main()
