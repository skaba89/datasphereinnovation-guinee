"""V365 DSIG Software Collection, rendered: no horizontal overflow from 360 to 1920 px, mobile menu and submenus
by keyboard, catalogue filters (search, industry, need, count, reset, empty state), readable buttons, visible focus,
reduced motion; with the legally gated form (test-only legal data): layout, validation, submission and
failure fallback against a mocked API. The local Chromium can be named with DSIG_CHROMIUM."""
import functools
import http.server
import os
import pathlib
import subprocess
import tempfile
import threading
import unittest
from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
WIDTHS = [360, 390, 430, 768, 1024, 1440, 1920]
PAGES = ["index.html", "en.html", "logiciels.html", "software.html", "expertises.html", "a-propos.html", "contact.html",
         "produits-kora-finance.html", "produits-minefleet-360.html", "expertise-appels-d-offres-marches.html",
         "secteurs-mines.html", "offres-saas.html", "mentions-legales.html", "404.html"]
RATIOS = """() => {
 const light=c=>{const f=v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])};
 const colours=s=>(s.match(/rgba?\\([^)]+\\)/g)||[]).map(x=>x.match(/[\\d.]+/g).map(Number)).filter(c=>c.length<4||c[3]===1);
 const ratio=(a,b)=>{const x=light(a),y=light(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
 return [...document.querySelectorAll('a.cx-btn,button.cx-btn')].filter(e=>e.getClientRects().length).map(e=>{
  let node=e,behind=[];
  while(node&&!behind.length){const s=getComputedStyle(node);behind=colours(s.backgroundImage);if(!behind.length)behind=colours(s.backgroundColor);node=node.parentElement}
  const text=colours(getComputedStyle(e).color)[0];
  return [e.textContent.trim(),Math.min(...(behind.length?behind:[[255,255,255]]).map(b=>ratio(text,b)))];
 });
}"""


class PublicCollectionBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.site = pathlib.Path(cls.tmp.name) / "site"
        # The private preview includes the product sheets, to test the sheet template; it is never deployed.
        subprocess.run(["node", str(ROOT / "scripts/build-public-site.mjs"), str(cls.site), "contact@dsig-consulting.com",
                        "--without-blog", "--signature", "--design", "--collection", "--catalogue-preview"],
                       check=True, stdout=subprocess.DEVNULL)
        handler = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *args: None})
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(handler, directory=str(cls.site)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/"
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=os.environ.get("DSIG_CHROMIUM") or None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def page(self, width, **extra):
        context = self.browser.new_context(viewport={"width": width, "height": 900}, **extra)
        self.addCleanup(context.close)
        page = context.new_page()
        requests = []
        page.on("request", lambda r: requests.append(r.url))
        page.requests = requests
        return page

    def test_no_horizontal_overflow_and_no_third_party(self):
        for width in WIDTHS:
            page = self.page(width)
            for name in PAGES:
                with self.subTest(width=width, page=name):
                    page.goto(self.base + name)
                    overflow = page.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth")
                    self.assertLessEqual(overflow, 0)
                    small = page.evaluate("[...document.querySelectorAll('a,button,summary,select,input')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.height&&!e.closest('p,li,dd,nav.cx-crumbs,.cx-crumbs,.legal,.policy,footer,figcaption')&&(r.height<24||r.width<24)}).map(e=>e.textContent.trim()||e.outerHTML.slice(0,60))")
                    self.assertEqual(small, [], "target size")
            self.assertTrue(all(u.startswith(self.base) for u in page.requests), "third-party request")

    def test_mobile_menu_and_submenus_by_keyboard(self):
        page = self.page(390)
        page.goto(self.base)
        menu, nav = page.locator("#menu"), page.locator("#links")
        expect(nav).to_be_hidden()
        menu.focus()
        page.keyboard.press("Enter")
        expect(menu).to_have_attribute("aria-expanded", "true")
        expect(nav).to_be_visible()
        summary = nav.locator("summary", has_text="Logiciels")
        summary.focus()
        page.keyboard.press("Enter")
        expect(nav.get_by_role("link", name="DSIG Software Collection")).to_be_visible()
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
        expect(menu).to_have_attribute("aria-expanded", "false")
        expect(menu).to_be_focused()

    def test_desktop_submenu_and_language_switch(self):
        page = self.page(1440)
        page.goto(self.base)
        page.locator("#links summary", has_text="Expertises").click()
        link = page.get_by_role("link", name="Appels d’offres & Marchés").first
        expect(link).to_be_visible()
        link.click()
        expect(page).to_have_url(self.base + "expertise-appels-d-offres-marches.html")
        page.goto(self.base)
        page.locator(".cx-lang").click()
        expect(page).to_have_url(self.base + "en.html")
        expect(page.locator("h1")).to_have_text("Make your data reliable and modernise your information systems in Guinea.")

    def test_catalogue_filters(self):
        page = self.page(1440)
        page.goto(self.base + "logiciels.html")
        count, cards = page.locator("[data-count]"), page.locator("[data-item]:visible")
        total = page.locator("[data-item]").count()
        self.assertEqual(total, 11 + 12)
        expect(count).to_have_text(f"{total} solutions affichées")
        page.get_by_label("Rechercher une solution").fill("minière")
        self.assertGreaterEqual(cards.count(), 1)
        self.assertTrue(all("min" in t.lower() for t in cards.all_inner_texts()))
        page.get_by_label("Rechercher une solution").fill("")
        page.get_by_label("Secteur").select_option("education")
        self.assertEqual(cards.count(), 3)  # two sheets and one family in the private preview
        page.get_by_label("Besoin").select_option("commerce")
        expect(count).to_have_text("0 solution affichée")
        expect(page.locator("[data-empty]")).to_be_visible()
        expect(page.locator("[data-empty] a.cx-btn")).to_have_attribute("href", "/contact.html")
        page.locator("[data-empty] button").click()
        expect(count).to_have_text(f"{total} solutions affichées")
        expect(page.get_by_label("Rechercher une solution")).to_be_focused()
        page.get_by_label("Besoin").select_option("public")
        page.get_by_role("button", name="Réinitialiser les filtres").first.click()
        self.assertEqual(cards.count(), total)

    def test_old_homepage_anchors_lead_to_their_new_page(self):
        page = self.page(1440)
        page.goto(self.base + "#apropos")
        page.wait_for_url(self.base + "a-propos.html#apropos")
        page.goto(self.base + "en.html#carriere")
        page.wait_for_url(self.base + "about.html#carriere")

    def test_buttons_readable_and_focus_visible(self):
        page = self.page(1280)
        for name in PAGES:
            page.goto(self.base + name)
            for text, ratio in page.evaluate(RATIOS):
                with self.subTest(page=name, button=text):
                    self.assertGreaterEqual(ratio, 4.5)
        page.goto(self.base)
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        shadow = page.evaluate("getComputedStyle(document.activeElement).boxShadow")
        self.assertNotEqual(shadow, "none")

    def test_reduced_motion(self):
        page = self.page(1440, reduced_motion="reduce")
        page.goto(self.base)
        card = page.locator(".cx-card").first
        card.hover()
        self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.cx-card')).transform"), "none")
        self.assertIn(page.evaluate("getComputedStyle(document.querySelector('.cx-btn')).transitionDuration"), ["0s", "0s, 0s, 0s, 0s"])


    def test_contact_page_layout(self):
        # The homepage contact reset must not reach the contact page (regression of the V365 activation).
        page = self.page(1440)
        page.goto(self.base + "contact.html")
        self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('#contact')).display"), "grid")
        self.assertGreater(page.locator("#contact-title").bounding_box()["x"], 40)


# Test-only build: fictitious validated legal fields, never deployed. The real build refuses the form (legal gate).
FORM_BUILD = """
const [root,out]=process.argv.slice(1);
const {build}=await import(root+'/scripts/build-public-site.mjs');
const {legalFields}=await import(root+'/scripts/legal-content.mjs');
const fields=legalFields.map(f=>({...f,value:'Valeur de recette '+f.id,confirmed:true,source:'Pièce de recette',validatedBy:'Validateur de recette'}));
build(out,'contact@dsig-consulting.com',{form:true,fields,publishBlog:false,signature:true,design:true,collection:true});
"""


class PublicCollectionFormBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.site = pathlib.Path(cls.tmp.name) / "site"
        subprocess.run(["node", "--input-type=module", "-e", FORM_BUILD, str(ROOT), str(cls.site)], check=True, stdout=subprocess.DEVNULL)
        handler = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *args: None})
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(handler, directory=str(cls.site)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/"
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=os.environ.get("DSIG_CHROMIUM") or None)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def page(self, width, status=201, body='{"id":"DSIG-0001","message":"Demande DSIG-0001 reçue."}'):
        context = self.browser.new_context(viewport={"width": width, "height": 900})
        self.addCleanup(context.close)
        page = context.new_page()
        sent = []
        def api(route):
            sent.append(route.request.post_data_json)
            route.fulfill(status=status, content_type="application/json", body=body)
        page.route("**/api/contact", api)
        return page, sent

    def fill(self, page):
        page.fill("input[name=nom]", "Awa Test")
        page.fill("input[name=org]", "Organisation de recette")
        page.fill("input[name=email]", "awa@example.org")
        page.select_option("select[name=besoin]", "Partenariat")
        page.fill("textarea[name=message]", "Message de recette pour le formulaire public.")
        page.check("input[name=consent]")

    def test_layout_on_every_width(self):
        for width in WIDTHS:
            with self.subTest(width=width):
                page, _ = self.page(width)
                page.goto(self.base + "contact.html")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                expect(page.locator("#request button[type=submit]")).to_be_enabled()
                self.assertFalse(page.locator("#request-unavailable").count())
                trap = page.locator(".request-honeypot").bounding_box()
                self.assertLessEqual(trap["width"] * trap["height"], 1)
                for field in page.locator("#request :is(input:not([name=website]),select,textarea,button)").all():
                    box = field.bounding_box()
                    self.assertGreaterEqual(min(box["width"], box["height"]), 22)

    def test_submission_success(self):
        page, sent = self.page(390)
        page.goto(self.base + "contact.html")
        page.click("#request button[type=submit]")
        expect(page.locator("#request-status")).to_contain_text("Vérifiez")
        self.assertEqual(sent, [])
        self.fill(page)
        page.click("#request button[type=submit]")
        # Fixed confirmation: the internal identifier is never shown to the visitor.
        expect(page.locator("#request-status")).to_have_text("Votre demande est enregistrée. Nous vous répondrons à l’adresse e-mail indiquée.")
        expect(page.locator("#request-status")).not_to_contain_text("DSIG-0001")
        self.assertEqual(len(sent), 1)
        data = sent[0]
        self.assertEqual((data["nom"], data["besoin"], data["consent"], data["language"], data["website"]),
                         ("Awa Test", "Partenariat", True, "fr", ""))
        expect(page.locator("input[name=nom]")).to_have_value("")

    def test_submission_failure_offers_email(self):
        page, sent = self.page(1440, status=503, body="{}")
        page.goto(self.base + "contact-us.html")
        self.fill(page)
        page.click("#request button[type=submit]")
        expect(page.locator("#request-status")).to_contain_text("contact@dsig-consulting.com")
        self.assertEqual(sent[0]["language"], "en")
        expect(page.locator("#request button[type=submit]")).to_be_enabled()

    def test_unpublished_product_name_finds_nothing_and_offers_contact(self):
        # FretSignal stays internal (owner decision of 15 Dec 2026): the public catalogue must not reveal it.
        page, _ = self.page(390)
        page.goto(self.base + "logiciels.html")
        self.assertNotIn("fretsignal", page.content().lower())
        page.get_by_label("Rechercher une solution").fill("FretSignal")
        expect(page.locator("[data-count]")).to_have_text("0 solution affichée")
        expect(page.locator("[data-empty]")).to_be_visible()
        contact = page.locator("[data-empty] a.cx-btn")
        expect(contact).to_have_text("Parlons de votre projet")
        contact.click()
        expect(page).to_have_url(self.base + "contact.html")

    def test_offer_buttons_open_the_form_with_their_request_type(self):
        # « Demander un devis » / « une démonstration » on an offer page: the form, with that type chosen, not a mail app.
        page, _ = self.page(390)
        for offer, button, need, subject in (
                ("offres-regie.html", "Demander un devis", "Demande de devis", "Expertise en régie"),
                ("offres-saas.html", "Demander une démonstration", "Demande de démonstration", "Solutions SaaS et applications métiers"),
                ("offers-formation.html", "Request a quote", "Demande de devis", "Training and knowledge transfer")):
            page.goto(self.base + offer)
            page.get_by_role("link", name=button, exact=True).click()
            expect(page.locator("#request [name=besoin]")).to_have_value(need)
            expect(page.locator("#request [name=solution]")).to_have_value(subject)
            expect(page.locator("#request [name=nom]")).to_have_value("")
        # Arriving without an intent: nothing is chosen for the visitor.
        page.goto(self.base + "contact.html")
        expect(page.locator("#request [name=besoin]")).to_have_value("")

    def test_shared_link_opens_one_sector(self):
        # LinkedIn posts link to the catalogue filtered on their sector; unknown values change nothing.
        page, _ = self.page(1440)
        for lang_page, query in (("logiciels.html", "?secteur=transport-logistique"), ("software.html", "?sector=transport-logistique")):
            page.goto(self.base + lang_page + query)
            expect(page.get_by_label("Secteur" if lang_page == "logiciels.html" else "Industry")).to_have_value("transport-logistique")
            cards = page.locator("[data-item]:visible")
            self.assertGreaterEqual(cards.count(), 1)
            self.assertTrue(all(el.get_attribute("data-sector") == "transport-logistique" for el in cards.all()))
        page.goto(self.base + "logiciels.html?secteur=%3Cscript%3E")
        self.assertEqual(page.locator("[data-item]:visible").count(), page.locator("[data-item]").count())

    def test_contact_form_by_keyboard_on_a_small_phone(self):
        # 360 px: no horizontal scroll, the first field follows the title, every control shows its focus.
        page, sent = self.page(360)
        page.goto(self.base + "contact.html")
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth-innerWidth"), 0)
        self.assertLess(page.locator("input[name=nom]").bounding_box()["y"], 844, "first field on the first screen")
        page.locator("input[name=nom]").focus()
        seen = []
        for _ in range(12):
            name = page.evaluate("document.activeElement.name || document.activeElement.textContent.trim()")
            outline = page.evaluate("getComputedStyle(document.activeElement).outlineStyle")
            seen.append(name)
            self.assertNotEqual(outline, "none", name + " shows its focus")
            if name == "Envoyer ma demande":
                break
            page.keyboard.press("Tab")
        self.assertEqual(seen, ["nom", "org", "email", "besoin", "solution", "message", "notice de confidentialité", "consent", "Envoyer ma demande"][:len(seen)])
        self.assertEqual(seen[-1], "Envoyer ma demande")

    def test_home_pages_keep_email_contact(self):
        page, _ = self.page(1440)
        for name in ["index.html", "en.html"]:
            page.goto(self.base + name)
            self.assertEqual(page.locator("form").count(), 0)
            self.assertEqual(page.locator("#contact.sig-by-mail").count(), 1)

if __name__ == "__main__":
    unittest.main()
