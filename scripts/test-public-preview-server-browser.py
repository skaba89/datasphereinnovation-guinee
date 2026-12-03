"""End-to-end local preview with real Chromium and an empty private inventory."""
import json
import pathlib
import subprocess
import tempfile
import unittest
from playwright.sync_api import sync_playwright, expect
ROOT=pathlib.Path(__file__).resolve().parents[1]
class PreviewServiceTests(unittest.TestCase):
    def test_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            for name in ("inventory","processed"):
                (root/name).mkdir()
            registry=root/"slots.json"
            subprocess.run(["node","scripts/export-public-media-slots.mjs",str(registry)],cwd=ROOT,check=True)
            code="import {createPreviewServer} from './scripts/public-design-preview-server.mjs';const s=createPreviewServer(process.argv[1],process.argv[2]);s.listen(0,'127.0.0.1',()=>console.log(s.address().port));process.on('SIGTERM',()=>s.close());"
            proc=subprocess.Popen(["node","--input-type=module","-e",code,str(root/"inventory"),str(root/"processed")],cwd=ROOT,stdout=subprocess.PIPE,text=True)
            try:
                base="http://127.0.0.1:"+str(int(proc.stdout.readline().strip()))
                with sync_playwright() as pw:
                    browser=pw.chromium.launch()
                    for width in (390,1366):
                        context=browser.new_context(viewport={"width":width,"height":900})
                        context.route("**/*",lambda r:r.continue_() if r.request.url.startswith(base+"/") else r.abort())
                        page=context.new_page()
                        page.goto(base+"/public-design-editor/")
                        expect(page.locator("#dashboard-routes")).to_have_text("120")
                        expect(page.locator("#dashboard-engines")).to_have_text("10")
                        expect(page.locator("#dashboard-overrides")).to_have_text("0")
                        expect(page.locator("#dashboard-slots")).to_have_text("—")
                        expect(page.locator("#dashboard-media")).to_have_text("—")
                        expect(page.locator("#dashboard-assigned")).to_have_text("0")
                        nav=page.locator(".studio-nav")
                        expect(nav).to_be_visible()
                        self.assertEqual(nav.locator("a").count(),11)
                        for target in nav.locator("a").evaluate_all("(links) => links.map(a => a.getAttribute('href'))"):
                            expect(page.locator(target)).to_have_count(1)
                        self.assertEqual(nav.evaluate("(node) => getComputedStyle(node).position"),"static" if width==390 else "sticky")
                        self.assertTrue(page.locator("html").evaluate("(node) => node.scrollWidth <= node.clientWidth + 1"))
                        nav.locator('a[href="#studio-media"]').focus()
                        page.keyboard.press("Enter")
                        expect(page).to_have_url(base+"/public-design-editor/#studio-media")
                        expect(page.locator("#slots")).to_be_visible()
                        fixture_code = """import {designFromConfig} from './scripts/public-design-config.mjs';const d=title=>designFromConfig({colors:null,assignments:[],editorial:{seoEditorial:{'/':{title}}}},[]);console.log(JSON.stringify([d('Avant'),d('Après')]));"""
                        before,after=json.loads(subprocess.check_output(["node","--input-type=module","-e",fixture_code],cwd=ROOT,text=True))
                        for selector,draft in (("#compare-before",before),("#compare-after",after)):
                            page.locator(selector).set_input_files({"name":"draft.json","mimeType":"application/json","buffer":json.dumps(draft,ensure_ascii=False).encode()})
                        page.locator("#compare-run").click()
                        expect(page.locator("#compare-status")).to_contain_text("1 modification(s)")
                        expect(page.locator("#compare-results")).to_contain_text("Après")
                        page.select_option("#compare-filter","added")
                        expect(page.locator("#compare-results article")).to_have_count(0)
                        page.select_option("#compare-filter","modified")
                        expect(page.locator("#compare-results article")).to_have_count(1)
                        after["id"]="0"*64
                        page.locator("#compare-after").set_input_files({"name":"invalid.json","mimeType":"application/json","buffer":json.dumps(after).encode()})
                        page.locator("#compare-run").click()
                        expect(page.locator("#compare-status")).to_contain_text("Comparaison refusée")
                        expect(page.locator("#compare-results article")).to_have_count(0)
                        page.locator("#slots").set_input_files(str(registry))
                        page.locator("#catalog").set_input_files({"name":"catalog.json","mimeType":"application/json","buffer":json.dumps({"schema_version":1,"publication_authorized":False,"items":[]}).encode()})
                        expect(page.locator("#preview")).to_be_enabled(timeout=15000)
                        expect(page.locator("#dashboard-slots")).to_have_text("60")
                        expect(page.locator("#dashboard-media")).to_have_text("0")
                        page.locator("#config-import").set_input_files({"name":"v6.json","mimeType":"application/json","buffer":json.dumps(before,ensure_ascii=False).encode()})
                        expect(page.locator("#config-status")).to_contain_text("Configuration rouverte")
                        expect(page.locator("#dashboard-overrides")).to_have_text("1")
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        exported=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        self.assertEqual(exported["editorial"],before["editorial"])
                        invalid=dict(before,id="0"*64)
                        page.locator("#config-import").set_input_files({"name":"invalid.json","mimeType":"application/json","buffer":json.dumps(invalid).encode()})
                        expect(page.locator("#config-status")).to_contain_text("Import refusé")
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        self.assertEqual(json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))["editorial"],before["editorial"])
                        page.get_by_role("button",name="Charger les surcharges actuelles").click()
                        page.get_by_role("button",name="Transférer vers le brouillon JSON").click()
                        expect(page.get_by_text("Tous les champs FR et EN sont obligatoires.")).to_be_visible()
                        hero_code="import {defaultHeroContent} from './scripts/public-hero-content.mjs';console.log(JSON.stringify(defaultHeroContent));"
                        hero=json.loads(subprocess.check_output(["node","--input-type=module","-e",hero_code],cwd=ROOT,text=True))
                        hero["fr"]["heading"]="Titre de qualification"
                        for lang,fields in hero.items():
                            for key,value in fields.items():
                                page.locator("#hero-field-"+lang+"-"+key).fill(value)
                        page.get_by_role("button",name="Transférer vers le brouillon JSON").click()
                        page.get_by_role("button",name="Valider les modifications",exact=True).click()
                        expect(page.get_by_text("Modifications validées — brouillon non publié.")).to_be_visible()
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        changed=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        self.assertEqual(changed["editorial"]["heroContent"],hero)
                        self.assertEqual(changed["editorial"]["seoEditorial"],before["editorial"]["seoEditorial"])
                        expect(page.locator("#seo-route option")).to_have_count(120)
                        page.select_option("#seo-route","/en.html")
                        page.get_by_role("button",name="Charger cette page").click()
                        page.locator("#seo-field-title").fill("English qualification")
                        page.get_by_role("button",name="Transférer les champs SEO").click()
                        page.get_by_role("button",name="Valider les modifications",exact=True).click()
                        expect(page.get_by_text("Modifications validées — brouillon non publié.")).to_be_visible()
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        seo_export=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        self.assertEqual(seo_export["editorial"]["seoEditorial"]["/en.html"]["title"],"English qualification")
                        self.assertEqual(seo_export["editorial"]["seoEditorial"]["/"],before["editorial"]["seoEditorial"]["/"])
                        self.assertEqual(seo_export["editorial"]["heroContent"],hero)
                        institution_code="import {defaultInstitutionContent} from './scripts/public-institution-content.mjs';import {defaultLeadershipContent} from './scripts/public-leadership-content.mjs';console.log(JSON.stringify([defaultInstitutionContent,defaultLeadershipContent]));"
                        institution,leadership=json.loads(subprocess.check_output(["node","--input-type=module","-e",institution_code],cwd=ROOT,text=True))
                        institution["fr"]["title"]="Vision de qualification"
                        leadership["fr"]["moussaBio"]="Biographie de test"
                        leadership["en"]["moussaBio"]="Test biography"
                        for engine,label,data in (("institutionContent","Vision et engagements",institution),("leadershipContent","Direction",leadership)):
                            page.get_by_role("button",name="Charger "+label,exact=True).click()
                            for lang,fields in data.items():
                                for key,value in fields.items():
                                    page.locator("#"+engine+"-"+lang+"-"+key).fill(value)
                            page.get_by_role("button",name="Transférer "+label,exact=True).click()
                        page.get_by_role("button",name="Valider les modifications",exact=True).click()
                        expect(page.get_by_text("Modifications validées — brouillon non publié.")).to_be_visible()
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        institutional_export=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        self.assertEqual(institutional_export["editorial"]["institutionContent"],institution)
                        self.assertEqual(institutional_export["editorial"]["leadershipContent"],leadership)
                        self.assertEqual(institutional_export["editorial"]["seoEditorial"],seo_export["editorial"]["seoEditorial"])
                        self.assertEqual(institutional_export["editorial"]["heroContent"],hero)
                        for choice,values in (("fr:offres",["OFFRES","Nos offres de qualification","Description de qualification"]),("en:services",["SERVICES","Test services","Test description"])):
                            page.select_option("#home-editorial-choice",choice)
                            page.get_by_role("button",name="Charger la section",exact=True).click()
                            for key,value in zip(("tag","title","description"),values):
                                page.locator("#home-editorial-"+key).fill(value)
                            page.get_by_role("button",name="Transférer la section",exact=True).click()
                        page.get_by_role("button",name="Valider les modifications",exact=True).click()
                        expect(page.get_by_text("Modifications validées — brouillon non publié.")).to_be_visible()
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        home_export=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        self.assertEqual(home_export["editorial"]["homeEditorial"]["fr"]["offres"]["title"],"Nos offres de qualification")
                        self.assertEqual(home_export["editorial"]["homeEditorial"]["en"]["services"]["title"],"Test services")
                        for engine,value in institutional_export["editorial"].items():
                            self.assertEqual(home_export["editorial"][engine],value)
                        commercial_expected={}
                        for engine,label,fields in (("offerEditorial","Offres",{"description":"Description test","deliverables":"Livrables test","examples-0":"Exemple un","examples-1":"Exemple deux","examples-2":"Exemple trois"}),("expertiseEditorial","Expertises",{"description":"Description test","benefit":"Bénéfice test","scope":"Périmètre test","deliverables":"Livrables test"})):
                            expect(page.get_by_role("button",name="Charger "+label,exact=True)).to_be_enabled()
                            choice=page.locator("#"+engine+"-choice")
                            selected=choice.locator("option").first.get_attribute("value")
                            self.assertTrue(selected.startswith("fr:"))
                            choice.select_option(selected)
                            page.get_by_role("button",name="Charger "+label,exact=True).click()
                            for key,value in fields.items():
                                page.locator("#"+engine+"-"+key).fill(value)
                            page.get_by_role("button",name="Transférer "+label,exact=True).click()
                            commercial_expected[engine]=selected.split(":",1)[1]
                        page.get_by_role("button",name="Valider les modifications",exact=True).click()
                        expect(page.get_by_text("Modifications validées — brouillon non publié.")).to_be_visible()
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        commercial_export=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        for engine,slug in commercial_expected.items():
                            self.assertEqual(commercial_export["editorial"][engine]["fr"][slug]["description"],"Description test")
                        for engine,value in home_export["editorial"].items():
                            self.assertEqual(commercial_export["editorial"][engine],value)
                        sector_expected={}
                        sector_fields={"description":"Description sectorielle test"}
                        for i in range(5):
                            sector_fields["sections-"+str(i)+"-0"]="Titre section "+str(i)
                            sector_fields["sections-"+str(i)+"-1"]="Texte section "+str(i)
                        for engine,label,fields in (("sectorEditorial","Secteurs",sector_fields),("solutionEditorial","Solutions",{"audience":"Public test","benefit":"Bénéfice test"})):
                            expect(page.get_by_role("button",name="Charger "+label,exact=True)).to_be_enabled()
                            choice=page.locator("#"+engine+"-choice")
                            selected=choice.locator("option").first.get_attribute("value")
                            choice.select_option(selected)
                            page.get_by_role("button",name="Charger "+label,exact=True).click()
                            for key,value in fields.items():
                                page.locator("#"+engine+"-"+key).fill(value)
                            page.get_by_role("button",name="Transférer "+label,exact=True).click()
                            sector_expected[engine]=selected.split(":",1)[1]
                        page.get_by_role("button",name="Valider les modifications",exact=True).click()
                        expect(page.get_by_text("Modifications validées — brouillon non publié.")).to_be_visible()
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        sector_export=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        self.assertEqual(sector_export["editorial"]["sectorEditorial"]["fr"][sector_expected["sectorEditorial"]]["sections"],[[sector_fields["sections-"+str(i)+"-0"],sector_fields["sections-"+str(i)+"-1"]] for i in range(5)])
                        self.assertEqual(sector_export["editorial"]["solutionEditorial"]["fr"][sector_expected["solutionEditorial"]]["benefit"],"Bénéfice test")
                        for engine,value in commercial_export["editorial"].items():
                            self.assertEqual(sector_export["editorial"][engine],value)
                        expect(page.get_by_role("button",name="Charger article",exact=True)).to_be_enabled()
                        article=page.locator("#blog-editorial-choice")
                        selected=article.locator("option").first.get_attribute("value")
                        article.select_option(selected)
                        page.get_by_role("button",name="Charger article",exact=True).click()
                        page.locator("#blog-editorial-title").fill("Article de qualification")
                        page.locator("#blog-editorial-description").fill("Description de qualification")
                        sections=page.locator("textarea[id^='blog-editorial-sections-']")
                        self.assertGreater(sections.count(),0)
                        for i in range(sections.count()):
                            sections.nth(i).fill("Contenu section "+str(i))
                        page.get_by_role("button",name="Transférer article",exact=True).click()
                        page.get_by_role("button",name="Valider les modifications",exact=True).click()
                        expect(page.get_by_text("Modifications validées — brouillon non publié.")).to_be_visible()
                        with page.expect_download() as download:
                            page.locator("#export").click()
                        expect(page.locator("#dashboard-overrides")).to_have_text("10")
                        blog_export=json.loads(pathlib.Path(download.value.path()).read_text(encoding="utf-8"))
                        lang,slug=selected.split(":",1)
                        self.assertEqual(blog_export["editorial"]["blogEditorial"][lang][slug]["title"],"Article de qualification")
                        self.assertEqual(len(blog_export["editorial"]["blogEditorial"][lang][slug]["sections"])*2,sections.count())
                        for engine,value in sector_export["editorial"].items():
                            self.assertEqual(blog_export["editorial"][engine],value)
                        page.locator("#type-heroDesktop").fill("40")
                        page.select_option("#spacing-preset","compact")
                        page.locator("#home-services-up").click()
                        page.locator("#navigation-offres-up").click()
                        page.locator("#expertises-technology-up").click()
                        page.locator("#secteurs-business-up").click()
                        page.locator("#preview").click()
                        expect(page.locator("#preview-link")).to_be_visible(timeout=30000)
                        with context.expect_page() as event:
                            page.locator("#preview-link").click()
                        preview=event.value
                        preview.wait_for_load_state()
                        self.assertEqual(preview.locator("h1").count(),1)
                        self.assertEqual(preview.locator('meta[name="robots"]').get_attribute("content"),"noindex,nofollow")
                        self.assertEqual(preview.locator("html").evaluate("(element) => getComputedStyle(element).getPropertyValue('--dsig-theme-night').trim().toUpperCase()"),"#101F36")
                        self.assertTrue(preview.locator("html").evaluate("(element) => element.scrollWidth <= element.clientWidth + 1"))
                        self.assertEqual(preview.goto(base+"/en.html").status,200)
                        ids=preview.locator("main > section[id]").evaluate_all("(elements) => elements.map(e => e.id)")
                        self.assertEqual(ids,["accueil","services","offres","technologies","references","secteurs","approche","apropos","carriere","contact"])
                        self.assertEqual(preview.locator("#links > a").first.get_attribute("href"),"/offers.html")
                        self.assertEqual(preview.locator("#links > details.corporate-mega:not(.public-sector-mega) .corporate-mega-panel > div > a").first.get_attribute("href"),"#services")
                        self.assertEqual(preview.locator("#links > details.public-sector-mega .corporate-mega-panel > div > a").first.get_attribute("href"),"/sectors-commerce-distribution.html")
                        css_url=preview.locator('link[rel="stylesheet"]').first.get_attribute("href")
                        css=context.request.get(base+css_url).text()
                        self.assertIn("clamp(26px,2.8vw,40px)",css)
                        self.assertIn("padding-block:clamp(24px,5vw,40px)",css)
                        context.close()
                    browser.close()
            finally:
                proc.terminate()
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired: proc.kill();proc.wait()
                proc.stdout.close()
if __name__=="__main__":
    unittest.main()
