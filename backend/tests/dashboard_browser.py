"""Browser regression for local documents, skill coverage and application history."""
import os
from playwright.sync_api import sync_playwright, expect
from tests.profile_browser import pdf


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(10000)
        requests = []
        page.on("request", lambda r: requests.append(r.url) if r.url.endswith("/api/extract") else None)
        page.on("pageerror", lambda e: print(e))
        page.on("dialog", lambda d: d.accept())
        def click(name):
            page.get_by_role("button", name=name, exact=True).click()
        def count(label, value):
            expect(page.get_by_text(label, exact=True).locator("..").locator("strong")).to_have_text(str(value))
        def resize(width):
            page.set_viewport_size({"width": width, "height": 850})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        def shot(name):
            if os.getenv("FILLO_SHOTS"):
                page.screenshot(path=os.environ["FILLO_SHOTS"]+"/"+name+".png")
        page.goto(os.environ.get("FILLO_TEST_WEB","http://127.0.0.1:3000"), wait_until="networkidle", timeout=60000)
        shot("home")
        resize(375)
        shot("phone")
        data = pdf("CV.pdf","sara@example.org","Cairo\nSkills: Python, SQL")
        page.locator("input[type=file]").set_input_files(data)
        page.get_by_label("Keep CV.pdf").check()
        password = "only-test-phrase"
        page.get_by_placeholder("Create library passphrase").fill(password)
        page.get_by_placeholder("Confirm library passphrase").fill(password)
        click("Save documents")
        expect(page.get_by_text("Saved in this browser.")).to_be_visible()
        page.reload(wait_until="networkidle")
        field = page.get_by_placeholder("Library passphrase",exact=True)
        field.fill("wrong-passphrase")
        click("Unlock documents")
        expect(page.get_by_text("Unable to unlock")).to_be_visible()
        field.fill(password)
        click("Unlock documents")
        with page.expect_download() as download:
            click("Download")
        assert download.value.path().read_bytes() == data["buffer"]
        click("CVs")
        click("View")
        expect(page.locator("iframe[title='CV.pdf']")).to_be_visible()
        click("Close preview")
        click("Certificates")
        page.locator("input[type=file]").set_input_files(pdf("award.pdf","test@example.org","Giza"))
        page.get_by_label("Keep award.pdf").check()
        click("Save documents")
        expect(page.get_by_text("Saved in this browser.")).to_be_visible()
        page.reload(wait_until="networkidle")
        click("Certificates")
        field.fill(password)
        click("Unlock documents")
        click("View")
        expect(page.locator("iframe[title='award.pdf']")).to_be_visible()
        click("Documents")
        expect(page.get_by_role("button",name="View",exact=True)).to_have_count(2)
        click("CVs")
        click("Use document")
        expect(page.locator("#field-email")).to_have_value("sara@example.org")
        assert len(requests) == 1
        resize(375)
        page.get_by_role("button", name="Looks right").click()
        def stub(path, data):
            page.route("**/api/"+path,lambda r:r.fulfill(json=data,headers={"access-control-allow-origin":"*"}))
        stub("analyze", {"plan":[dict(field_id="d:0",label="Email",key="email",match=1,type="email",status="auto",value="sara@example.org",certainty=.9,reason="Fixture")],"fields":[],"ai":{}})
        stub("fill", {"results":[dict(field_id="d:0",result="filled",label="Email")],"submitted":False,"screenshot":""})
        for i, kind in enumerate(["Job","Internship"]):
            click(kind)
            skills = page.get_by_placeholder("Paste skills")
            page.route("**/listing",lambda r:r.fulfill(json={"title":"Test listing","skills":["Python","Java"]}))
            page.get_by_placeholder("https://company.com/careers/...").fill("https://example.org/job")
            click("Get skills & match")
            expect(skills).to_have_value("Python, Java")
            expect(page.get_by_text("50%",exact=True)).to_be_visible()
            skills.fill("Java")
            expect(page.get_by_text("0%",exact=True)).to_be_visible()
            skills.fill("Python، SQL, Excel, sql, Java")
            expect(page.get_by_text("50%",exact=True)).to_be_visible()
            resize(375)
            resize(1280)
            shot("match")
            page.get_by_placeholder("https://example.com/apply").fill("https://example.org/form")
            page.get_by_label("Save this form link").check()
            page.get_by_role("button",name="Analyze form").click()
            page.get_by_role("button",name="Fill approved fields").click()
            count("Forms filled",i+1)
            count("CVs used",1)
            label = kind+"s applied"
            count(label,0)
            click("I submitted this application")
            count(label,1)
            click("Applied · Undo")
            count(label,0)
            click("I submitted this application")
            click("Fill another form")
        page.reload(wait_until="networkidle")
        count("Jobs applied",1)
        count("Internships applied",1)
        click("Forms")
        expect(page.get_by_role("link",name="Open form").first).to_have_attribute("href","https://example.org/form")
        click("Clear activity")
        count("Forms filled",0)
        click("Documents")
        click("Erase saved library")
        expect(field).to_have_count(0)
        browser.close()
        print("Dashboard browser checks passed")


if __name__ == "__main__":
    run()
