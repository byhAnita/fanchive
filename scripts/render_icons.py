"""Write web/public/icons/icon.svg and render it to the app's PNG icons (DESIGN 9.2 7d).

Developer-machine step, not CI: needs Playwright and the installed Microsoft Edge.
Run from web/ as `npm run icons`, or directly:

    uv run --no-project --with playwright python scripts/render_icons.py

Runs `node scripts/icon-svg.ts` in web/ for the SVG (derived from pack.json), then writes
icon.svg, icon-192.png, icon-512.png, apple-touch-icon.png (180) and icons.json, which
records the SHA-256 of the SVG they came from; web/src/pwa/icon.test.ts fails when
the SVG no longer matches the pack colour or the PNGs came from another SVG.
"""

import hashlib
import json
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parent.parent / "web"
ICONS = WEB / "public" / "icons"
SIZES = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180}


def main() -> None:
    svg_bytes = subprocess.run(
        ["node", "scripts/icon-svg.ts"], cwd=WEB, check=True, capture_output=True
    ).stdout.replace(b"\r\n", b"\n")
    svg = svg_bytes.decode("utf-8")
    ICONS.mkdir(parents=True, exist_ok=True)
    (ICONS / "icon.svg").write_bytes(svg_bytes)
    print("wrote icon.svg")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        for name, size in SIZES.items():
            page = browser.new_page(
                viewport={"width": size, "height": size}, device_scale_factor=1
            )
            sized = svg.replace(
                'width="512" height="512"', f'width="{size}" height="{size}"', 1
            )
            page.set_content(f'<html><body style="margin:0">{sized}</body></html>')
            page.screenshot(
                path=str(ICONS / name),
                clip={"x": 0, "y": 0, "width": size, "height": size},
            )
            page.close()
            print(f"wrote {name} ({size}px)")
        browser.close()
    record = {"svg_sha256": hashlib.sha256(svg_bytes).hexdigest(), "files": SIZES}
    (ICONS / "icons.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print("wrote icons.json")


if __name__ == "__main__":
    main()
