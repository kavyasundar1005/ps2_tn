"""Isolated, disposable Playwright inspection worker."""
import base64
import os
from fastapi import FastAPI
from pydantic import BaseModel
from playwright.sync_api import sync_playwright

app = FastAPI(title="Isolated Playwright Worker")


class InspectRequest(BaseModel):
    url: str
    timeout_seconds: int = 15
    max_redirects: int = 5
    max_body_mb: int = 5


@app.get("/health")
def health():
    return {
        "status": "ok",
        "isolated": True,
        "egress_proxy_enforced": os.environ.get("EGRESS_PROXY_ENFORCED") == "true",
    }


@app.post("/inspect")
def inspect_url(req: InspectRequest):
    redirects = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-quic", "--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            accept_downloads=False,
            ignore_https_errors=False,
        )
        try:
            page = context.new_page()
            page.on("response", lambda r: redirects.append(r.url) if 300 <= r.status < 400 else None)
            resp = page.goto(req.url, timeout=req.timeout_seconds * 1000, wait_until="domcontentloaded")
            screenshot_bytes = page.screenshot(full_page=False)
            visible_text = page.inner_text("body")[:4000]
            title = page.title()
            forms = page.eval_on_selector_all("form", "els => els.map(e => ({action: e.action, method: e.method}))")
            login_fields = page.eval_on_selector_all("input[type='password']", "els => els.map(e => e.name || e.id || 'password')")
            return {
                "final_url": page.url,
                "http_status": resp.status if resp else None,
                "page_title": title,
                "redirect_chain": redirects[: req.max_redirects],
                "visible_text": visible_text,
                "detected_forms": forms,
                "login_fields": login_fields,
                "screenshot_base64": base64.b64encode(screenshot_bytes).decode("ascii"),
            }
        finally:
            context.close()
            browser.close()
