"""Capture annotated screenshots of the SafetyAI dashboard for the user guide (demo backend on :8000)."""
import json
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

B = "http://localhost:8000"
OUT = Path(__file__).parent / "img"
OUT.mkdir(exist_ok=True)
ONLY = set(sys.argv[1:])

MARK_JS = r"""
window.__mark = (x, y, w, h, n, label, side) => {
  const c = '#e11d48', pad = 6;
  const mk = (st, parent) => { const d = document.createElement('div'); d.className = '__m';
    Object.assign(d.style, {position: 'fixed', zIndex: 2147483647, pointerEvents: 'none'}, st); (parent || document.body).appendChild(d); return d; };
  mk({left: (x - pad) + 'px', top: (y - pad) + 'px', width: (w + 2 * pad) + 'px', height: (h + 2 * pad) + 'px',
      border: `3px solid ${c}`, borderRadius: '10px', boxShadow: '0 0 0 5px rgba(225,29,72,.16)'});
  const g = mk({display: 'flex', alignItems: 'center', gap: '0', filter: 'drop-shadow(0 3px 6px rgba(0,0,0,.35))'});
  const b = mk({position: 'relative', width: '32px', height: '32px', flex: '0 0 32px', borderRadius: '50%', background: c, color: '#fff',
      font: '800 17px/28px Inter, Arial', textAlign: 'center', border: '2px solid #fff', boxSizing: 'border-box', zIndex: 2}, g);
  b.textContent = n;
  if (label) {
    const l = mk({position: 'relative', background: c, color: '#fff', font: '700 15px/1.2 Inter, Arial', padding: '6px 12px 6px 14px',
        marginLeft: '-8px', borderRadius: '0 8px 8px 0', maxWidth: '300px', whiteSpace: 'nowrap'}, g);
    l.textContent = label;
  }
  const r = g.getBoundingClientRect(), W = innerWidth, H = innerHeight, gap = 12;
  let gx, gy;
  if (side === 'left') { gx = x - pad - r.width - gap; gy = y + h / 2 - r.height / 2; }
  else if (side === 'top') { gx = x - pad; gy = y - pad - r.height - gap; }
  else if (side === 'bottom') { gx = x - pad; gy = y + h + pad + gap; }
  else if (side === 'inner') { gx = x + 10; gy = y + 10; }
  else if (side === 'inner-bottom') { gx = x + 10; gy = y + h - r.height - 10; }
  else if (side === 'inner-right') { gx = x + w - r.width - 10; gy = y + h / 2 - r.height / 2; }
  else if (side === 'corner') { gx = x - pad - 14; gy = y - pad - 16; }
  else { gx = x + w + pad + gap; gy = y + h / 2 - r.height / 2; }
  g.style.left = Math.min(Math.max(4, gx), W - r.width - 4) + 'px';
  g.style.top = Math.min(Math.max(4, gy), H - r.height - 4) + 'px';
};
window.__clear = () => document.querySelectorAll('.__m').forEach(e => e.remove());
const st = document.createElement('style');
st.textContent = 'div[class~="z-[60]"]{display:none!important} *{caret-color:transparent!important}';
document.addEventListener('DOMContentLoaded', () => document.head.appendChild(st));
"""


def api(path, token, body=None, method=None):
    req = urllib.request.Request(B + "/api" + path, method=method or ("POST" if body is not None else "GET"),
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or b"null")


def login_token():
    req = urllib.request.Request(B + "/api/auth/login", data=json.dumps({"username": "admin", "password": "admin123"}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())["access_token"]


def box(loc, scroll=True):
    loc = loc.first
    if scroll:
        loc.scroll_into_view_if_needed()
    return loc.bounding_box()


def mark(pg, loc, n, label=None, side="right", b=None, scroll=True):
    b = b or box(loc, scroll)
    pg.evaluate("a => window.__mark(...a)", [b["x"], b["y"], b["width"], b["height"], n, label, side])


def shot(pg, name, clip=None, el=None):
    if ONLY and name not in ONLY:
        pg.evaluate("window.__clear()")
        return
    kw = {"type": "jpeg", "quality": 86}
    if el is not None:
        bb = el.bounding_box()
        pad = 18
        clip = {"x": max(0, bb["x"] - pad), "y": max(0, bb["y"] - pad), "width": bb["width"] + 2 * pad, "height": bb["height"] + 2 * pad}
    if clip:
        kw["clip"] = clip
    pg.screenshot(path=str(OUT / f"{name}.jpg"), **kw)
    pg.evaluate("window.__clear()")
    print("saved", name)


def go(pg, path, wait=2200):
    pg.goto(B + path)
    pg.wait_for_timeout(wait)


def main():
    token = login_token()
    # sample data so the pages are not empty
    if not any(w["name"] == "Ravi Kumar" for w in api("/workers", token)):
        import urllib.parse
        req = urllib.request.Request(B + "/api/workers", data=urllib.parse.urlencode(
            {"name": "Ravi Kumar", "employee_code": "EMP-104", "department": "Scaffolding crew"}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/x-www-form-urlencoded"})
        urllib.request.urlopen(req).read()
    if not any(u["username"] == "anil" for u in api("/users", token)):
        api("/users", token, {"username": "anil", "full_name": "Anil Thomas", "role": "supervisor", "password": "Site-2026!"})
    cams = api("/cameras", token)
    cam_id = cams[0]["id"]
    ingest = api(f"/cameras/{cam_id}/ingest-token", token, {})["token"]

    with sync_playwright() as p:
        br = p.chromium.launch(channel="msedge")
        ctx = br.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
        ctx.add_init_script(MARK_JS)
        ctx.add_init_script("localStorage.setItem('safetyai.theme','light')")
        pg = ctx.new_page()

        # ---- login
        go(pg, "/login", 1500)
        mark(pg, pg.locator("input").nth(0), 1, "Type your username", "right")
        mark(pg, pg.locator("input[type=password]"), 2, "Type your password", "right")
        mark(pg, pg.get_by_role("button", name="Sign in"), 3, "Click Sign in", "right")
        shot(pg, "01_login", clip={"x": 260, "y": 220, "width": 1180, "height": 460})
        pg.locator("input").nth(0).fill("admin")
        pg.locator("input[type=password]").fill("admin123")
        pg.get_by_role("button", name="Sign in").click()
        pg.wait_for_timeout(3000)

        # ---- dashboard
        go(pg, "/", 3500)
        kw = {"scroll": False}
        mark(pg, pg.locator("aside nav"), 1, "Menu", "inner-bottom", **kw)
        mark(pg, pg.locator("main .grid").first, 2, "Today's numbers", "top", **kw)
        mark(pg, pg.get_by_role("heading", name="Live cameras").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 3, "Live camera", "inner-bottom", **kw)
        mark(pg, pg.get_by_role("heading", name="Recent safety events").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 4, "Latest safety problems", "inner-bottom", **kw)
        mark(pg, pg.get_by_role("button", name="Alerts"), 5, "Alerts", "left", **kw)
        mark(pg, pg.get_by_role("radiogroup", name="Colour theme"), 6, "Light / Dark", "right", **kw)
        shot(pg, "02_dashboard")

        # ---- user menu + change password
        pg.get_by_role("button", name="Administrator").click()
        pg.wait_for_timeout(500)
        mark(pg, pg.get_by_role("button", name="Administrator"), 1, None)
        mark(pg, pg.get_by_text("Change password"), 2, "Change your password", "left")
        mark(pg, pg.get_by_text("Sign out"), 3, "Sign out", "left")
        shot(pg, "03_user_menu", clip={"x": 940, "y": 0, "width": 500, "height": 330})
        pg.get_by_text("Change password").click()
        pg.wait_for_timeout(600)
        dlg = pg.locator("[role=dialog]").last
        shot(pg, "04_change_password", el=dlg)
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(400)

        # ---- alerts bell
        pg.get_by_role("button", name="Alerts").click()
        pg.wait_for_timeout(700)
        shot(pg, "05_alerts_menu", clip={"x": 700, "y": 0, "width": 740, "height": 560})
        pg.keyboard.press("Escape")
        pg.mouse.click(700, 450)

        # ---- theme switch
        go(pg, "/", 2000)
        shot(pg, "06_theme_switch", el=pg.get_by_role("radiogroup", name="Colour theme"))

        # ---- cameras
        go(pg, "/cameras", 3000)
        mark(pg, pg.get_by_role("button", name="Add camera"), 1, "Add a new camera", "left")
        mark(pg, pg.get_by_role("button", name="Stop").first, 2, "Start / Stop camera", "bottom")
        mark(pg, pg.get_by_role("button", name="Connect phone").first, 3, "Phone camera QR code", "bottom")
        mark(pg, pg.get_by_role("button", name="Edit").first, 4, "Change settings", "right")
        shot(pg, "10_cameras", clip={"x": 390, "y": 0, "width": 1050, "height": 520})

        pg.get_by_role("button", name="Add camera").click()
        pg.wait_for_timeout(800)
        dlg = pg.locator("[role=dialog]").last
        mark(pg, dlg.get_by_text("Laptop / USB webcam"), 1, "1. Choose the camera type", "left")
        mark(pg, dlg.locator("input").first, 2, "2. Give it a name", "left")
        mark(pg, dlg.get_by_role("button", name="Test connection"), 3, "3. Test it", "top")
        mark(pg, dlg.get_by_role("button", name="Add & start"), 4, "4. Add & start", "top")
        shot(pg, "11_add_camera_webcam")
        dlg.get_by_text("Phone camera app").click()
        pg.wait_for_timeout(400)
        mark(pg, dlg.get_by_text("Phone camera app"), 1, None)
        mark(pg, dlg.locator("input").nth(2), 2, "Type the address the app shows", "inner-right")
        shot(pg, "12_add_camera_ipwebcam", el=dlg)
        dlg.get_by_text("Phone browser (no app)").click()
        pg.wait_for_timeout(400)
        mark(pg, dlg.get_by_text("Phone browser (no app)"), 1, None)
        shot(pg, "13_add_camera_browser", el=dlg)
        dlg.get_by_text("CCTV / IP camera (RTSP)").click()
        pg.wait_for_timeout(400)
        mark(pg, dlg.get_by_text("CCTV / IP camera (RTSP)"), 1, None)
        mark(pg, dlg.locator("input").nth(2), 2, "rtsp:// address of the CCTV", "inner-right")
        shot(pg, "14_add_camera_cctv", el=dlg)
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(500)

        pg.get_by_role("button", name="Connect phone").first.click()
        pg.wait_for_timeout(2000)
        dlg = pg.locator("[role=dialog]").last
        # START.bat runs the secure phone server; the demo does not, so hide its HTTP-only notice
        pg.evaluate("[...document.querySelectorAll('p')].filter(p => p.textContent.includes('plain HTTP')).forEach(p => p.remove())")
        mark(pg, dlg.locator("img[alt='QR code']"), 1, "Scan with the phone", "bottom")
        mark(pg, dlg.get_by_role("button", name="Copy link"), 2, "Or copy & send the link", "bottom")
        shot(pg, "15_connect_phone", el=dlg)
        pg.keyboard.press("Escape")

        # ---- phone page (mobile)
        mctx = br.new_context(viewport={"width": 390, "height": 760}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mctx.add_init_script(MARK_JS)
        mp = mctx.new_page()
        mp.goto(f"{B}/phone/{cam_id}?t={ingest}")
        mp.wait_for_timeout(2500)
        start = mp.get_by_role("button", name="Start streaming")
        if start.count():
            mark(mp, start, 1, "Tap to start", "top")
        shot(mp, "16_phone_page")
        mctx.close()

        # ---- zones
        go(pg, "/zones", 3500)
        mark(pg, pg.locator("main select").first, 1, "Pick the camera", "bottom")
        mark(pg, pg.get_by_role("button", name="New zone"), 2, "Draw a new zone", "left")
        mark(pg, pg.get_by_text("Zones on").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 3, "Saved zones (click to edit)", "left")
        shot(pg, "20_zones")

        pg.get_by_role("button", name="New zone").click()
        pg.wait_for_timeout(700)
        ed = pg.locator("main div.select-none").first
        eb = box(ed)
        for fx, fy in ((0.08, 0.62), (0.40, 0.58), (0.44, 0.95), (0.06, 0.97)):
            pg.mouse.click(eb["x"] + eb["width"] * fx, eb["y"] + eb["height"] * fy)
            pg.wait_for_timeout(250)
        form = pg.locator("main").get_by_text("New zone").locator("xpath=ancestor::div[contains(@class,'card')][1]")
        form.locator("input").first.fill("Unloading area")
        pg.wait_for_timeout(300)
        mark(pg, ed, 1, "Click 3+ corners on the picture", "inner", b={"x": eb["x"] + eb["width"] * 0.04, "y": eb["y"] + eb["height"] * 0.55, "width": eb["width"] * 0.42, "height": eb["height"] * 0.44})
        mark(pg, form.locator("input").first, 2, "Zone name", "corner")
        mark(pg, form.get_by_text("PPE required").first.locator("xpath=ancestor::div[1]"), 3, "What kind of zone", "corner")
        mark(pg, form.get_by_role("button", name="Save zone"), 4, "Save", "bottom")
        shot(pg, "21_zone_drawing")
        pg.get_by_role("button", name="Cancel").click()
        pg.wait_for_timeout(400)

        # ---- workers
        go(pg, "/workers", 2500)
        mark(pg, pg.get_by_role("button", name="Add worker"), 1, "Add a worker", "left")
        mark(pg, pg.get_by_role("button", name="Edit / add photos").first, 2, "Add face photos", "bottom")
        mark(pg, pg.get_by_role("button", name="From camera").first, 3, "Take face from a camera", "bottom")
        shot(pg, "30_workers", clip={"x": 390, "y": 0, "width": 1050, "height": 480})
        pg.get_by_role("button", name="Add worker").click()
        pg.wait_for_timeout(800)
        dlg = pg.locator("[role=dialog]").last
        mark(pg, dlg.locator("input").first, 1, "Full name", "inner-right")
        mark(pg, dlg.get_by_role("button", name="Upload"), 2, "Upload photos", "bottom")
        mark(pg, dlg.get_by_role("button", name="Use webcam"), 3, "or use webcam", "top")
        mark(pg, dlg.get_by_role("button", name="Save"), 4, "Save", "top")
        shot(pg, "31_add_worker", el=dlg)
        pg.keyboard.press("Escape")

        # ---- supervisors
        go(pg, "/supervisors", 2500)
        mark(pg, pg.get_by_role("button", name="Add supervisor").first, 1, "Add who gets alerts", "left")
        mark(pg, pg.get_by_role("button", name="Send test").first, 2, "Send a test alert", "bottom")
        mark(pg, pg.get_by_text("Delivery log").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 3, "Every alert sent", "left")
        shot(pg, "40_supervisors")
        pg.get_by_role("button", name="Add supervisor").first.click()
        pg.wait_for_timeout(800)
        dlg = pg.locator("[role=dialog]").last
        shot(pg, "41_add_supervisor_full", el=dlg)
        body = dlg.locator("div.overflow-y-auto").first
        dlg.get_by_text("WhatsApp", exact=True).click()
        pg.wait_for_timeout(400)
        mark(pg, dlg.locator("input").first, 1, "Name", "inner-right")
        chips = dlg.get_by_text("WhatsApp", exact=True).locator("xpath=ancestor::div[1]")
        mark(pg, chips, 2, "How to alert", "inner-right")
        wa = dlg.get_by_text("WhatsApp number").locator("xpath=following::input[1]")
        mark(pg, wa, 3, "Number with +91", "inner-right")
        key = dlg.get_by_text("CallMeBot API key").locator("xpath=following::input[1]")
        mark(pg, key, 4, "Key from CallMeBot", "inner-right")
        shot(pg, "42_add_supervisor_whatsapp", el=dlg)
        pg.keyboard.press("Escape")

        # ---- users
        go(pg, "/users", 2500)
        mark(pg, pg.get_by_role("button", name="Add user"), 1, "Add a login for someone", "left")
        shot(pg, "50_users", clip={"x": 390, "y": 0, "width": 1050, "height": 420})
        pg.get_by_role("button", name="Add user").click()
        pg.wait_for_timeout(800)
        dlg = pg.locator("[role=dialog]").last
        mark(pg, dlg.locator("input").first, 1, "Login name", "inner-right")
        mark(pg, dlg.get_by_text("Admin", exact=True).locator("xpath=ancestor::div[2]"), 2, "Choose the role", "corner")
        mark(pg, dlg.get_by_role("button", name="Save"), 3, "Save", "top")
        shot(pg, "51_add_user", el=dlg)
        pg.keyboard.press("Escape")

        # ---- settings
        go(pg, "/settings", 2500)
        mark(pg, pg.get_by_role("heading", name="Performance").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 1, "Speed vs. accuracy", "corner")
        mark(pg, pg.get_by_role("button", name="Save changes"), 2, "Save after changing", "left")
        shot(pg, "60_settings_top")
        pg.mouse.wheel(0, 650)
        pg.wait_for_timeout(600)
        mark(pg, pg.get_by_role("heading", name="PPE rules").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 1, "What PPE is required", "top")
        mark(pg, pg.get_by_role("heading", name="Other detections").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 2, "Falls, posture, faces", "top")
        shot(pg, "61_settings_rules")
        pg.mouse.wheel(0, 1600)
        pg.wait_for_timeout(600)
        mark(pg, pg.locator("main input").filter(has=pg.locator("xpath=self::*")).nth(0), 0, None) if False else None
        site = pg.get_by_text("Site name (shown in alerts)").locator("xpath=following::input[1]")
        mark(pg, site, 1, "Your site's name", "inner-right", scroll=False)
        mark(pg, pg.get_by_text("Pop-up alerts on the dashboard"), 2, "Pop-up alerts on/off", "right", scroll=False)
        shot(pg, "62_settings_bottom", el=pg.get_by_text("Notifications (free channels)").locator("xpath=ancestor::div[contains(@class,'card')][1]"))

        # ---- live
        go(pg, "/live", 3500)
        mark(pg, pg.get_by_role("button", name="Boxes").locator("xpath=.."), 1, "Show / hide drawings", "bottom")
        mark(pg, pg.get_by_role("button", name="Full screen").first, 2, "Full screen", "bottom")
        shot(pg, "70_live", clip={"x": 390, "y": 0, "width": 1050, "height": 560})

        # ---- events
        go(pg, "/events", 3000)
        mark(pg, pg.locator("main input").first.locator("xpath=ancestor::div[contains(@class,'card')][1]"), 1, "Search and filter", "bottom")
        mark(pg, pg.locator("main tbody tr").first, 2, "Click an event to open it", "bottom")
        mark(pg, pg.get_by_role("button", name="Export CSV").first, 3, "Download to Excel", "left")
        shot(pg, "80_events")
        pg.locator("main tbody tr").first.locator("td").nth(1).click()
        pg.wait_for_timeout(1500)
        drawer = pg.locator("[role=dialog]").last
        mark(pg, drawer.locator("img").first, 1, "Photo of the moment", "left")
        acts = drawer.get_by_role("button", name="Resolve").locator("xpath=..")
        mark(pg, acts, 2, "Acknowledge / Resolve / False alarm", "left")
        shot(pg, "81_event_drawer")
        pg.keyboard.press("Escape")

        # ---- analytics
        go(pg, "/analytics", 4000)
        kw = {"scroll": False}
        mark(pg, pg.get_by_role("button", name="7 days").locator("xpath=.."), 1, "Choose period", "left", **kw)
        mark(pg, pg.get_by_role("button", name="Print report"), 2, "Print / save PDF", "bottom", **kw)
        mark(pg, pg.get_by_text("AI insights").locator("xpath=ancestor::div[contains(@class,'card')][1]"), 3, "Advice from your data", "inner-bottom", **kw)
        shot(pg, "90_analytics")
        br.close()


if __name__ == "__main__":
    main()
