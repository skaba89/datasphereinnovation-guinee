"""Qualify the private media gallery in Chromium using synthetic WebP images."""
import base64
import functools
import hashlib
import http.server
import io
import json
import pathlib
import threading
import unittest
from PIL import Image
from playwright.sync_api import sync_playwright, expect

ROOT=pathlib.Path(__file__).resolve().parents[1]

class GalleryTests(unittest.TestCase):
    def test_gallery(self):
        stream=io.BytesIO()
        Image.new("RGB",(64,48),"navy").save(stream,format="WEBP")
        data=stream.getvalue()
        thumb={"base64":base64.b64encode(data).decode(),"sha256":hashlib.sha256(data).hexdigest(),"width":64,"height":48}
        item={"id":"transport","kind":"sector","sourceUrl":"https://example.com/truck.webp","rights":"licensed","altFr":"Camion","altEn":"Truck","sha256":"a"*64,"status":"DRAFT","rights_review":"PENDING","publication_authorized":False}
        catalog={"schema_version":1,"publication_authorized":False,"items":[{**item,"thumbnail":thumb},{**item,"id":"conseil","kind":"photo","altFr":"Conseil","altEn":"Consulting"}]}
        handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(ROOT))
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            base=f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch()
                    for width in (390,1366):
                        with self.subTest(width=width):
                            context=browser.new_context(viewport={"width":width,"height":900})
                            context.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
                            page=context.new_page()
                            errors=[]
                            page.on("pageerror",lambda e:errors.append(str(e)))
                            self.assertEqual(page.goto(base+"/public-media-gallery/").status,200)
                            def load(value):
                                page.locator("#catalog").set_input_files({"name":"catalog.json","mimeType":"application/json","buffer":json.dumps(value).encode()})
                            load(catalog)
                            expect(page.locator("#items article")).to_have_count(2)
                            img=page.locator("#items img")
                            img.scroll_into_view_if_needed()
                            page.wait_for_function("document.querySelector('#items img').naturalWidth === 64")
                            self.assertEqual(img.get_attribute("alt"),"Camion")
                            page.locator("#search").fill("truck")
                            expect(page.locator("#items article")).to_have_count(1)
                            page.locator("#search").fill("")
                            page.select_option("#kind","photo")
                            expect(page.locator("#items article")).to_have_count(1)
                            expect(page.locator("#items h2")).to_have_text("conseil")
                            page.select_option("#kind","")
                            expect(page.locator("#items article")).to_have_count(2)
                            load({**catalog,"items":[{**item,"thumbnail":{**thumb,"sha256":"0"*64}}]})
                            expect(page.locator("#status")).to_contain_text("Import refusé")
                            expect(page.locator("#items article")).to_have_count(2)
                            load({**catalog,"publication_authorized":True})
                            expect(page.locator("#catalog")).to_have_value("")
                            expect(page.locator("#status")).to_contain_text("Import refusé")
                            expect(page.locator("#items article")).to_have_count(2)
                            self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
                            self.assertEqual(errors,[])
                            context.close()
                    browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)

if __name__=="__main__":
    unittest.main()
