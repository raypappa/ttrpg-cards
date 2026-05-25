# Config-driven font size & card splitting

## Motivation

Dynamic font-size estimation (`pick_font_size()`) doesn't always match WeasyPrint's actual rendering, causing overflow or wasted space. Continuation cards all use the same font size regardless of how much text they hold. No way for users to override per-card or globally.

## CLI changes

All four commands (`spells`, `feats`, `features`, `racial_features`):

| New flag | Type | Description |
|---|---|---|
| `--font-size` | `float` | Global font override (pt) — skips dynamic `pick_font_size()` |
| `--config` | `path` | Path to config TOML; auto-discovers `ttrpg-cards.toml` in cwd if omitted |

`--skip-overflow` stays exactly as-is (no change).

## Config file — `ttrpg-cards.toml`

```toml
[defaults]
font_size = 7.0

[cards.spells.PHB]
Fireball = { font_size = 6.5, split_after = ["At Higher Levels"] }
"Acid Splash" = { font_size = 8.0 }
Bless = { max_cards = 1 }

[cards.spells.XPHB]
Wish = { split_after = ["Material Components", "At Higher Levels"] }

[cards.feats.PHB]
Alert = { font_size = 7.5 }

[cards.features.PHB.Fighter]
"Action Surge" = { font_size = 6.0 }
```

### Path hierarchy

`cards.{type}.{source}.{Name}` where:

| Type segment | Source |
|---|---|
| `spells` | Source abbreviation (PHB, XPHB, etc.) |
| `feats` | Source abbreviation |
| `features` | Source abbreviation |
| `racial_features` | Source abbreviation |

Keys with spaces must be quoted (`"Acid Splash"`). Keys without spaces can be bare.

### Per-card fields

| Field | Type | Description |
|---|---|---|
| `font_size` | `float` | Override font in pt. `baselineskip = font_size + 1.0` |
| `split_after` | `list[str]` | Substring match against all entry text (paragraphs + list items). Matched entry is the **last** on the current card |
| `max_cards` | `int` | Max cards; `1` = never split (like `--skip-overflow` per-card) |

### Priority

```
CLI --font-size  >  per-card TOML font_size  >  TOML [defaults] font_size  >  dynamic auto
```

CLI `--font-size` overrides everything. Per-card settings take effect only when no CLI flag is given.

## Implementation

| File | Action | What |
|---|---|---|
| `src/ttrpg_cards/config.py` | **NEW** | `find_config()` (cwd scan), `load_config()` (tomllib parse), `resolve_card_config()` (merge CLI + per-card + defaults) |
| `src/ttrpg_cards/cli.py` | **MODIFY** | Add `--font-size`, `--config` to all 4 commands; pass resolved config to `generate_*()` |
| `src/ttrpg_cards/generator.py` | **MODIFY** | `_split_entries()` gets `forced_split_strings: list[str] \| None` — scans all text for substring matches, inserts card breaks after matched entries; `_slots_for_spell()`/`_slots_for_feat()` etc. accept optional `font_pt` override, skip `pick_font_size()` when set |
| `src/ttrpg_cards/renderer/layout.py` | **minor** | Export `baselineskip_for(font_pt: float) -> float` helper |

### `_split_entries()` forced-split logic

1. If `forced_split_strings` set, scan all `TextEntry.text` + `ListEntry.items` for substring matches
2. For each match (first match per entry), record its entry index
3. Split entries into groups at those boundaries (matched entry stays on current card as its last entry)
4. Run existing auto-fit splitting independently within each group
5. Matches inside `ListEntry` items → the entire `ListEntry` is the split boundary

### `max_cards` enforcement

After splitting, if chunks > `max_cards`, merge remaining entries into the last card and log a warning. For `max_cards = 1`, skip the card entirely (same behavior as `--skip-overflow`).

### TOML library

Python 3.11+ has `tomllib` built-in — no extra dependency needed.
