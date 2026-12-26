"""Optional browser test; requires Playwright and Chromium. Run server first."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

base=os.getenv("RELAY_BASE_URL","http://127.0.0.1:8000")
screens=Path(os.getenv("RELAY_SCREENSHOTS","docs"))
screens.mkdir(exist_ok=True)
with sync_playwright() as p:
    executable=os.getenv("CHROMIUM_PATH")
    browser=p.chromium.launch(executable_path=executable or None,headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
    errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.goto(base)
    page.get_by_role("heading",name="From intention to execution.").wait_for()
    page.screenshot(path=str(screens/"workspace.png"),full_page=True)
    page.get_by_role("button",name="Incident recovery").click()
    page.get_by_role("button",name="Run task").click()
    page.get_by_role("heading",name="Approval required").wait_for(timeout=10000)
    assert page.locator("#retries").inner_text()=="1"
    assert page.locator("#progress").inner_text()=="3/4"
    page.screenshot(path=str(screens/"approval.png"),full_page=True)
    page.get_by_role("button",name="Approve & continue").click()
    page.wait_for_function("document.querySelector('#status').textContent === 'completed'")
    assert page.locator("#progress").inner_text()=="4/4"
    assert "Gateway incident briefing" in page.locator("#report").inner_text()
    with page.expect_download() as d:
        page.get_by_role("link",name="Download Markdown").click()
    assert "Gateway incident briefing" in Path(d.value.path()).read_text()
    page.screenshot(path=str(screens/"completed.png"),full_page=True)
    page.get_by_role("button",name="New task",exact=True).click()
    page.get_by_role("button",name="Support operations").click()
    page.get_by_role("button",name="Run task").click()
    page.get_by_role("heading",name="Approval required").wait_for(timeout=10000)
    page.get_by_role("button",name="Reject").click()
    page.wait_for_function("document.querySelector('#status').textContent === 'rejected'")
    assert page.locator("#artifact").is_hidden()
    page.set_viewport_size({"width":390,"height":844})
    page.get_by_role("button",name="New task",exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.screenshot(path=str(screens/"mobile.png"),full_page=True)
    assert not errors,errors
    browser.close()
print("Browser smoke passed: incident retry, approval, download, rejection, mobile overflow check.")
