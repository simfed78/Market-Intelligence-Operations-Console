"""Capture the actual app using synthetic UI acceptance fixtures, never live data."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT=Path("artifacts/studio-layout")
OUT.mkdir(parents=True,exist_ok=True)

def main():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        for label,width,height in (("desktop",1440,1000),("iphone",390,844)):
            page=browser.new_page(viewport={"width":width,"height":height},device_scale_factor=1)
            page.goto("http://127.0.0.1:8502",wait_until="domcontentloaded")
            surface=page.locator(".td-market-surface")
            surface.wait_for(state="visible",timeout=45000)
            page.locator(".td-priority").last.wait_for(state="visible")
            page.screenshot(path=str(OUT/f"{label}.png"),full_page=True)
            metrics=page.evaluate("""() => {
              const surface=document.querySelector('.td-market-surface');
              const lead=document.querySelector('.td-market-lead').getBoundingClientRect();
              const chart=document.querySelector('.td-market-chart').getBoundingClientRect();
              const notes=document.querySelector('.st-key-td_methodology details');
              return {viewport:innerWidth, width:document.documentElement.scrollWidth,
                columns:getComputedStyle(surface).gridTemplateColumns, leadX:lead.x,leadY:lead.y,
                chartX:chart.x,chartY:chart.y,notesCollapsed:notes&&!notes.open,
                scoreBars:document.querySelectorAll('.td-score-row').length,
                priorityCards:document.querySelectorAll('.td-priority').length,
                font:getComputedStyle(surface).fontFamily,
                navY:document.querySelector('.st-key-ops_section [role="radiogroup"]').getBoundingClientRect().top,
                headerBottom:document.querySelector('[data-testid="stHeader"]')?.getBoundingClientRect().bottom || 0};
            }""")
            print(label, metrics, flush=True)
            assert metrics["notesCollapsed"] and metrics["scoreBars"]>0
            assert metrics["priorityCards"]==3
            assert "system-ui" in metrics["font"], metrics
            assert metrics["navY"] >= metrics["headerBottom"] - 2, metrics
            for section in ("Mercati","SPX intraday","Portafogli","Ricerca"):
                assert page.get_by_text(section,exact=True).first.is_visible(), section
            if label=="iphone":
                assert metrics["chartY"]>metrics["leadY"]
                assert metrics["width"]<=width+10
            else:
                assert metrics["chartX"]>metrics["leadX"]
            page.close()
        browser.close()

if __name__=="__main__":
    main()
