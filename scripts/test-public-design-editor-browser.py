"""Browser qualification of the local design studio, including export to the CLI."""
import functools
import http.server
import json
import pathlib
import subprocess
import tempfile
import threading
import unittest
from playwright.sync_api import sync_playwright

ROOT=pathlib.Path(__file__).resolve().parents[1]

class DesignEditorTests(unittest.TestCase):
    def test_editor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            registry=root/"slots.json"
            subprocess.run(["node","scripts/export-public-media-slots.mjs",str(registry)],cwd=ROOT,check=True)
            slots=json.loads(registry.read_text())
            self.assertEqual(len(slots["slots"]),60)
            items=[{"id":kind+"-test","kind":kind,"status":"DRAFT","rights_review":"PENDING","publication_authorized":False,"sha256":"a"*64,"altFr":"Image "+kind} for kind in ("hero","sector","photo","illustration")]
            catalog={"schema_version":1,"publication_authorized":False,"items":items}
            handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(ROOT))
            with http.server.ThreadingHTTPServer(("127.0.0.1",0),handler) as server:
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                base=f"http://127.0.0.1:{server.server_port}"
                try:
                    with sync_playwright() as pw:
                        browser=pw.chromium.launch()
                        for width in (390,768,1366,1920):
                            with self.subTest(width=width):
                                context=browser.new_context(viewport={"width":width,"height":900},accept_downloads=True)
                                context.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base+"/") else r.abort())
                                page=context.new_page()
                                errors=[]
                                page.on("pageerror",lambda e:errors.append(str(e)))
                                self.assertEqual(page.goto(base+"/public-design-editor/").status,200)
                                page.locator("#color-night").wait_for()
                                self.assertEqual(page.locator("#preset").input_value(),"origine")
                                self.assertEqual(page.locator("#color-night").input_value().upper(),"#101F36")
                                self.assertTrue(page.locator("#export").is_disabled())
                                page.locator("#slots").set_input_files(str(registry))
                                page.wait_for_function("document.querySelectorAll('#assignments select').length===60")
                                page.locator("#catalog").set_input_files({"name":"catalog.json","mimeType":"application/json","buffer":json.dumps(catalog).encode()})
                                page.wait_for_function("!document.querySelector('#export').disabled")
                                for slot,kind in (("home-hero","hero"),("sector-mines","sector"),("expertise-data-engineering","photo"),("solution-mines","illustration")):
                                    select=page.locator("#slot-"+slot)
                                    self.assertEqual(select.locator("option").count(),2)
                                    select.select_option(kind+"-test")
                                page.locator("#filter").fill("sector-mines")
                                self.assertEqual(page.locator("#assignments select").count(),1)
                                self.assertEqual(page.locator("#slot-sector-mines").input_value(),"sector-test")
                                page.locator("#filter").fill("")
                                self.assertEqual(page.locator("#assignments select").count(),60)
                                page.locator("#catalog").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":json.dumps({**catalog,"publication_authorized":True}).encode()})
                                page.wait_for_function("document.querySelector('#status').textContent.includes('Import refusé')")
                                self.assertEqual(page.locator("#slot-home-hero").input_value(),"hero-test")
                                page.locator("#color-night").fill("#ffffff")
                                self.assertTrue(page.locator("#export").is_disabled())
                                page.select_option("#preset","violet")
                                self.assertTrue(page.locator("#export").is_enabled())
                                page.locator("#type-heroDesktop").fill("90")
                                self.assertTrue(page.locator("#export").is_disabled())
                                page.locator("#typography-reset").click()
                                self.assertEqual(page.locator("#type-heroDesktop").input_value(),"36")
                                page.locator("#type-heroDesktop").fill("40")
                                self.assertTrue(page.locator("#export").is_enabled())
                                self.assertEqual(page.locator("#spacing-preset").input_value(),"original")
                                self.assertTrue(page.locator("#spacing-gap").is_disabled())
                                page.select_option("#spacing-preset","comfortable")
                                self.assertEqual(page.locator("#spacing-gap").input_value(),"24")
                                page.locator("#spacing-gap").fill("90")
                                self.assertTrue(page.locator("#export").is_disabled())
                                page.locator("#spacing-reset").click()
                                self.assertTrue(page.locator("#export").is_enabled())
                                page.select_option("#spacing-preset","compact")
                                page.locator("#spacing-gap").fill("14")
                                self.assertTrue(page.locator("#export").is_enabled())
                                original_order=["offres","services","technologies","references","secteurs","approche","apropos","carriere"]
                                self.assertEqual(page.locator("#home-order li").count(),8)
                                self.assertTrue(page.locator("#home-offres-up").is_disabled())
                                page.locator("#home-services-up").click()
                                self.assertEqual(page.locator("#home-order li").first.get_attribute("data-section"),"services")
                                page.locator("#home-reset").click()
                                self.assertEqual(page.locator("#home-order li").first.get_attribute("data-section"),"offres")
                                page.locator("#home-services-up").click()
                                self.assertEqual(page.locator("#navigation-order li").count(),8)
                                self.assertEqual(page.locator("#expertises-order li").count(),3)
                                self.assertEqual(page.locator("#secteurs-order li").count(),3)
                                page.locator("#navigation-offres-up").click()
                                page.locator("#expertises-technology-up").click()
                                page.locator("#secteurs-business-up").click()
                                page.select_option("#nav-language","en")
                                self.assertEqual(page.locator("#navigation-order li span").first.inner_text(),"Our services")
                                page.locator("#navigation-reset").click()
                                self.assertEqual(page.locator("#navigation-order li").first.get_attribute("data-entry"),"expertises")
                                page.locator("#navigation-offres-up").click()
                                page.locator("#expertises-technology-up").click()
                                page.locator("#secteurs-business-up").click()
                                with page.expect_download() as event:
                                    page.locator("#export").click()
                                target=root/("config-"+str(width)+".json")
                                event.value.save_as(target)
                                config=json.loads(target.read_text())
                                self.assertEqual(config["navigationOrder"],["offres","expertises","references","carriere","apropos","solutions","secteurs","blog"])
                                self.assertEqual(config["submenuOrder"],{"expertises":["technology","consulting","projects"],"secteurs":["business","operations","institutions"]})
                                self.assertEqual(config["homeOrder"],["services","offres",*original_order[2:]])
                                self.assertEqual(config["spacing"],{"sectionMobile":24,"sectionDesktop":40,"gap":14,"cardPadding":16})
                                self.assertEqual(config["typography"]["heroDesktop"],40)
                                self.assertEqual(config["colors"],{"night":"#350950","primary":"#4A1590","accent":"#622A96","gold":"#C6A467","surface":"#F3EFFB"})
                                self.assertEqual({a["slot"]:a["mediaId"] for a in config["assignments"]},{"home-hero":"hero-test","sector-mines":"sector-test","expertise-data-engineering":"photo-test","solution-mines":"illustration-test"})
                                page.locator("#slot-home-hero").select_option("")
                                self.assertEqual(page.locator("#slot-home-hero").input_value(),"")
                                page.locator("#config-import").set_input_files(str(target))
                                page.wait_for_function("document.querySelector('#config-status').textContent.includes('Configuration rouverte')")
                                self.assertEqual(page.locator("#slot-home-hero").input_value(),"hero-test")
                                self.assertEqual(page.locator("#type-heroDesktop").input_value(),"40")
                                self.assertEqual(page.locator("#spacing-gap").input_value(),"14")
                                self.assertEqual(page.locator("#home-order li").first.get_attribute("data-section"),"services")
                                self.assertEqual(page.locator("#navigation-order li").first.get_attribute("data-entry"),"offres")
                                bad={**config,"assignments":[{"slot":"home-hero","mediaId":"sector-test"}]}
                                page.locator("#config-import").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":json.dumps(bad).encode()})
                                page.wait_for_function("document.querySelector('#config-status').textContent.includes('Import refusé')")
                                self.assertEqual(page.locator("#slot-home-hero").input_value(),"hero-test")
                                import hashlib
                                payload={"schema_version":1,"theme":None,"media":[{"slot":"home-hero","mediaId":"hero-test","source_sha256":"a"*64}]}
                                saved={**payload,"id":hashlib.sha256(json.dumps(payload,separators=(",",":")).encode()).hexdigest(),"status":"DRAFT","publication_authorized":False}
                                page.locator("#config-import").set_input_files({"name":"saved.json","mimeType":"application/json","buffer":json.dumps(saved).encode()})
                                page.wait_for_function("document.querySelector('#config-status').textContent.includes('Configuration rouverte')")
                                self.assertEqual(page.locator("#slot-home-hero").input_value(),"hero-test")
                                self.assertEqual(page.locator("#slot-sector-mines").input_value(),"")
                                self.assertEqual(page.locator("#type-heroDesktop").input_value(),"36")
                                self.assertEqual(page.locator("#spacing-preset").input_value(),"original")
                                self.assertEqual(page.locator("#home-order li").first.get_attribute("data-section"),"offres")
                                self.assertEqual(page.locator("#navigation-order li").first.get_attribute("data-entry"),"expertises")
                                payload2={**payload,"schema_version":2,"typography":config["typography"]}
                                saved2={**payload2,"id":hashlib.sha256(json.dumps(payload2,separators=(",",":")).encode()).hexdigest(),"status":"DRAFT","publication_authorized":False}
                                page.locator("#config-import").set_input_files({"name":"saved2.json","mimeType":"application/json","buffer":json.dumps(saved2).encode()})
                                page.wait_for_function("document.querySelector('#type-heroDesktop').value==='40'")
                                payload3={**payload2,"schema_version":3,"spacing":config["spacing"]}
                                saved3={**payload3,"id":hashlib.sha256(json.dumps(payload3,separators=(",",":")).encode()).hexdigest(),"status":"DRAFT","publication_authorized":False}
                                page.locator("#config-import").set_input_files({"name":"saved3.json","mimeType":"application/json","buffer":json.dumps(saved3).encode()})
                                page.wait_for_function("document.querySelector('#spacing-gap').value==='14'")
                                payload4={**payload3,"schema_version":4,"spacing":None,"homeOrder":config["homeOrder"]}
                                saved4={**payload4,"id":hashlib.sha256(json.dumps(payload4,separators=(",",":")).encode()).hexdigest(),"status":"DRAFT","publication_authorized":False}
                                page.locator("#config-import").set_input_files({"name":"saved4.json","mimeType":"application/json","buffer":json.dumps(saved4).encode()})
                                page.wait_for_function("document.querySelector('#home-order li').dataset.section==='services'")
                                self.assertEqual(page.locator("#spacing-preset").input_value(),"original")
                                payload5={**payload4,"schema_version":5,"navigationOrder":config["navigationOrder"],"submenuOrder":config["submenuOrder"]}
                                saved5={**payload5,"id":hashlib.sha256(json.dumps(payload5,separators=(",",":")).encode()).hexdigest(),"status":"DRAFT","publication_authorized":False}
                                page.locator("#config-import").set_input_files({"name":"saved5.json","mimeType":"application/json","buffer":json.dumps(saved5).encode()})
                                page.wait_for_function("document.querySelector('#navigation-order li').dataset.entry==='offres'")
                                self.assertEqual(page.locator("#expertises-order li").first.get_attribute("data-entry"),"technology")
                                self.assertEqual(page.locator("#secteurs-order li").first.get_attribute("data-entry"),"business")
                                page.locator("#config-import").set_input_files({"name":"tampered.json","mimeType":"application/json","buffer":json.dumps({**saved,"id":"b"*64}).encode()})
                                page.wait_for_function("document.querySelector('#config-status').textContent.includes('Import refusé')")
                                self.assertEqual(page.locator("#slot-home-hero").input_value(),"hero-test")
                                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
                                self.assertEqual(errors,[])
                                context.close()
                        browser.close()
                finally:
                    server.shutdown()
                    thread.join(timeout=5)

if __name__=="__main__":
    unittest.main()
