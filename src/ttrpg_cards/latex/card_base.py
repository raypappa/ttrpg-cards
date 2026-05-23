"""Base classes for card interior builders and card slot data structure."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar, List, TYPE_CHECKING

from pylatex import Command, NoEscape, VerticalSpace
from pylatex.base_classes import Container
from pylatex.base_classes.containers import Fragment
from pylatex.position import HorizontalSpace
from pylatex.basic import TextColor

from ..models import CardSize, CardType, Entry

if TYPE_CHECKING:
    pass


@dataclass
class CardSlot:
    """Data structure holding all information needed to render a card."""

    name: str
    time: str = ""
    range: str = ""
    components: str = ""
    duration: str = ""
    material: str = ""
    entries: List[Entry] = field(default_factory=list)
    footer: str = ""
    level: str = ""
    source: str = ""
    prerequisite: str = ""
    ability: str = ""
    class_line: str = ""
    race_line: str = ""
    font_pt: float = 6.0  # chosen at slot-build time (Option C2)
    baselineskip_pt: float = 7.0  # tighter leading per Option C2
    builder_cls: ClassVar[type | None] = None  # set by subclass
    size: CardSize = CardSize.MTG
    card_type: CardType = CardType.SPELL


class CardInteriorBuilder(ABC):
    """Base class for card interior builders."""

    def __init__(self, slot: CardSlot):
        self.slot = slot

    @abstractmethod
    def build(self, container: Container) -> None:
        """Populate a document/container with interior elements."""
        ...

    def dumps(self) -> str:
        """Render interior to a standalone LaTeX string.
        Used for single-card documents where no textpos grid is needed."""
        frag = Fragment()
        self.build(frag)
        return frag.dumps()

    def _add_rule(self, container: Container) -> None:
        """Add a horizontal rule with proper spacing and color."""
        container.append(HorizontalSpace(NoEscape(r"-\tcbinnerleft")))
        container.append(
            TextColor(
                "cardborder",
                Command(
                    "rule",
                    arguments=[
                        NoEscape(r"\dimexpr\linewidth+2\tcbinnerleft\relax"),
                        "1pt",
                    ],
                ),
            )
        )

    def _add_section_rule(self, container: Container) -> None:
        """Add a full-bleed rule with par/nobreak/nointerlineskip/1mm spacing.

        Use between card sections (title→meta, meta→body, body→footer).
        """
        self._add_rule(container)
        container.append(Command("par"))
        container.append(Command("nobreak"))
        container.append(Command("nointerlineskip"))
        container.append(VerticalSpace("1mm"))

    def _add_footer_bar(self, container: Container) -> None:
        """Add footer bar with rule and spacing."""
        self._add_section_rule(container)
