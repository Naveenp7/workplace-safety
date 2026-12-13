from pathlib import Path
from playwright.sync_api import sync_playwright
import capture as C
here = Path(__file__).parent
MARKS = {
 "m_folder": [("#f_setup", 1, "First time only: double-click setup.bat", "right")],
 "m_smartscreen": [("#ss_more", 1, "Click More info", "bottom"), ("#ss_run", 2, "Click Run anyway", "top")],
 "m_setup": [("#setup_done", 1, "Wait until you see this", "right")],
 "m_desktop": [("#d_start", 1, "Start", "bottom"), ("#d_stop", 2, "Stop", "bottom")],
 "m_running": [],
 "m_firewall": [("#fw_private", 1, "Keep ticked", "right"), ("#fw_allow", 2, "Click Allow access", "left")],
 "m_stop": [],
 "m_phone_warn": [("#pw_adv", 1, "Tap Advanced", "right"), ("#pw_proceed", 2, "Tap Proceed", "bottom")],
 "m_ipwebcam": [("#ip_start", 1, "Tap Start server", "top"), ("#ip_addr", 2, "Type this address", "top")],
}
EXTRA = {"m_folder": 360, "m_setup": 300, "m_firewall": 160}
with sync_playwright() as p:
    br = p.chromium.launch(channel="msedge")
    pg = br.new_page(viewport={"width": 1250, "height": 1000}, device_scale_factor=2)
    pg.add_init_script(C.MARK_JS)
    pg.goto((here / "mocks.html").as_uri()); pg.wait_for_timeout(800)
    for sid, marks in MARKS.items():
        el = pg.locator("#" + sid)
        el.scroll_into_view_if_needed(); pg.wait_for_timeout(150)
        for sel, n, label, side in marks:
            C.mark(pg, pg.locator(sel), n, label, side, scroll=False)
        bb = el.bounding_box(); pad = 24
        pg.screenshot(path=str(here / "img" / f"{sid}.jpg"), type="jpeg", quality=88,
                      clip={"x": max(0, bb["x"] - pad), "y": max(0, bb["y"] - pad), "width": bb["width"] + 2 * pad + EXTRA.get(sid, 0), "height": bb["height"] + 2 * pad})
        pg.evaluate("window.__clear()")
        print("saved", sid)
    br.close()
