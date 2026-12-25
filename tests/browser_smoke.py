"""Run with Playwright and system Chromium against the built local application."""

from playwright.sync_api import sync_playwright

with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path="/usr/bin/chromium")
    for width in (390, 1280):
        page = browser.new_page(viewport={"width": width, "height": 900})
        page.set_default_timeout(3500)
        page.goto("http://127.0.0.1:8011/#lab")
        for case, expected in [
            ("Independent support", "Ready for analysis"),
            ("Missing evidence", "Defer"),
            ("Conflicting reports", "Review conflict"),
        ]:
            page.get_by_role("button", name=case).click()
            page.get_by_role("button", name="Run simulation").click()
            page.get_by_text(expected, exact=True).wait_for()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            print(width, expected)
        page.close()
    browser.close()
