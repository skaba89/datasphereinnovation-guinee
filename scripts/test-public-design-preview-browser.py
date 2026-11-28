"""Check the combined theme and all 60 media slots in real Chromium."""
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

class UnifiedPreviewTests(unittest.TestCase):
    def test_combined_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            store,processed,out=(root/x for x in ("store","processed","preview"))
            processed.mkdir()
            for kind,color in (("hero","navy"),("sector","green"),("photo","red"),("illustration","orange")):
                source=root/(kind+".png")
                Image.new("RGB",(640,480),color).save(source)
                item={"id":kind,"kind":kind,"sourceUrl":"https://example.com/test.png","rights":"owned","altFr":"Image FR "+kind+" $&","altEn":"Image EN "+kind+" $&","sha256":hashlib.sha256(source.read_bytes()).hexdigest()}
                meta=root/(kind+".json")
                meta.write_text(json.dumps(item),encoding="utf-8")
                subprocess.run(["node","scripts/import-public-media.mjs",str(store),str(meta),str(source),str(processed/kind)],cwd=ROOT,check=True,capture_output=True)
            code="""import {mediaSlots} from './scripts/public-media-slots.mjs';
import {createThemeDraft} from './scripts/public-theme-drafts.mjs';
import {createDesignDraft} from './scripts/public-design-draft.mjs';
import {listMedia} from './scripts/public-media-store.mjs';
const theme=createThemeDraft({night:'#102C26',primary:'#245B43',accent:'#006E69',gold:'#C6A467',surface:'#F1F6F2'});
console.log(JSON.stringify(createDesignDraft(theme,Object.entries(mediaSlots).map(([slot,m])=>({slot,mediaId:m.kind})),listMedia(process.argv[1]))));"""
            draft=root/"design.json"
            draft.write_bytes(subprocess.check_output(["node","--input-type=module","-e",code,str(store)],cwd=ROOT))
            subprocess.run(["node","scripts/preview-public-design.mjs",str(store),str(processed),str(draft),str(out)],cwd=ROOT,check=True,capture_output=True)
            report=json.loads((out/"preview-design-report.json").read_text())
            self.assertFalse(report["publication_authorized"])
            self.assertEqual(report["affected_pages"],98)
            self.assertEqual(len(report["assignments"]),60)
            pages={}
            for a in report["assignments"]:
                for name in a["pages"]:
                    pages.setdefault(name,[]).append(a)
            self.assertEqual(len(pages),98)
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
                            page.on("pageerror",lambda e:errors.append(str(e)))
                            for name,assignments in pages.items():
                                with self.subTest(width=width,page=name):
                                    errors.clear()
                                    self.assertEqual(page.goto(base+"/"+name).status,200)
                                    self.assertEqual(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--dsig-theme-primary').trim().toUpperCase()"),"#245B43")
                                    for asset in set(a["asset"] for a in assignments):
                                        group=[a for a in assignments if a["asset"]==asset]
                                        images=page.locator('img[src="'+asset+'"]')
                                        self.assertEqual(images.count(),len(group))
                                        lang="EN" if name=="en.html" or name.startswith(("sectors-","expertise-en-","offers-")) else "FR"
                                        for i in range(images.count()):
                                            img=images.nth(i)
                                            img.scroll_into_view_if_needed()
                                            self.assertTrue(img.is_visible())
                                            self.assertEqual(img.get_attribute("alt"),"Image "+lang+" "+group[0]["mediaId"]+" $&")
                                            img.evaluate("i=>i.decode()")
                                            self.assertEqual(img.evaluate("i=>[i.naturalWidth,i.naturalHeight]"),[640,480])
                                    self.assertEqual(page.locator("h1").count(),1)
                                    self.assertEqual(page.locator('meta[name="robots"]').get_attribute("content"),"noindex,nofollow")
                                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))
                                    self.assertEqual(errors,[])
                            context.close()
                        browser.close()
                finally:
                    server.shutdown()
                    thread.join(timeout=5)

if __name__=="__main__":
    unittest.main()
