"""Run from backend with the frontend running. Uses synthetic PDFs and the real API in-process."""
import os
import pymupdf
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
from app.main import app


def pdf(name, email, city):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((50,70), f"Sara Ali\nEmail: {email}\nCity: {city}")
        return dict(name=name, mimeType="application/pdf", buffer=doc.tobytes())


def run():
    client = TestClient(app)
    def api(route):
        req = route.request
        response = client.request(req.method, req.url, headers=req.headers, content=req.post_data_buffer)
        route.fulfill(status=response.status_code, body=response.content, headers=dict(response.headers))

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width":390,"height":840})
        page.on("pageerror", lambda error: print(error))
        page.route("**/api/**", api)
        page.set_default_timeout(10000)
        page.goto(os.environ.get("FILLO_TEST_WEB", "http://127.0.0.1:3000"),timeout=60000)
        page.wait_for_load_state("networkidle")
        page.locator("input[type=file]").set_input_files([
            pdf("first.pdf","first@example.org","Cairo"),
            pdf("second.pdf","second@example.org","Cairo"),
            dict(name="empty.pdf",mimeType="application/pdf",buffer=b"")])
        def click(name):
            page.get_by_role("button",name=name,exact=True).click()
        email = page.locator("#field-email")
        expect(email).to_have_value("")
        expect(page.locator("p[role=alert]")).to_contain_text("empty.pdf")
        expect(page.get_by_role("button",name="Looks right")).to_be_disabled()
        page.get_by_role("button",name="second@example.org").click()
        expect(email).to_have_value("second@example.org")
        click("Save selected fields for next time")
        page.get_by_role("checkbox",name="email",exact=True).check()
        password = "test only passphrase"
        page.get_by_placeholder("New passphrase").fill(password)
        page.get_by_placeholder("Repeat passphrase").fill(password)
        click("Encrypt and save")
        expect(page.get_by_text("Profile saved in this browser.")).to_be_visible()
        assert "example.org" not in page.evaluate("localStorage.getItem('fillo.profile.v1')")
        page.get_by_role("button",name="Looks right").click()
        click("Edit profile")
        expect(email).to_have_value("second@example.org")
        page.reload()
        page.get_by_placeholder("Profile passphrase").fill("wrong")
        click("Unlock")
        expect(page.get_by_text("Could not unlock",exact=False)).to_be_visible()
        page.get_by_placeholder("Profile passphrase").fill(password)
        click("Unlock")
        expect(email).to_have_value("second@example.org")
        expect(page.locator("#field-city")).to_have_value("")
        page.locator("#field-city").fill("Alexandria")
        page.locator("input[type=file]").set_input_files(pdf("new.pdf","new@example.org","Cairo"))
        expect(page.get_by_role("button",name="Looks right")).to_be_disabled()
        page.get_by_role("button",name="Alexandria").click()
        page.get_by_role("button",name="new@example.org").click()
        expect(page.get_by_role("button",name="Looks right")).to_be_enabled()
        page.once("dialog",lambda d:d.accept())
        click("Delete saved profile")
        expect(page.get_by_text("Choose one or more documents")).to_be_visible()
        assert page.evaluate("localStorage.getItem('fillo.profile.v1')") is None
        browser.close()
        print("Profile browser test passed")


if __name__ == "__main__":
    run()
