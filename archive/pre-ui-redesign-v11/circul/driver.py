"""Appium driver creation.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

from appium import webdriver
from appium.options.android import UiAutomator2Options

from .config import APPIUM_SERVER, DEVICE_ID, PACKAGE, SPLASH_ACTIVITY


def create_driver():
    options = UiAutomator2Options()

    options.set_capability("platformName", "Android")
    options.set_capability("appium:automationName", "UiAutomator2")
    options.set_capability("appium:udid", DEVICE_ID)
    options.set_capability("appium:appPackage", PACKAGE)
    options.set_capability("appium:appActivity", SPLASH_ACTIVITY)
    options.set_capability(
        "appium:appWaitActivity",
        "com.zhaoguan.zg29.activity.*"
    )

    # Preserve existing CIRCUL login/session.
    options.set_capability("appium:noReset", True)

    print("Connecting to Appium...")

    driver = webdriver.Remote(
        APPIUM_SERVER,
        options=options
    )

    print("Connected!")

    return driver
