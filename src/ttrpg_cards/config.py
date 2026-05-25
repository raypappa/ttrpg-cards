"""TOML config loading for per-card font size and card splitting."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass


@dataclass
class CardConfig:
    """Resolved configuration for a single card.

    Priority: CLI ``--font-size`` > per-card TOML > TOML ``[defaults]`` > dynamic auto.
    """

    font_size: float | None = None
    split_after: list[str] | None = None
    max_cards: int | None = None


def find_config(path: str | None = None) -> str | None:
    """Locate a config file.

    If *path* is given and the file exists, use it.
    Otherwise scan the current working directory for ``ttrpg-cards.toml``.
    Returns ``None`` when no config is found.
    """
    if path is not None:
        return path if os.path.isfile(path) else None
    candidate = os.path.join(os.getcwd(), "ttrpg-cards.toml")
    return candidate if os.path.isfile(candidate) else None


def load_config(path: str) -> dict:
    """Parse a TOML config file and return the raw nested dict."""
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        try:
            import tomli as tomllib
        except ImportError:
            raise ImportError(
                "The ``tomli`` package is required for TOML config on Python < 3.11. "
                "Install it with: uv add tomli"
            )

    with open(path, "rb") as f:
        return tomllib.load(f)


def resolve_card_config(
    raw_config: dict,
    card_type: str,
    source: str,
    name: str,
    cli_font_size: float | None = None,
) -> CardConfig:
    """Resolve per-card configuration merging TOML + CLI overrides.

    Priority (highest to lowest):

    1. ``cli_font_size`` (``--font-size`` on the command line)
    2. ``[cards.{card_type}.{source}.{name}]`` in the TOML file
    3. ``[defaults]`` in the TOML file
    """
    defaults = raw_config.get("defaults") or {}
    per_card = _walk(raw_config, ("cards", card_type, source, name)) or {}

    # CLI overrides everything
    font_size: float | None = cli_font_size
    if font_size is None:
        font_size = _num(per_card.get("font_size"))
    if font_size is None:
        font_size = _num(defaults.get("font_size"))

    # split_after and max_cards only come from TOML (no CLI flags)
    split_after = per_card.get("split_after") or defaults.get("split_after")
    max_cards = per_card.get("max_cards") or defaults.get("max_cards")

    if not isinstance(split_after, list):
        split_after = None
    if not isinstance(max_cards, int):
        max_cards = None

    return CardConfig(
        font_size=font_size,
        split_after=split_after,
        max_cards=max_cards,
    )


def _walk(d: dict, keys: tuple[str, ...]) -> dict | None:
    """Safely walk a nested dict along *keys*."""
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k, {})
    return d if isinstance(d, dict) else None


def _num(v: object) -> float | None:
    """Cast int/float to float, otherwise return None."""
    if isinstance(v, (int, float)):
        return float(v)
    return None
