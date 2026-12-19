"""Record docs/demo.gif from the running web app.

pip install playwright pillow && python -m playwright install chromium
streamlit run streamlit_app.py            # in another terminal
python scripts/record_demo.py [--url http://localhost:8501]
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import Page, ViewportSize, sync_playwright

OUT = Path(__file__).resolve().parent.parent / "docs" / "demo.gif"
VIEWPORT: ViewportSize = {"width": 1280, "height": 760}
GIF_WIDTH = 960


def shot(page: Page) -> Image.Image:
    page.wait_for_timeout(600)  # let Streamlit finish its fade-in
    image = Image.open(io.BytesIO(page.screenshot()))
    height = round(image.height * GIF_WIDTH / image.width)
    return image.convert("RGB").resize((GIF_WIDTH, height), Image.Resampling.LANCZOS)


def wait_idle(page: Page) -> None:
    page.wait_for_selector('[data-testid="stStatusWidget"]', state="detached", timeout=60_000)


def open_tab(page: Page, name: str) -> None:
    page.get_by_role("tab", name=name).click()
    page.wait_for_timeout(500)


def record(url: str) -> list[tuple[Image.Image, int]]:
    frames: list[tuple[Image.Image, int]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=VIEWPORT)
        page.goto(url)
        page.get_by_text("Try it with example files").wait_for()
        frames.append((shot(page), 2200))

        page.get_by_text("Try it with example files").click()
        page.get_by_text("Rows read").wait_for(timeout=60_000)
        wait_idle(page)
        frames.append((shot(page), 2600))

        page.get_by_role("tab", name="Clean data").scroll_into_view_if_needed()
        page.mouse.wheel(0, 330)
        frames.append((shot(page), 3200))

        for tab, ms in (
            ("Near-duplicates", 3000),
            ("Issues", 3000),
            ("Before / after", 2600),
            ("Summary", 2600),
        ):
            open_tab(page, tab)
            frames.append((shot(page), ms))
        browser.close()
    return frames


def save_gif(frames: list[tuple[Image.Image, int]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    images = [
        f.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        for f, _ in frames
    ]
    images[0].save(
        path,
        save_all=True,
        append_images=images[1:],
        duration=[ms for _, ms in frames],
        loop=0,
        optimize=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--url", default="http://localhost:8501")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    frames = record(args.url)
    save_gif(frames, args.out)
    print(f"Wrote {args.out} ({len(frames)} frames, {args.out.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
