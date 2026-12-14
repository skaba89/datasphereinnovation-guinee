"""Rendered contrast (WCAG 1.4.3) and keyboard focus (2.4.7, 1.4.11) of every public call to action."""
import functools
import http.server
import pathlib
import subprocess
import tempfile
import threading
import unittest
from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
# Lowest ratio between the text and each colour painted behind it: every gradient stop counts.
RATIOS = """() => {
 const light=c=>{const f=v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])};
 const colours=s=>(s.match(/rgba?\\([^)]+\\)/g)||[]).map(x=>x.match(/[\\d.]+/g).map(Number)).filter(c=>c.length<4||c[3]===1);
 const ratio=(a,b)=>{const x=light(a),y=light(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
 return [...document.querySelectorAll('a.btn,button.btn')].filter(e=>e.getClientRects().length).map(e=>{
  let node=e,behind=[];
  while(node&&!behind.length){const s=getComputedStyle(node);behind=colours(s.backgroundImage);if(!behind.length)behind=colours(s.backgroundColor);node=node.parentElement}
  const text=colours(getComputedStyle(e).color)[0];
  return [e.textContent.trim(),Math.min(...(behind.length?behind:[[255,255,255]]).map(b=>ratio(text,b)))];
 });
}"""


class PublicButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.site = pathlib.Path(cls.tmp.name) / "site"
        subprocess.run(["node", str(ROOT / "scripts/build-public-site.mjs"), str(cls.site),
                        "contact@dsig-consulting.com", "--without-blog", "--signature"], check=True, stdout=subprocess.DEVNULL)
        handler = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *args: None})
        cls.server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(handler, directory=str(cls.site)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/"
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def test_every_button_is_readable(self):
        page = self.browser.new_page(viewport={"width": 1280, "height": 900})
        seen = 0
        for file in sorted(self.site.glob("*.html")):
            page.goto(self.base + file.name)
            for text, ratio in page.evaluate(RATIOS):
                seen += 1
                with self.subTest(page=file.name, button=text):
                    self.assertGreaterEqual(ratio, 4.5)
        self.assertGreater(seen, 100)

    def test_published_home_leads_to_email_without_form(self):
        for width in (320, 390, 1440):
            for path in ("index.html", "en.html"):
                with self.subTest(width=width, page=path):
                    page = self.browser.new_page(viewport={"width": width, "height": 900})
                    errors, posts = [], []
                    page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
                    page.on("request", lambda request, posts=posts: posts.append(request.url) if request.method != "GET" else None)
                    page.goto(self.base + path)
                    self.assertEqual(page.locator("form,input,textarea").count(), 0)
                    email = page.locator("#contact .btn")
                    self.assertRegex(email.get_attribute("href"), r"^mailto:contact@dsig-consulting\.com\?subject=\w")
                    for link in (".sig-actions .btn", ".sector-choice >> nth=0", ".offer-grid .btn >> nth=0"):
                        page.locator(link).click()
                        expect(email).to_be_in_viewport()
                    if width < 1101:
                        page.click("#menu")
                        page.locator("#links .sig-menu-contact").click()
                        expect(page.locator("#links")).to_be_hidden()
                        expect(email).to_be_in_viewport()
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth-innerWidth"), 0)
                    self.assertEqual(errors + posts, [])
                    page.close()

    def test_saas_calls_to_action_on_mobile_and_keyboard(self):
        for name, labels in (("offres-saas.html", ["Demander un devis", "Demander une démonstration"]),
                             ("offers-saas.html", ["Request a quote", "Request a demonstration"])):
            for width in (320, 375, 1280):
                page = self.browser.new_page(viewport={"width": width, "height": 800})
                page.goto(self.base + name)
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth-innerWidth"), 0)
                reached = []
                for _ in range(60):
                    page.keyboard.press("Tab")
                    text, outline, shadow = page.evaluate(
                        "()=>{const e=document.activeElement,s=getComputedStyle(e);"
                        "return [e.textContent.trim(),s.outlineStyle+' '+s.outlineWidth+' '+s.outlineColor,s.boxShadow]}")
                    if text in labels:
                        reached.append(text)
                        # White ring then dark ring: one of them contrasts with any page background.
                        self.assertEqual(outline, "solid 3px rgb(255, 255, 255)")
                        self.assertEqual(shadow, "rgb(53, 9, 80) 0px 0px 0px 6px")
                    if reached == labels:
                        break
                self.assertEqual(reached, labels, f"{name} {width}")
                page.close()


if __name__ == "__main__":
    unittest.main()
