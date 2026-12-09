# SPDX-License-Identifier: AGPL-3.0-only

r"""Capture the README screenshots and render the overview diagrams to ``docs/images/``.

Run it through ``make screenshots`` (``scripts/screenshots.sh`` seeds a throw-away demo database, starts the
backend and the frontend on free ports and calls this script). Started by hand, the app must already run:

    cd backend && uv run --frozen --with playwright==1.65.3 --with pillow==12.2.0 \\
        python ../scripts/screenshots.py --base-url http://127.0.0.1:5180

Options: ``--only home,coach`` captures a subset, ``--no-app`` renders only the diagrams and the silhouettes.

The script changes data (it starts a workout, logs a weight through the coach, adds AI endpoints), so point it
at a freshly seeded demo database only. Everything is English and uses the app's "Light" colour scheme.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image
from playwright.sync_api import Browser, BrowserContext, Page, Route, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DIAGRAMS = ROOT / "docs" / "diagrams"

DESKTOP: dict[str, Any] = {"viewport": {"width": 1440, "height": 900}, "device_scale_factor": 1}
PHONE: dict[str, Any] = {
    "viewport": {"width": 390, "height": 844},
    "device_scale_factor": 2,
    "is_mobile": True,
    "has_touch": True,
}

# Theme and language are set before the first paint; transitions and the caret are switched off.
INIT_SCRIPT = """
try {
  localStorage.setItem('halewise.theme', 'hell');
  localStorage.setItem('halewise.language', 'en');
} catch (e) {}
"""
CALM_CSS = """
*, *::before, *::after { transition: none !important; animation-duration: 0s !important;
  animation-delay: 0s !important; caret-color: transparent !important; }
"""


@dataclass
class App:
    """The running demo instance."""

    base_url: str

    def api(self, method: str, path: str, body: Any = None) -> Any:
        """Call the backend API (through the frontend's proxy) and return the decoded JSON."""
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            self.base_url + path, data=data, method=method, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
        return json.loads(raw) if raw else None


# --------------------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------------------


def save_png(png: bytes, path: Path, *, colors: int = 256) -> None:
    """Save a screenshot as a palette PNG (much smaller; the UI and the diagrams survive 256 colours well)."""
    image = Image.open(io.BytesIO(png)).convert("RGB")
    if colors:
        image = image.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, optimize=True)
    print(f"  {path.relative_to(ROOT)}  {path.stat().st_size // 1024} KB")


def settle(page: Page, wait_ms: int = 900) -> None:
    """Wait for requests, fonts and chart animations; park the mouse where it hovers nothing."""
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready.then(() => true)")
    page.add_style_tag(content=CALM_CSS)
    viewport = page.viewport_size or {"width": 1440, "height": 900}
    page.mouse.move(viewport["width"] - 2, viewport["height"] // 3)
    page.wait_for_timeout(wait_ms)


def open_page(page: Page, app: App, path: str) -> None:
    """Navigate and settle."""
    page.goto(app.base_url + path)
    settle(page)


def scroll_to(page: Page, selector: str, block: str = "start", offset: int = 0) -> None:
    """Scroll the app's content area so that ``selector`` is at the top (minus ``offset`` px)."""
    page.locator(selector).first.evaluate(
        """(element, [block, offset]) => {
            element.scrollIntoView({ block });
            let parent = element.parentElement;
            while (parent && parent.scrollHeight <= parent.clientHeight) parent = parent.parentElement;
            if (parent && offset) parent.scrollTop -= offset;
        }""",
        [block, offset],
    )
    page.wait_for_timeout(500)


def shot(page: Page, out: Path, name: str) -> None:
    """Screenshot of the viewport (without the focus ring of an auto-focused button)."""
    page.evaluate("document.activeElement instanceof HTMLElement && document.activeElement.blur()")
    page.wait_for_timeout(100)
    save_png(page.screenshot(), out / f"{name}.png")


# --------------------------------------------------------------------------------------------------
# Demo-only inputs: a drawn meal photo and the AI estimate for it
# --------------------------------------------------------------------------------------------------

MEAL_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="640" height="640" viewBox="0 0 640 640">
  <defs>
    <radialGradient id="table" cx="50%" cy="40%" r="75%">
      <stop offset="0" stop-color="#8a6a4a"/><stop offset="1" stop-color="#4a3424"/>
    </radialGradient>
    <radialGradient id="plate" cx="45%" cy="40%" r="60%">
      <stop offset="0" stop-color="#fbfaf6"/><stop offset="1" stop-color="#d9d5cc"/>
    </radialGradient>
  </defs>
  <rect width="640" height="640" fill="url(#table)"/>
  <circle cx="320" cy="330" r="262" fill="#00000033"/>
  <circle cx="320" cy="320" r="258" fill="url(#plate)"/>
  <circle cx="320" cy="320" r="205" fill="none" stroke="#cfcac0" stroke-width="3"/>
  <!-- rice -->
  <g fill="#f4efe2" stroke="#e2dccb" stroke-width="1">
    <ellipse cx="225" cy="240" rx="110" ry="80"/>
  </g>
  <g fill="#fffdf6">
    <ellipse cx="190" cy="215" rx="9" ry="4" transform="rotate(20 190 215)"/>
    <ellipse cx="230" cy="200" rx="9" ry="4" transform="rotate(-30 230 200)"/>
    <ellipse cx="262" cy="240" rx="9" ry="4" transform="rotate(50 262 240)"/>
    <ellipse cx="205" cy="262" rx="9" ry="4" transform="rotate(-10 205 262)"/>
    <ellipse cx="245" cy="280" rx="9" ry="4" transform="rotate(35 245 280)"/>
    <ellipse cx="170" cy="250" rx="9" ry="4" transform="rotate(70 170 250)"/>
    <ellipse cx="285" cy="210" rx="9" ry="4" transform="rotate(-60 285 210)"/>
  </g>
  <!-- salmon -->
  <g transform="rotate(-18 390 360)">
    <rect x="300" y="300" width="190" height="110" rx="34" fill="#e8835a"/>
    <rect x="300" y="300" width="190" height="110" rx="34" fill="none" stroke="#c9653f" stroke-width="4"/>
    <path d="M330 315 q20 45 0 85 M370 312 q22 48 0 92 M410 312 q22 48 0 92 M450 315 q20 45 0 85"
          stroke="#f6b08c" stroke-width="7" fill="none" stroke-linecap="round"/>
    <path d="M320 330 q60 -20 150 0" stroke="#7a3a22" stroke-width="10" fill="none" opacity=".55"/>
  </g>
  <!-- broccoli -->
  <g>
    <rect x="200" y="400" width="18" height="50" rx="8" fill="#7fae4e"/>
    <rect x="252" y="410" width="18" height="46" rx="8" fill="#7fae4e"/>
    <circle cx="195" cy="395" r="30" fill="#3f7a2c"/><circle cx="225" cy="380" r="32" fill="#4b8a33"/>
    <circle cx="255" cy="398" r="30" fill="#3f7a2c"/><circle cx="282" cy="388" r="26" fill="#4b8a33"/>
    <circle cx="210" cy="372" r="8" fill="#5f9e42"/><circle cx="262" cy="380" r="8" fill="#5f9e42"/>
  </g>
  <!-- sauce -->
  <circle cx="440" cy="210" r="46" fill="#f2efe8" stroke="#cfcac0" stroke-width="3"/>
  <circle cx="440" cy="210" r="36" fill="#5a2a12"/>
  <circle cx="428" cy="198" r="8" fill="#8a4a26" opacity=".7"/>
  <g fill="#f5f0dc"><circle cx="300" cy="350" r="3"/><circle cx="350" cy="330" r="3"/><circle cx="410" cy="365" r="3"/></g>
</svg>
"""


def meal_photo(browser: Browser) -> bytes:
    """Render the drawn meal (salmon, rice, broccoli) to a JPEG-like PNG."""
    context = browser.new_context(viewport={"width": 640, "height": 640})
    page = context.new_page()
    page.set_content(f"<html><body style='margin:0'>{MEAL_SVG}</body></html>")
    png = page.screenshot()
    context.close()
    return png


def meal_estimate(app: App) -> dict[str, Any]:
    """A believable estimate of the drawn meal; two components are matched to the demo's own foods."""

    def stored(query: str, grams: float) -> dict[str, Any]:
        food = app.api("GET", f"/api/foods/search?q={urllib.request.quote(query)}")[0]
        nutrients = {code: round(value * grams / 100, 2) for code, value in food["nutrients"].items()}
        return {
            "name": food["name"],
            "amountG": grams,
            "nutrients": nutrients,
            "confidence": "high",
            "foodId": food["id"],
        }

    components = [
        stored("Salmon fillet", 140),
        stored("Basmati rice", 180),
        {
            "name": "Broccoli, steamed",
            "amountG": 90,
            "nutrients": {"kcal": 31, "protein": 2.5, "carbs": 4.0, "fat": 0.4},
            "confidence": "medium",
        },
        {
            "name": "Teriyaki sauce",
            "amountG": 25,
            "nutrients": {"kcal": 22, "protein": 1.5, "carbs": 4.0, "fat": 0.0},
            "confidence": "low",
        },
    ]
    totals: dict[str, float] = {}
    for component in components:
        for code in ("kcal", "protein", "carbs", "fat"):
            totals[code] = round(totals.get(code, 0) + component["nutrients"].get(code, 0), 1)
    return {
        "name": "Salmon rice bowl",
        "components": components,
        "totals": totals,
        "note": "The sauce looks like teriyaki – please check the amount.",
        "model": "fake:demo",
    }


# --------------------------------------------------------------------------------------------------
# App screenshots
# --------------------------------------------------------------------------------------------------


def shoot_home(page: Page, app: App, out: Path, suffix: str) -> None:
    """Home page."""
    open_page(page, app, "/")
    shot(page, out, f"home-{suffix}")


def shoot_statistics(page: Page, app: App, out: Path, suffix: str) -> None:
    """Every statistics tab on the desktop, the training tab on the phone."""
    open_page(page, app, "/statistics")
    for tab in ("Training", "Nutrition", "Body", "Relations"):
        page.get_by_role("tab", name=tab).click()
        settle(page, 1200)
        shot(page, out, f"statistics-{tab.lower()}-{suffix}")
        if suffix == "phone":
            break


def shoot_training(page: Page, app: App, out: Path, suffix: str) -> None:
    """Active training plan with its routines."""
    open_page(page, app, "/training")
    shot(page, out, f"training-plan-{suffix}")


def shoot_nutrition(page: Page, app: App, out: Path, suffix: str) -> None:
    """Today's food diary."""
    open_page(page, app, "/nutrition")
    shot(page, out, f"nutrition-day-{suffix}")


def shoot_meal_photo(
    page: Page, app: App, out: Path, suffix: str, photo: bytes, estimate: dict[str, Any]
) -> None:
    """Meal-photo review with the drawn photo; the estimate request is answered with the fixed demo estimate."""

    def fulfil(route: Route) -> None:
        route.fulfill(status=200, content_type="application/json", body=json.dumps(estimate))

    page.route("**/api/nutrition/photo/estimate", fulfil)
    open_page(page, app, "/nutrition")
    page.get_by_role("button", name="Add to Lunch").click()
    page.get_by_role("tab", name="Photo").click()
    page.locator("input[type=file]:not([capture])").set_input_files(
        files=[{"name": "meal.png", "mimeType": "image/png", "buffer": photo}]
    )
    page.get_by_test_id("photo-kcal").wait_for()
    settle(page, 700)
    shot(page, out, f"meal-photo-review-{suffix}")
    page.keyboard.press("Escape")
    page.unroute("**/api/nutrition/photo/estimate")


def shoot_weight(page: Page, app: App, out: Path, suffix: str) -> None:
    """Weight trend (90 days), progress photos and the before/after comparison."""
    open_page(page, app, "/weight")
    page.get_by_role("button", name="90 days").click()
    settle(page, 1200)
    shot(page, out, f"weight-trend-{suffix}")
    scroll_to(page, "#progress-heading", offset=24)
    settle(page, 900)
    shot(page, out, f"progress-photos-{suffix}")
    scroll_to(page, "#photo-compare-heading", offset=24)
    settle(page, 900)
    shot(page, out, f"progress-compare-{suffix}")


def setup_ai_endpoints(app: App) -> None:
    """Add example endpoints (as a real installation would have) and bind the roles to demo models."""
    existing = {endpoint["name"] for endpoint in app.api("GET", "/api/llm/endpoints")}
    wanted = [
        {
            "name": "Ollama on the home server",
            "kind": "openai_compatible",
            "model": "qwen3:14b",
            "baseUrl": "http://ollama.home.arpa:11434/v1",
        },
        {
            "name": "Speaches (Whisper)",
            "kind": "whisper",
            "model": "Systran/faster-whisper-small",
            "baseUrl": "http://whisper.home.arpa:8000/v1",
        },
        {"name": "Demo coach", "kind": "fake", "model": "demo"},
        {"name": "Demo speech", "kind": "fake", "model": "demo-whisper"},
    ]
    ids: dict[str, str] = {}
    for endpoint in wanted:
        if endpoint["name"] not in existing:
            ids[endpoint["name"]] = app.api("POST", "/api/llm/endpoints", endpoint)["id"]
    for endpoint in app.api("GET", "/api/llm/endpoints"):
        ids[endpoint["name"]] = endpoint["id"]
    app.api("PUT", "/api/llm/roles/coach", {"endpointId": ids["Demo coach"]})
    app.api("PUT", "/api/llm/roles/transcribe", {"endpointId": ids["Demo speech"]})


def shoot_settings(page: Page, app: App, out: Path, suffix: str) -> None:
    """Settings: language and colour scheme, then the AI models."""
    open_page(page, app, "/settings")
    shot(page, out, f"settings-{suffix}")
    scroll_to(page, "text=AI models", offset=24)
    settle(page, 600)
    shot(page, out, f"settings-ai-models-{suffix}")


def shoot_workout(page: Page, app: App, out: Path, suffix: str) -> None:
    """Start (or continue) today's routine and show the workout view."""
    open_page(page, app, "/")
    start = page.get_by_role("button", name="Start")
    if start.count():
        start.first.click()
    else:
        page.get_by_role("button", name="Continue").first.click()
    page.wait_for_url("**/training/workout/**")
    settle(page, 1200)
    shot(page, out, f"workout-{suffix}")


def shoot_coach(page: Page, app: App, out: Path, suffix: str) -> None:
    """The desktop run writes two messages the fake model understands; the phone shows the same conversation."""
    open_page(page, app, "/coach")
    dialog = page.get_by_role("dialog").first
    today = dialog.get_by_role("button", name="Today", exact=True)
    if today.count():  # an unread weekly review opens first
        today.click()
        settle(page, 500)
    if suffix == "desktop":
        composer = dialog.get_by_placeholder("Write to your coach")
        for message in ("I weigh 84.2 kg today", "Ate 200 g skyr"):
            composer.fill(message)
            dialog.get_by_role("button", name="Send").click()
            dialog.get_by_role("button", name="Undo").nth(0 if message.startswith("I") else 1).wait_for()
            page.wait_for_timeout(1500)
    settle(page, 900)
    shot(page, out, f"coach-chat-{suffix}")


# --------------------------------------------------------------------------------------------------
# Diagrams and silhouettes
# --------------------------------------------------------------------------------------------------


def render_diagrams(browser: Browser, out: Path) -> None:
    """Render every ``docs/diagrams/*.html`` at 1600 px width (2x) to ``docs/images/diagram-<name>.png``."""
    context = browser.new_context(viewport={"width": 1600, "height": 900}, device_scale_factor=1.5)
    page = context.new_page()
    for html in sorted(DIAGRAMS.glob("*.html")):
        page.goto(html.as_uri())
        page.wait_for_load_state("load")
        page.evaluate("document.fonts.ready.then(() => true)")
        page.wait_for_timeout(300)
        overflow = page.evaluate(
            """() => [...document.querySelectorAll('*')].filter(e => e.scrollWidth > e.clientWidth + 1
                 && getComputedStyle(e).overflowX !== 'visible').map(e => e.className || e.tagName)"""
        )
        if overflow:
            print(f"  warning: {html.name}: overflowing elements {overflow}", file=sys.stderr)
        frame = page.locator(".frame")
        save_png(frame.screenshot(), out / f"diagram-{html.stem}.png")
    context.close()


FONTS = ROOT / "frontend" / "node_modules" / "@fontsource-variable"
SILHOUETTES_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8"><style>
  @font-face { font-family: "Fira Code"; font-weight: 300 700;
    src: local("Fira Code"), url("FIRA") format("woff2"); }
  @font-face { font-family: "Inter"; font-weight: 100 900;
    src: local("Inter"), url("INTER") format("woff2"); }
  body { margin: 0; background: #f3f4f9; }
  .frame { display: inline-flex; flex-direction: column; gap: 14px; padding: 28px 32px 22px; color: #17293a;
    background: radial-gradient(ellipse 75% 65% at 0% 0%, #e8eff7, #f3f4f9); font-family: "Inter", system-ui, sans-serif; }
  .row { display: flex; align-items: center; gap: 26px; }
  .group { display: flex; flex-direction: column; gap: 10px; }
  .group h2 { margin: 0; font-size: 18px; font-weight: 650; display: flex; align-items: baseline; }
  .group h2 small { color: #66707e; font: 500 13px "Fira Code", ui-monospace, monospace; letter-spacing: 0.06em;
    margin-left: 10px; }
  .pics { display: flex; gap: 10px; }
  .pic { width: 216px; height: 324px; border-radius: 8px; overflow: hidden; border: 1px solid #dfe5ee;
    box-shadow: 0 1px 2px rgba(23, 41, 58, 0.05), 0 2px 8px rgba(23, 41, 58, 0.04); }
  .pic svg { width: 100%; height: 100%; display: block; }
  .arrow { color: #1d6fd1; font-size: 40px; padding-top: 30px; }
  .after h2 { color: #1d6fd1; }
  .after .pic { border-color: #1d6fd1; }
  p { margin: 0; font-size: 13px; color: #66707e; }
</style></head><body><div class="frame">
  <div class="row">
    <div class="group"><h2>Start<small>92 kg</small></h2>
      <div class="pics"><div class="pic">{BEFORE_FRONT}</div><div class="pic">{BEFORE_SIDE}</div></div></div>
    <div class="arrow">&#8594;</div>
    <div class="group after"><h2>26 weeks later<small>84 kg</small></h2>
      <div class="pics"><div class="pic">{AFTER_FRONT}</div><div class="pic">{AFTER_SIDE}</div></div></div>
  </div>
  <p>Demo progress photos: drawn silhouettes, no real people.</p>
</div></body></html>""".replace(
    "FIRA", (FONTS / "fira-code" / "files" / "fira-code-latin-wght-normal.woff2").as_uri()
).replace("INTER", (FONTS / "inter" / "files" / "inter-latin-wght-normal.woff2").as_uri())


def render_silhouettes(browser: Browser, out: Path) -> None:
    """Before/after pair of the demo's drawn progress photos (front and side) for the README."""
    from halewise.devtools.demo.silhouette import render_svg, scene

    def figure(pose: str, fat: float) -> str:
        return render_svg(scene(pose, fat))  # type: ignore[arg-type]

    html = SILHOUETTES_HTML
    for key, pose, fat in (
        ("BEFORE_FRONT", "front", 1.0),
        ("BEFORE_SIDE", "side", 1.0),
        ("AFTER_FRONT", "front", 0.0),
        ("AFTER_SIDE", "side", 0.0),
    ):
        html = html.replace(f"{{{key}}}", figure(pose, fat))
    context = browser.new_context(viewport={"width": 1400, "height": 900}, device_scale_factor=1.5)
    page = context.new_page()
    # Written to a file (not set_content), so the file:// font URL may load.
    page_file = out / ".silhouettes.html"
    page_file.write_text(html, encoding="utf-8")
    try:
        page.goto(page_file.as_uri())
        page.evaluate("document.fonts.ready.then(() => true)")
        save_png(page.locator(".frame").screenshot(), out / "progress-silhouettes.png")
    finally:
        page_file.unlink()
        context.close()


# --------------------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------------------


def new_context(browser: Browser, device: dict[str, Any]) -> BrowserContext:
    """A light, English browser context with the theme preset in storage."""
    context = browser.new_context(**device, color_scheme="light", locale="en-US", timezone_id="Europe/Berlin")
    context.add_init_script(INIT_SCRIPT)
    return context


def main() -> int:
    """Capture everything (or the ``--only`` subset) into ``--out``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://127.0.0.1:5180", help="frontend of the demo instance")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "images")
    parser.add_argument("--only", default="", help="comma-separated subset, e.g. home,coach,diagrams")
    parser.add_argument("--no-app", action="store_true", help="only diagrams and silhouettes")
    args = parser.parse_args()
    only = {name for name in args.only.split(",") if name}
    out: Path = args.out.resolve()
    app = App(args.base_url.rstrip("/"))

    def wanted(name: str) -> bool:
        return not only or name in only

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        if wanted("diagrams"):
            print("diagrams")
            render_diagrams(browser, out)
        if wanted("silhouettes"):
            print("silhouettes")
            render_silhouettes(browser, out)
        if not args.no_app:
            photo = meal_photo(browser)
            estimate = meal_estimate(app)
            desktop, phone = new_context(browser, DESKTOP), new_context(browser, PHONE)
            pages = {"desktop": desktop.new_page(), "phone": phone.new_page()}
            # Order matters: the workout and the coach change data that earlier pages show.
            steps: list[tuple[str, tuple[str, ...], Callable[[Page, App, Path, str], None]]] = [
                ("home", ("desktop", "phone"), shoot_home),
                ("statistics", ("desktop", "phone"), shoot_statistics),
                ("training", ("desktop",), shoot_training),
                ("nutrition", ("desktop", "phone"), shoot_nutrition),
                (
                    "meal-photo",
                    ("desktop", "phone"),
                    lambda page, a, o, s: shoot_meal_photo(page, a, o, s, photo, estimate),
                ),
                ("weight", ("desktop", "phone"), shoot_weight),
                ("settings", ("desktop",), shoot_settings),
                ("workout", ("desktop", "phone"), shoot_workout),
                ("coach", ("desktop", "phone"), shoot_coach),
            ]
            for name, devices, step in steps:
                if not wanted(name):
                    continue
                print(name)
                if name == "settings":
                    setup_ai_endpoints(app)
                for device in devices:
                    step(pages[device], app, out, device)
            desktop.close()
            phone.close()
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
