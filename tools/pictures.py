#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Take the pictures of the documentation anew, from the wallet itself in front of a local chain. Needs what the tests need.

    python3 tools/pictures.py        writes docs/guide/pictures/*.webp
"""
import base64
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TO = ROOT / "docs" / "guide" / "pictures"
sys.path[:0] = [str(ROOT / "tests"), str(ROOT)]
import test_page  # noqa: E402
import test_swap  # noqa: E402
from swaplab import BASE  # noqa: E402

FRIEND = "0x8e2F4b1D3c5A7e9F0b2D4c6E8a1B3d5F7c9E0a2B".lower()


class Pictures(test_swap.Swaps):
    """A phone's screen, twice as sharp, as tall as what it shows."""

    def take(self, d, name, tall):
        d.page.set_viewport_size({"width": 430, "height": tall})
        d.page.mouse.move(1, 1)                                          # over nothing that changes its color
        d.still()
        d.page.wait_for_timeout(700)                                     # what moves has come to rest
        d.page.locator("#toast").wait_for(state="hidden")                  # a message that belongs to the moment before
        clip = {"x": 0, "y": 0, "width": 430, "height": tall, "scale": 2}
        shot = d.page.context.new_cdp_session(d.page).send("Page.captureScreenshot", {"format": "webp", "quality": 90, "clip": clip})
        (TO / f"{name}.webp").write_bytes(base64.b64decode(shot["data"]))

    def pictures(self):
        browser = test_page.BROWSER["browser"]
        real, browser.new_context = browser.new_context, lambda **k: real(**{"viewport": {"width": 430, "height": 860}, "device_scale_factor": 2, **k})
        try:
            d = self.device({BASE: self.l.node})
            d.page.locator("#create").click()
            d.accept()
            d.wait("Security level")
            self.take(d, "create", 838)

            given, d = self.wallet(81, eth=12, usdc=9_000, aero=1_250)
            x = self.x
            self.list_assets(d, BASE, given.address, {"kind": "erc20", "address": x.usdc.address, "name": "USD Coin", "symbol": "USDC", "decimals": 6}, {"kind": "erc20", "address": x.aero.address, "name": "Aerodrome", "symbol": "AERO", "decimals": 18})
            d.js("lookAssets()")
            for much in ("9,000", "1,250"):
                d.page.locator("#content").get_by_text(much, exact=True).wait_for()
            self.take(d, "home", 960)
            d.page.locator("nav [data-view=keys]").click()
            d.page.locator("[data-row=daily]").wait_for()
            self.take(d, "keys", 980)
            d.page.locator("nav [data-view=wallet]").click()
            self.form(d, "250", FRIEND, asset="USDC")
            d.page.locator("#review").click()
            self.get_to_the_review(d, self.l)
            self.take(d, "review", 780)
            d.page.keyboard.press("Escape")
            d.page.locator("dialog[open]").wait_for(state="detached")
            self.swap(d, "3000", pay="USDC", get="ETH")
            self.take(d, "swap", 900)
        finally:
            browser.new_context = real


if __name__ == "__main__":
    TO.mkdir(exist_ok=True)
    test_page.setUpModule()
    try:
        good = unittest.TextTestRunner().run(Pictures("pictures")).wasSuccessful()
    finally:
        test_page.tearDownModule()
    for f in sorted(TO.glob("*.webp")):
        print(f"{f.name}, {f.stat().st_size:,} bytes")
    sys.exit(not good)
