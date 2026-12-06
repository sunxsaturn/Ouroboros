"""Shared accent-color policy for wallpaper extraction and manual selection.

Ouroboros accepts all useful hue families except yellow, orange, brown and pink.
Neutral greys remain valid. Keep this module dependency-light so every desktop
consumer applies exactly the same rule.
"""
from __future__ import annotations

import colorsys
import re
from typing import Iterable

# Hue ranges are degrees on the HSV wheel. Only the explicitly excluded
# yellow/orange/brown (15°–75°) and pink/magenta (300°–345°) arcs are omitted.
# Violet remains purple, while the high-hue red sector is retained.
HUE_FAMILIES: tuple[tuple[float, float, str], ...] = (
    (0.0, 15.0, "red"),
    (75.0, 165.0, "green"),
    (165.0, 195.0, "cyan"),
    (195.0, 255.0, "blue"),
    (255.0, 300.0, "purple"),
    (345.0, 360.0, "red"),
)
NEUTRAL_SATURATION = 0.20
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class AccentColorError(ValueError):
    """An accent color is malformed or belongs to an excluded hue family."""


def parse_hex(value: object) -> tuple[int, int, int]:
    if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
        raise AccentColorError("Choose a six-digit hexadecimal color such as #3478c8.")
    return tuple(int(value[index:index + 2], 16) for index in (1, 3, 5))


def rgb_to_hex(rgb: Iterable[int]) -> str:
    channels = tuple(rgb)
    if len(channels) != 3 or any(
        isinstance(channel, bool) or not isinstance(channel, int) or not 0 <= channel <= 255
        for channel in channels
    ):
        raise AccentColorError("RGB channels must be integers between 0 and 255.")
    return "#{:02x}{:02x}{:02x}".format(*channels)


def hue_family(degrees: float) -> str | None:
    if isinstance(degrees, bool) or not isinstance(degrees, (int, float)):
        return None
    if not 0.0 <= degrees < 360.0:
        return None
    for lower, upper, family in HUE_FAMILIES:
        if lower <= degrees < upper:
            return family
    return None


def family_for_rgb(rgb: tuple[int, int, int]) -> str | None:
    if len(rgb) != 3 or any(
        isinstance(channel, bool) or not isinstance(channel, int) or not 0 <= channel <= 255
        for channel in rgb
    ):
        return None
    hue, saturation, _value = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
    if saturation < NEUTRAL_SATURATION:
        return "neutral"
    return hue_family(hue * 360.0)


def is_allowed_rgb(rgb: tuple[int, int, int]) -> bool:
    return family_for_rgb(rgb) is not None


def validate_hex(value: object) -> str:
    rgb = parse_hex(value)
    if not is_allowed_rgb(rgb):
        hue, _saturation, _value = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
        raise AccentColorError(
            f"This color is excluded (hue {hue * 360:.1f}°). Choose a hue outside "
            "yellow, orange, brown and pink."
        )
    return rgb_to_hex(rgb).upper()
