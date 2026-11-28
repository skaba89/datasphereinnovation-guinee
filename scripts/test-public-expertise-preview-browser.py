"""Qualify every bilingual expertise image placement in a private Chromium preview."""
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

class ExpertisePreviewTests(unittest.TestCase):
    def test_all_expertise(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            source=root/"source.png"
            Image.new("RGB",(1200,800),"#1249A0").save(source)
            item={"id":"expertise-test","kind":"photo","sourceUrl":"https://example.com/test.png","rights":"owned","altFr":"Photographie expertise de test","altEn":"Test expertise photograph","sha256":hashlib.sha256(source.read_bytes()).hexdigest()}
            meta=root/"meta.json"
            meta.write_text(json.dumps(item),encoding="utf-8")
            store,processed,out=(root/x for x in ("store","processed","preview"))
            processed.mkdir()
            subprocess.run(["node","scripts/import-public-media.mjs",str(store),str(meta),str(source),str(processed/item["id"])],cwd=ROOT,check=True,capture_output=True)
            slots=json.loads(subprocess.check_output(["node","--input-type=module","-e","import {mediaSlots} from './scripts/public-media-slots.mjs'; console.log(JSON.stringify(Object.keys(mediaSlots).filter(k=>k.startsWith('expertise-'))))"],cwd=ROOT,text=True))
            self.assertEqual(len(slots),29)
            assignment=root/"assignments.json"
            assignment.write_text(json.dumps([{"slot":slot,"mediaId":item["id"]} for slot in slots]),encoding="utf-8")
            subprocess.run(["node","scripts/preview-public-expertise.mjs",str(store),str(processed),str(assignment),str(out)],cwd=ROOT,check=True,capture_output=True)
            report=json.loads((out/"preview-expertise-report.json").read_text())
            self.assertFalse(report["publication_authorized"])
            pages=[(name,a["asset"]) for a in report["assignments"] for name in a["pages"]]
            self.assertEqual(len({name for name,_ in pages}),58)
            handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(out))
            with http.server.ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                base=f"http://127.0.0.1:{server.server_port}"
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch()
                        for width in (390,768,1366,1920):
                            context=browser.new_context(viewport={"width":width,"height":900})
                            context.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base+"/") else r.abort())
                            page=context.new_page()
                            errors=[]
                            page.on("pageerror",lambda error:errors.append(str(error)))
                            for name,asset in pages:
                                with self.subTest(width=width,page=name):
                                    errors.clear()
                                    self.assertEqual(page.goto(base+"/"+name).status,200)
                                    image=page.locator(".preview-expertise-image img")
                                    self.assertEqual(image.count(),1)
                                    self.assertEqual(image.get_attribute("src"),asset)
                                    self.assertEqual(image.get_attribute("alt"),item["altEn"] if name.startswith("expertise-en-") else item["altFr"])
                                    image.scroll_into_view_if_needed()
                                    page.wait_for_function("(()=>{const i=document.querySelector('.preview-expertise-image img');return i.complete&&i.naturalWidth===1200&&i.naturalHeight===800})()")
                                    self.assertTrue(image.is_visible())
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
