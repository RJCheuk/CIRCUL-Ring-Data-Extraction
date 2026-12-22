"""Capture the live Sleep detail hierarchy for parser diagnosis.

This diagnostic does not extract or export health data. It only saves the
Android UI hierarchy and a screenshot at each visible Sleep detail position.
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import sys
import time

from selenium.webdriver.support.ui import WebDriverWait

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from circul.calendar_utils import open_calendar, select_date
from circul.driver import create_driver
from circul.metrics_navigation import (
    open_metrics,
    open_metrics_module_card_detail,
    scroll_metrics_to_top,
)
from circul.sleep import scroll_sleep_detail_once, wait_for_sleep_detail_content


def _parse_date(value):
    return date.fromisoformat(value)


def _save_state(driver, output_dir, index, prefix="sleep_detail"):
    xml_path = output_dir / f"{prefix}_{index:02d}.xml"
    png_path = output_dir / f"{prefix}_{index:02d}.png"
    xml_path.write_text(driver.page_source, encoding="utf-8")
    driver.save_screenshot(str(png_path))
    print(f"Saved: {xml_path}")
    print(f"Saved: {png_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Capture Sleep detail XML and screenshots for parser diagnosis."
    )
    parser.add_argument(
        "--date",
        default="2026-10-10",
        type=_parse_date,
        help="Date shown in Metrics (YYYY-MM-DD).",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory. Defaults to sleep_detail_xml_<date>.",
    )
    parser.add_argument(
        "--max-scrolls",
        type=int,
        default=20,
        help="Maximum number of detail-page scroll positions to capture.",
    )
    args = parser.parse_args()

    output_dir = Path(
        args.output_dir or f"sleep_detail_xml_{args.date.isoformat()}"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    driver = create_driver()
    try:
        wait = WebDriverWait(driver, 10)
        open_metrics(driver)
        scroll_metrics_to_top(driver)
        open_calendar(driver, wait)
        select_date(driver, wait, args.date)
        time.sleep(1.0)
        _save_state(driver, output_dir, 0, prefix="metrics_summary")

        open_metrics_module_card_detail(driver, "sleep")
        wait_for_sleep_detail_content(driver, timeout=6)

        for index in range(args.max_scrolls + 1):
            _save_state(driver, output_dir, index)
            moved = scroll_sleep_detail_once(
                driver,
                direction="down",
                percent=0.30,
            )
            print(f"Scroll {index + 1}: moved={moved}")
            if not moved:
                break

        print(f"Finished. Inspect all files in: {output_dir}")
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
