"""PyLaTeX-based LaTeX generation for TTRPG cards."""

from __future__ import annotations

from .card_base import CardInteriorBuilder, CardSlot
from .class_feature_card import ClassFeatureInteriorBuilder, ClassFeatureSingleCard
from .commands import (
    NewCommand,
    NewLength,
    ProvideCommand,
    RenewCommand,
    SetLength,
    TColorBox,
)
from .config import CARD_FRAME_OPTIONS, FONT_DIR, PAGE_GEOMETRY, card_dimensions
from .feat_card import FeatInteriorBuilder, FeatSingleCard
from .page_layout import MultiCardDocument
from .preamble import (
    add_feat_preamble,
    add_feature_preamble,
    add_preamble,
    add_racial_feature_preamble,
    add_spell_preamble,
)
from .racial_feature_card import RacialFeatureInteriorBuilder, RacialFeatureSingleCard
from .spell_card import SpellInteriorBuilder

__all__ = [
    "CardInteriorBuilder",
    "CardSlot",
    "ClassFeatureInteriorBuilder",
    "ClassFeatureSingleCard",
    "FeatInteriorBuilder",
    "FeatSingleCard",
    "MultiCardDocument",
    "NewCommand",
    "NewLength",
    "ProvideCommand",
    "RacialFeatureInteriorBuilder",
    "RacialFeatureSingleCard",
    "RenewCommand",
    "SetLength",
    "TColorBox",
    "CARD_FRAME_OPTIONS",
    "FONT_DIR",
    "PAGE_GEOMETRY",
    "card_dimensions",
    "add_spell_preamble",
    "add_feat_preamble",
    "add_feature_preamble",
    "add_racial_feature_preamble",
    "add_preamble",
    "SpellInteriorBuilder",
]
