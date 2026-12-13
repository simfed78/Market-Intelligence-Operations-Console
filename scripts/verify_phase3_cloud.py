"""Post-merge public Streamlit Cloud verification; uses no account data."""
from __future__ import annotations

import ast
import os
from urllib.request import urlopen
from pathlib import Path
import time

from playwright.sync_api import sync_playwright

URL = os.getenv(
    "PHASE3_PUBLIC_URL",
    "https://market-intelligence-operations-console-7ejfn7tyabjcktlo7kdy22.streamlit.app",
)
def expected_release():
    """Read the actual checked-out app marker without importing Streamlit."""
    path = Path(__file__).resolve().parents[1] / "app" / "intelligence_dashboard.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "APP_RELEASE" for t in node.targets):
            value = ast.literal_eval(node.value)
            if isinstance(value, str) and value:
                return value
    raise ValueError("APP_RELEASE missing from checked-out app")


RELEASE = expected_release()
NAVIGATION = ("Mercati", "SPX intraday", "Portafogli", "Ricerca")
OUT = Path(os.getenv("PHASE3_SCREENSHOT_DIR", "artifacts/phase3-cloud"))
OUT.mkdir(parents=True, exist_ok=True)


def find_app_frame(page, timeout_seconds=30):
    """Cloud may serve the app inside a frame. Check each without assuming its URL."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        for frame in page.frames:
            try:
                marker = frame.get_by_text(RELEASE, exact=False)
                if marker.count() and marker.first.is_visible():
                    return frame
            except Exception:
                # A Cloud wake-up/navigation may detach a frame.
                continue
        page.wait_for_timeout(500)
    raise AssertionError("Expected release marker not visible in any frame")


def verify(page, label):
    last_error = None
    events = []
    page.on("console", lambda msg: events.append("console " + msg.type + ": " + msg.text[:250]))
    page.on("pageerror", lambda exc: events.append("pageerror " + str(exc)[:350]))
    page.on("requestfailed", lambda req: events.append("failed request " + req.url[:190]))
    page.on("websocket", lambda ws: events.append("websocket " + ws.url[:180]))
    try:
        with urlopen(URL.rstrip("/") + "/_stcore/health", timeout=15) as response:
            print(f"{label} remote health: {response.status} {response.read(250)!r}", flush=True)
    except Exception as exc:
        print(f"{label} remote health unavailable: {type(exc).__name__}: {exc}", flush=True)
    # First production rebuild or wake-up may take longer than a normal page load.
    for attempt in range(3):
        try:
            page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
            app = find_app_frame(page)
            for section in NAVIGATION:
                app.get_by_text(section, exact=True).first.wait_for(state="visible", timeout=25_000)
            app.get_by_text("Contesto di mercato", exact=True).first.wait_for(
                state="visible", timeout=25_000)
            app.get_by_text("Opportunità da monitorare", exact=True).first.wait_for(
                state="visible", timeout=25_000)
            break
        except Exception as exc:
            last_error = exc
            print(f"{label} attempt {attempt + 1}: {type(exc).__name__}: {exc}", flush=True)
            try:
                title = page.title()
                body = page.locator("body").inner_text(timeout=5_000)
                print(f"{label} diagnostic: title={title!r}; body={body[:1000]!r}; "
                      f"frames={[frame.url.split('?')[0] for frame in page.frames]!r}; "
                      f"events={events[-20:]!r}", flush=True)
                page.screenshot(path=str(OUT / f"{label}-failure-{attempt+1}.png"), full_page=True)
            except Exception as diagnostic_exc:
                print(f"{label} diagnostic unavailable: {type(diagnostic_exc).__name__}", flush=True)
            if attempt == 2:
                raise AssertionError(f"{label}: release marker or decision cockpit not verified") from last_error
            time.sleep(10)
    page.screenshot(path=str(OUT / f"{label}.png"), full_page=True)
    metrics = app.evaluate(
        "() => ({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})"
    )
    print(f"{label}: release and cockpit verified; viewport {metrics}", flush=True)
    if label == "mobile" and metrics["scrollWidth"] > metrics["innerWidth"] + 80:
        raise AssertionError("Mobile layout has excessive horizontal overflow")


def main():
    with sync_playwright() as browser_tool:
        browser = browser_tool.chromium.launch(headless=True)
        desktop = browser.new_page(viewport={"width": 1400, "height": 900})
        verify(desktop, "desktop")
        mobile = browser.new_page(viewport={"width": 390, "height": 844},
                                  device_scale_factor=3, is_mobile=True, has_touch=True)
        verify(mobile, "mobile")
        browser.close()


if __name__ == "__main__":
    main()
