"""Recipe pictures, kept in Home Assistant's own picture storage (and so in its backups).

The page uploads a picture to Home Assistant, then names it here. Only pictures the
recipe page uploaded are accepted, so nobody can point a recipe at someone's profile
picture and have it thrown away when the recipe gets a new one.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.components.image_upload import DOMAIN as IMAGES
from homeassistant.core import HomeAssistant, callback

_LOGGER = logging.getLogger(__name__)
FILE_PREFIX = "family-kitchen-"  # the page names its uploads this way


def clean_id(value: Any) -> str | None:
    """A picture ID, or nothing if it isn't one."""
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) else None


def is_ours(hass: HomeAssistant, photo: str) -> bool:
    """Whether this is a stored picture that the recipe page uploaded."""
    stored = hass.data[IMAGES].data.get(photo) if clean_id(photo) else None
    return stored is not None and str(stored.get("name", "")).startswith(FILE_PREFIX)


@callback
def async_remove(hass: HomeAssistant, photo: str) -> None:
    """Throw a picture away."""

    async def remove() -> None:
        try:
            await hass.data[IMAGES].async_delete_item(photo)
        except Exception:
            _LOGGER.warning("An old recipe photo (%s) couldn't be removed", photo, exc_info=True)

    if is_ours(hass, photo):
        hass.async_create_task(remove(), "family_kitchen remove photo")
