from __future__ import annotations

from yattag import Doc

from ..models import CardSlot, CardType, ListEntry, TextEntry
from .styles import colors, dims


def _bleed_margins(pl: float) -> tuple[float, float]:
    """Return (negative_margin_mm, total_extra_width_mm) for full-bleed elements."""
    return (-pl, 2 * pl)


def _full_bleed_style(pl: float, border_color: str) -> str:
    neg, _extra = _bleed_margins(pl)
    return (
        f"margin-left:{neg}mm;margin-right:{neg}mm;"
        f"margin-top:0;margin-bottom:0;"
        f"width:calc(100% - {2 * neg}mm);"
        f"border:none;border-top:1pt solid {border_color};"
    )


def render_card(slot: CardSlot, pos_style: str = "") -> str:
    """Return an HTML <div class='card'>...</div> string for one card slot."""
    d = dims(slot.size)
    c = colors(slot.card_type)
    cw, ch = d["card_w"], d["card_h"]
    boxrule = d["boxrule"]
    arc = d["arc"]
    pl = d["pad_lr"]
    pt = d["pad_top"]
    pb = d["pad_bot"]

    doc, tag, text = Doc().tagtext()
    stag = doc.stag

    card_style = (
        f"width:{cw}mm;height:{ch}mm;"
        f"border:{boxrule}pt solid {c['border']};"
        f"border-radius:{arc}mm;background:{c['bg']};"
        f"{pos_style}"
    )
    with tag("div", klass="card", style=card_style):
        inner_style = (
            f"padding:{pt}mm {pl}mm {pb}mm {pl}mm;"
            f"--meta:{c['meta']};--text:{c['text']};--border:{c['border']};"
            f"--cardtext-size:{slot.font_pt}pt;"
            f"--baselineskip:{slot.baselineskip_pt}pt;"
        )
        with tag("div", klass="card-inner", style=inner_style):
            _render_title(doc, tag, text, slot)
            _render_stat_table(doc, tag, text, stag, slot, c, pl)
            _render_material(doc, tag, text, stag, slot, c, pl)
            _render_header_section(doc, tag, text, stag, slot, c, pl)
            _render_entries(doc, tag, text, slot)
            _render_entries_higher_level(doc, tag, text, stag, slot, c, pl)
            _render_footer(doc, tag, text, stag, slot, c, pl)

    return doc.getvalue()


def _render_title(_doc, tag, text, slot: CardSlot) -> None:
    with tag("div", klass="title-text", style="margin-bottom:0;"):
        text(slot.name)
    # Zero the margin-bottom since stat_table/header handles spacing


def _render_stat_table(_doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    if slot.card_type not in (CardType.SPELL, CardType.SPELL_WITH_MATERIAL):
        return

    neg, _extra = _bleed_margins(pl)
    table_style = (
        f"width:calc(100% - {2 * neg}mm);"
        f"margin-left:{neg}mm;margin-right:{neg}mm;"
        f"border-collapse:collapse;"
        f"table-layout:fixed; "
        f"border-top:1pt solid {c['border']};"
        f"border-bottom:1pt solid {c['border']};"
        f"margin-top:0.5mm;margin-bottom:0;"
    )
    with tag("table", klass="stats", style=table_style):
        # Row 1: Casting Time | Range
        with tag("tr"):
            with tag("td", style=f"border-right:1pt solid {c['border']};"):
                with tag("div", klass="statlabel"):
                    text("Casting Time")
                with tag("div", klass="statvalue"):
                    text(slot.time)
            with tag("td"):
                with tag("div", klass="statlabel"):
                    text("Range")
                with tag("div", klass="statvalue"):
                    text(slot.range)
        # Horizontal line row
        with (
            tag("tr"),
            tag(
                "td",
                colspan="2",
                style=f"border-top:1pt solid {c['border']};padding:0;height:0;",
            ),
        ):
            pass
        # Row 2: Components | Duration
        with tag("tr"):
            with tag("td", style=f"border-right:1pt solid {c['border']};"):
                with tag("div", klass="statlabel"):
                    text("Components")
                with tag("div", klass="statvalue"):
                    text(slot.components)
            with tag("td"):
                with tag("div", klass="statlabel"):
                    text("Duration")
                with tag("div", klass="statvalue"):
                    text(slot.duration)

    stag("hr", style="height:0;border:none;margin:0;padding:0;")


def _render_material(_doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    if not slot.material:
        return

    with tag("div", klass="material"):
        text(slot.material)
    stag("hr", style=_full_bleed_style(pl, c["border"]))


def _render_header_section(doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    ct = slot.card_type
    if ct == CardType.FEAT:
        _render_feat_header(doc, tag, text, stag, slot, c, pl)
    elif ct == CardType.FEATURE:
        _render_class_line(doc, tag, text, stag, slot, c, pl)
    elif ct == CardType.RACIAL_FEATURE:
        _render_race_line(doc, tag, text, stag, slot, c, pl)


def _render_section_rule(_doc, stag, c: dict, pl: float) -> None:
    stag("hr", style=_full_bleed_style(pl, c["border"]) + "margin-bottom:1mm;")


def _render_feat_header(doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    has_prereq = bool(slot.prerequisite)
    has_ability = bool(slot.ability)
    if not has_prereq and not has_ability:
        return

    _render_section_rule(doc, stag, c, pl)

    if has_prereq:
        with tag("div", style="color:var(--text);font-size:5pt;line-height:6pt;"):
            with tag("span", style="font-weight:bold;"):
                text("Prerequisites: ")
            with tag("span", style="color:var(--meta);font-style:italic;"):
                text(slot.prerequisite)

    if has_ability:
        if has_prereq:
            _render_section_rule(doc, stag, c, pl)
        with tag("div", style="color:var(--text);font-size:5pt;line-height:6pt;"):
            with tag("span", style="font-weight:bold;"):
                text("Ability Increase: ")
            with tag("span", style="color:var(--meta);"):
                text(slot.ability)

    if has_prereq or has_ability:
        _render_section_rule(doc, stag, c, pl)


def _render_class_line(doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    if not slot.class_line:
        return
    _render_section_rule(doc, stag, c, pl)
    with tag("div", style="color:var(--text);font-size:5pt;line-height:6pt;font-weight:bold;"):
        text(slot.class_line)
    _render_section_rule(doc, stag, c, pl)


def _render_race_line(doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    if not slot.race_line:
        return
    _render_section_rule(doc, stag, c, pl)
    with tag("div", style="color:var(--text);font-size:5pt;line-height:6pt;font-weight:bold;"):
        text(slot.race_line)
    _render_section_rule(doc, stag, c, pl)


def _render_entries(_doc, tag, text, slot: CardSlot) -> None:
    with tag("div", klass="entries", style="padding-top:0.2mm;"):
        for entry in slot.entries:
            if isinstance(entry, TextEntry):
                with tag("p"):
                    text(entry.text)
            elif isinstance(entry, ListEntry):
                with tag("ul"):
                    for item in entry.items:
                        with tag("li"):
                            text(item)


def _render_entries_higher_level(_doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    if not slot.entries_higher_level:
        return
    stag("hr", style=_full_bleed_style(pl, c["border"]))
    with tag("div", klass="material"):
        for entry in slot.entries_higher_level:
            if isinstance(entry, TextEntry):
                with tag("p", style="font-style:italic;"):
                    text("At Higher Levels. ")
                    text(entry.text)
            elif isinstance(entry, ListEntry):
                with tag("ul"):
                    for item in entry.items:
                        with tag("li"):
                            text(item)


def _render_footer(_doc, tag, text, stag, slot: CardSlot, c: dict, pl: float) -> None:
    with tag("div", klass="footer"):
        stag("hr", style=_full_bleed_style(pl, c["border"]))
        with tag("div", klass="footer-text"):
            with tag("span"):
                text(slot.footer)
            if slot.level:
                with tag("span"):
                    text(slot.level)
