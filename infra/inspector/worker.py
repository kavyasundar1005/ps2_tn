
"""Isolated, disposable Playwright inspection worker."""

import base64
import os
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from playwright.sync_api import sync_playwright

app = FastAPI(title="Isolated Playwright Worker")


class InspectRequest(BaseModel):
    url: str
    timeout_seconds: int = Field(default=15, ge=1, le=30)
    max_redirects: int = Field(default=5, ge=0, le=10)
    max_body_mb: int = Field(default=5, ge=1, le=10)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "isolated": True,
        "egress_proxy_enforced": os.environ.get(
    "EGRESS_PROXY_ENFORCED"
    ) == "true",
    }


def validate_url(url):
    parsed = urlparse(url)

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid website URL. Use HTTP or HTTPS."
        )

    if parsed.port and parsed.port not in (80, 443):
        raise HTTPException(
            status_code=400,
            detail="Only ports 80 and 443 are allowed."
        )


@app.post("/inspect")
def inspect_url(req: InspectRequest):
    validate_url(req.url)

    redirects = []
    redirect_count = {"count": 0}

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            proxy={"server": "http://egress-proxy:8888"},
            args=[
                "--disable-quic",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--proxy-bypass-list=<-loopback>",
            ],
        )

        context = browser.new_context(
            accept_downloads=False,
            ignore_https_errors=False,
            service_workers="block",
        )

        try:
            page = context.new_page()

            # Close unexpected pop-up pages.
            context.on(
                "page",
                lambda popup: popup.close()
            )

            def control_navigation(route):
                request = route.request

                if (
                    request.is_navigation_request()
                    and request.frame == page.main_frame
                    and request.redirected_from is not None
                ):
                    redirect_count["count"] += 1

                    if redirect_count["count"] > req.max_redirects:
                        route.abort()
                        return

                    redirects.append(request.url)

                route.continue_()

            page.route("**/*", control_navigation)

            response = page.goto(
                req.url,
                timeout=req.timeout_seconds * 1000,
                wait_until="domcontentloaded",
            )

            screenshot_bytes = page.screenshot(
                full_page=False,
                timeout=5000,
            )

            try:
                visible_text = page.locator("body").inner_text(
                    timeout=3000
                )[:4000]
            except Exception:
                visible_text = ""

            title = page.title()

            forms = page.eval_on_selector_all(
                "form",
                """els => els.map(e => ({
                    action: e.action,
                    method: e.method
                }))"""
            )

            login_fields = page.eval_on_selector_all(
                "input[type='password']",
                """els => els.map(e =>
                    e.name || e.id || 'password'
                )"""
            )

            return {
                "final_url": page.url,
                "http_status": response.status if response else None,
                "page_title": title,
                "redirect_chain": redirects,
                "visible_text": visible_text,
                "detected_forms": forms,
                "login_fields": login_fields,
                "screenshot_base64": base64.b64encode(
                    screenshot_bytes
                ).decode("ascii"),
            }

        finally:
            context.close()
            browser.close()
