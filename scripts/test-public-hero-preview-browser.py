"""Browser qualification of the isolated bilingual hero preview."""
import functools
import hashlib
import http.server
import json
import pathlib
import subprocess
import tempfile
import threading
import unittest
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT=pathlib.Path(__file__).resolve().parents[1]

class HeroPreviewTests(unittest.TestCase):
    def test_responsive_hero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            source=root/"source.png"
            Image.new("RGB",(1280,720),"#1249A0").save(source)
            item={"id":"test-hero","kind":"hero","sourceUrl":"https://example.com/test.png","rights":"owned","altFr":"Bannière de test","altEn":"Test banner","sha256":hashlib.sha256(source.read_bytes()).hexdigest()}
            meta=root/"meta.json"
            meta.write_text(json.dumps(item),encoding="utf-8")
            store,processed,out=(root/x for x in ("store","processed","preview"))
            subprocess.run(["node","scripts/import-public-media.mjs",str(store),str(meta),str(source),str(processed)],cwd=ROOT,check=True,capture_output=True)
            subprocess.run(["node","scripts/preview-public-hero.mjs",str(store),str(processed),item["id"],str(out)],cwd=ROOT,check=True,capture_output=True)
            report=json.loads((out/"preview-media-report.json").read_text())
            self.assertFalse(report["publication_authorized"])
            handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(out))
            with http.server.ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                base=f"http://127.0.0.1:{server.server_port}"
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch()
                        for width in (390,768,1366,1920):
                            for route,alt in (("/","Bannière de test"),("/en.html","Test banner")):
                                with self.subTest(width=width,route=route):
                                    context=browser.new_context(viewport={"width":width,"height":900})
                                    context.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base+"/") else r.abort())
                                    page=context.new_page()
                                    errors=[]
                                    page.on("pageerror",lambda error:errors.append(str(error)))
                                    self.assertEqual(page.goto(base+route).status,200)
                                    hero=page.locator('img[src="'+report["asset"]+'"]')
                                    self.assertEqual(hero.count(),1)
                                    hero.scroll_into_view_if_needed()
                                    page.wait_for_function("(asset)=>Array.from(document.images).some(i=>i.getAttribute('src')===asset&&i.complete&&i.naturalWidth===1280&&i.naturalHeight===720)",arg=report["asset"])
                                    self.assertTrue(hero.is_visible())
                                    self.assertEqual(hero.get_attribute("alt"),alt)
                                    self.assertEqual(hero.get_attribute("fetchpriority"),"high")
                                    box=hero.bounding_box()
                                    self.assertGreater(box["width"],0)
                                    self.assertGreater(box["height"],0)
                                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
                                    self.assertEqual(page.locator("h1").count(),1)
                                    self.assertEqual(page.locator('meta[name="robots"]').get_attribute("content"),"noindex,nofollow")
                                    self.assertEqual(errors,[])
                                    context.close()
                        browser.close()
                finally:
                    server.shutdown()
                    thread.join(timeout=5)

if __name__=="__main__":
    unittest.main()
