"""Pydantic models for 5etools spell data and card configuration."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from pydantic import BaseModel

# ── Entry types (structured, not flat string) ─────────────────────────────────


@dataclass
class TextEntry:
    """A plain-text paragraph."""

    text: str


@dataclass
class ListEntry:
    """A bullet list of items."""

    items: list[str]


Entry = TextEntry | ListEntry


# ── 5etools data models ──────────────────────────────────────────────────────


class ScalingLevelDice(BaseModel):
    label: str
    scaling: dict[str, str]


class Components(BaseModel):
    v: bool = False
    s: bool = False
    m: bool | str = False

    def display(self) -> str:
        parts = []
        if self.v:
            parts.append("V")
        if self.s:
            parts.append("S")
        if self.m:
            parts.append("M")
        return " ".join(parts) if parts else ""


class RangeDistance(BaseModel):
    type: str  # feet, miles, self, sight, touch, unlimited
    amount: int | str | None = None


class Range(BaseModel):
    type: str  # point, cone, cube, line, radius, sphere, hemisphere, special
    distance: RangeDistance | None = None
    self: Any | None = None


class TimeUnit(BaseModel):
    number: int
    unit: str  # action, bonus, reaction, minute, turn, special, etc.


class Duration(BaseModel):
    type: str  # instant, timed, permanent, special
    value: int | None = None
    unit: str | None = None

    def display(self) -> str:
        if self.type == "instant":
            return "Instantaneous"
        if self.type == "permanent":
            return "Until dispelled"
        if self.type == "special":
            return "Special"
        if self.value and self.unit:
            plural = "s" if self.value > 1 else ""
            return f"{self.value} {self.unit}{plural}"
        return "Special"


class Spell(BaseModel):
    name: str
    source: str = ""
    page: int = 0
    srd: bool = False
    basicRules: bool = False
    level: int
    school: str
    time: list[TimeUnit]
    range: Range
    components: Components
    duration: list[Duration]
    entries: list[Any]  # list[TextEntry | ListEntry]
    scalingLevelDice: list[ScalingLevelDice] | None = None
    damageInflict: list[str] | None = None
    savingThrow: list[str] | None = None
    miscTags: list[str] | None = None
    areaTags: list[str] | None = None
    otherSources: list[Any] | None = None
    entriesHigherLevel: list[str] | None = None
    meta: dict[str, Any] | None = None
    conditionInflict: list[str] | None = None
    affectsCreatureType: list[str] | None = None
    damageResist: list[str] | None = None
    hasFluffImages: bool = False
    spellAttack: list[str] | None = None
    abilityCheck: list[str] | None = None

    def ritual(self) -> bool:
        return bool(self.meta.get("ritual") if self.meta else False)

    def display_time(self) -> str:
        if not self.time:
            return ""
        parts = []
        for t in self.time:
            if t.number == 1:
                parts.append(t.unit.title())
            else:
                parts.append(f"{t.number} {t.unit}")
        return " | ".join(parts)

    def display_range(self) -> str:
        if self.range.type == "special":
            return "Special"
        if self.range.type == "self":
            return "Self"
        dist = self.range.distance
        if not dist:
            return self.range.type.title()
        amount = dist.amount
        if not amount:
            return dist.type.title()
        if isinstance(amount, int):
            return f"{amount} {dist.type}"
        return str(amount)

    def is_cantrip(self) -> bool:
        return self.level == 0

    def level_display(self) -> str:
        if self.is_cantrip():
            return "Cantrip"
        return str(self.level)

    def school_display(self) -> str:
        schools = {
            "A": "Abjuration",
            "C": "Conjuration",
            "D": "Divination",
            "E": "Enchantment",
            "Ev": "Evocation",
            "I": "Illusion",
            "N": "Necromancy",
            "T": "Transmutation",
            "V": "Evocation",
        }
        return schools.get(self.school, self.school)


class Feat(BaseModel):
    name: str
    source: str = ""
    page: int = 0
    srd: bool = False
    prerequisite: list[Any] | None = None
    ability: list[Any] | None = None
    entries: list[Any] = []
    hasFluffImages: bool = False


class ClassFeature(BaseModel):
    name: str
    source: str = ""
    page: int = 0
    srd: bool = False
    basicRules: bool = False
    className: str = ""
    classSource: str = ""
    level: int = 0
    subclassName: str | None = None
    subclassSource: str | None = None
    entries: list[Any] = []
    hasFluffImages: bool = False


# ── Card config models ───────────────────────────────────────────────────────


class CardSize(str, Enum):
    MTG = "mtg"
    THREE_BY_FIVE = "3x5"


class CardType(str, Enum):
    SPELL = "spell"
    SPELL_WITH_MATERIAL = "spell_with_material"
    FEAT = "feat"
    FEATURE = "feature"
    RACIAL_FEATURE = "racial_feature"


# ── Output models ────────────────────────────────────────────────────────────


class RacialFeature(BaseModel):
    name: str
    source: str = ""
    page: int = 0
    srd: bool = False
    basicRules: bool = False
    raceName: str = ""
    raceSource: str = ""
    entries: list[Any] = []
    hasFluffImages: bool = False


class CardPath(BaseModel):
    spell: Spell
    size: CardSize
    tex_path: str
    pdf_path: str
    grouping: str  # e.g. "spells/action/0/"


@dataclass
class CardSlot:
    """Data structure holding all information needed to render a card."""

    name: str
    time: str = ""
    range: str = ""
    components: str = ""
    duration: str = ""
    material: str = ""
    entries: list[Entry] = field(default_factory=list)
    footer: str = ""
    level: str = ""
    source: str = ""
    prerequisite: str = ""
    ability: str = ""
    class_line: str = ""
    race_line: str = ""
    font_pt: float = 6.0
    baselineskip_pt: float = 7.0
    size: CardSize = CardSize.MTG
    card_type: CardType = CardType.SPELL
