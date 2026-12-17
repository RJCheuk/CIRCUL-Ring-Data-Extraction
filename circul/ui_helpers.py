"""Shared parsing and Android hierarchy helpers.

This module was split conservatively from the validated v11 monolith.
Business logic is intentionally preserved; only module boundaries/imports changed.
"""

import re
import xml.etree.ElementTree as ET
from appium.webdriver.common.appiumby import AppiumBy


def get_optional_text_by_id(
    driver,
    resource_id
):
    """
    Return the first non-empty text value for a resource-id.
    """

    elements = driver.find_elements(
        AppiumBy.ID,
        resource_id
    )

    for element in elements:
        text = element.text.strip()

        if text:
            return text

    return None


def parse_duration_percent(text):
    """
    Example:
        2h15min (24%)

    Return:
        ("2h15min", 24)
    """

    if not text:
        return None, None

    match = re.match(
        r"(.+?)\s*\((\d+)%\)",
        text
    )

    if not match:
        return text, None

    return (
        match.group(1).strip(),
        int(match.group(2))
    )


def parse_sleep_period_text(text):
    """
    Example:
        Sleep period is 6h27min,
        Tracking time is 9h22min.
    """

    if not text:
        return None, None

    match = re.search(
        r"Sleep period is\s*(.+?),\s*"
        r"Tracking time is\s*(.+?)\.?$",
        text
    )

    if not match:
        return None, None

    return (
        match.group(1).strip(),
        match.group(2).strip()
    )


def parse_first_number(text):
    """
    Extract the first numeric value from mixed UI text.

    Examples:
        "49.7ms" -> 49.7
        "62bpm"  -> 62
        "95%"    -> 95
        "54times" -> 54
    """

    if not text:
        return None

    match = re.search(
        r"-?\d+(?:\.\d+)?",
        text
    )

    if not match:
        return None

    number_text = match.group(0)

    if "." in number_text:
        return float(
            number_text
        )

    return int(
        number_text
    )


def _parse_current_android_hierarchy(driver):
    """
    Parse the current Appium page source with ElementTree.

    Why this exists:
    Appium element.find_elements() can sometimes return only
    part of a compound legend when some child rows are clipped
    or virtualized. The raw page-source XML contains the rows
    that Android exposes for the current viewport, so parsing
    the hierarchy directly is more reliable for the SpO2 Trend
    and ODI Event Statistics legends.
    """

    try:
        return ET.fromstring(
            driver.page_source
        )
    except Exception as error:
        print(
            "WARNING: Could not parse current "
            "Android page source:",
            error
        )
        return None


def _find_xml_nodes_by_resource_id(
    root,
    resource_id
):
    if root is None:
        return []

    return [
        node
        for node in root.iter()
        if node.attrib.get(
            "resource-id"
        ) == resource_id
    ]


def _xml_text_values(node):
    """
    Return non-empty text attributes from TextView descendants
    in hierarchy order.
    """

    values = []

    for child in node.iter():

        if (
            child.tag
            != "android.widget.TextView"
        ):
            continue

        value = (
            child.attrib
            .get(
                "text",
                ""
            )
            .strip()
        )

        if value:
            values.append(
                value
            )

    return values


def parse_number_if_possible(value):
    """
    Convert simple numeric text to int/float for cleaner Excel.

    Examples:
        "5212"   -> 5212
        "47.6"   -> 47.6
        None     -> None
    """

    if value is None:
        return None

    value = value.strip()

    if not value:
        return None

    if re.fullmatch(
        r"-?\d+",
        value
    ):
        return int(value)

    if re.fullmatch(
        r"-?\d+\.\d+",
        value
    ):
        return float(value)

    return value


def has_value(value):
    return (
        value is not None
        and value != ""
    )


def combine_unique_text_values(
    records,
    field
):
    values = []

    for record in records:
        value = record.get(
            field
        )

        if not has_value(
            value
        ):
            continue

        text_value = str(
            value
        )

        for part in (
            text_value.split(";")
        ):
            part = part.strip()

            if (
                part
                and part not in values
            ):
                values.append(
                    part
                )

    if not values:
        return None

    return "; ".join(
        values
    )
