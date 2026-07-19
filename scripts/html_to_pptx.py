#!/usr/bin/env python3
"""
Convert the HTML slide deck (docs/frontend-showcase.html) into a PPTX file
by rendering each slide with Playwright and embedding as a full-bleed image.

Usage:
    python3 html_to_pptx.py
"""

import asyncio
import os
import sys
import subprocess
from pathlib import Path

from playwright.async_api import async_playwright
from pptx import Presentation
from pptx.util import Inches, Emu

ROOT = Path(__file__).resolve().parent.parent
HTML = ROOT / "docs" / "frontend-showcase.html"
OUT_DIR = ROOT / "docs" / "shots"
PPTX = ROOT / "docs" / "frontend-showcase.pptx"
SLIDE_W, SLIDE_H = 1280, 720  # 16:9


async def capture_slides():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Remove old slide-*.png
    for p in OUT_DIR.glob("slide-*.png"):
        p.unlink()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(viewport={"width": SLIDE_W, "height": SLIDE_H}, device_scale_factor=2)
        page = await ctx.new_page()
        await page.goto(f"file://{HTML}")
        await page.wait_for_function("typeof showSlide === 'function'")

        # Read total slide count
        total = await page.evaluate("document.querySelectorAll('.slide').length")
        print(f"  · slides found: {total}")

        # Hide the navigation chrome once (it's persistent for the page lifetime)
        await page.add_style_tag(content="""
            .progress-bar, .nav-controls { display: none !important; }
        """)

        for i in range(1, total + 1):
            await page.evaluate(f"showSlide({i})")
            # Wait for fadeUp animations to settle (longest is 0.6s + 0.5s delay = 1.1s)
            await page.wait_for_timeout(1400)
            out = OUT_DIR / f"slide-{i:02d}.png"
            await page.screenshot(path=str(out), full_page=False, omit_background=False)
            print(f"  · captured slide {i:02d}")

        await browser.close()


def build_pptx():
    pres = Presentation()
    # 16:9 widescreen
    pres.slide_width = Inches(13.333)
    pres.slide_height = Inches(7.5)

    blank = pres.slide_layouts[6]  # 6 = blank
    slide_imgs = sorted(OUT_DIR.glob("slide-*.png"))
    for img in slide_imgs:
        slide = pres.slides.add_slide(blank)
        slide.shapes.add_picture(
            str(img),
            0, 0,
            width=pres.slide_width,
            height=pres.slide_height,
        )
        # Add title from filename as alt-text via slide name (not visible)
        slide.name = img.stem
    pres.save(str(PPTX))
    print(f"  · saved {PPTX} ({PPTX.stat().st_size // 1024} KB, {len(slide_imgs)} slides)")


def main():
    if not HTML.exists():
        print(f"  ! HTML not found: {HTML}")
        sys.exit(1)
    print("[1/2] Capturing slides from HTML…")
    asyncio.run(capture_slides())
    print("[2/2] Building PPTX…")
    build_pptx()
    print("done.")


if __name__ == "__main__":
    main()
