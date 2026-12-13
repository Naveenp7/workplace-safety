"""Render guide.html to SafetyAI_Setup_and_User_Guide.pdf (repo root) with Microsoft Edge via Playwright.

    python docs/user-guide/build_pdf.py
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "SafetyAI_Setup_and_User_Guide.pdf"

FOOTER = ('<div style="width:100%;font-family:Segoe UI,Arial;font-size:7.5px;color:#64748b;padding:0 16mm;'
          'display:flex;align-items:center;gap:8px">'
          '<span style="display:inline-block;width:14px;height:3px;border-radius:2px;background:#facc15"></span>'
          '<span style="font-weight:700;color:#0f172a">SafetyAI</span><span>Setup and User Guide</span>'
          '<span style="margin-left:auto;font-weight:700;color:#0f172a"><span class="pageNumber"></span></span>'
          '<span>/ <span class="totalPages"></span></span></div>')


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page()
        page.goto((HERE / "guide.html").as_uri(), wait_until="networkidle")
        page.pdf(path=str(OUT), format="A4", print_background=True, display_header_footer=True,
                 header_template="<span></span>", footer_template=FOOTER,
                 margin={"top": "14mm", "bottom": "16mm", "left": "0", "right": "0"}, prefer_css_page_size=True)
        browser.close()
    print(f"Wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
