"""CLI entry point for ttrpg-cards."""

from __future__ import annotations

import click

from .data_loader import (
    load_spells,
    get_sources,
    get_classes,
    load_feats,
    get_feat_sources,
    load_class_features,
    get_feature_sources,
    get_feature_classes,
    load_racial_features,
    get_racial_feature_sources,
    get_races,
)
from .generator import (
    generate_spells,
    generate_feats,
    generate_class_features,
    generate_racial_features,
)
from .models import CardSize
from .config import find_config, load_config


def _load_user_config(config_path: str | None) -> dict | None:
    """Find and load TOML config, returning None if none found."""
    found = find_config(config_path)
    if found:
        return load_config(found)
    if config_path:
        print(f"Warning: config file not found: {config_path}")
    return None


def get_available_sizes() -> list[CardSize]:
    return list(CardSize)


def _get_data_dir(
    ctx: click.Context, param: click.Parameter, value: str | None
) -> str | None:
    """Resolve data directory path."""
    if value:
        return value
    return None


@click.group(invoke_without_command=True)
@click.option(
    "--data-dir",
    type=click.Path(exists=False),
    callback=_get_data_dir,
    help="Path to 5etools spell data directory",
)
@click.pass_context
def main(ctx: click.Context, data_dir: str | None) -> None:
    """TTRPG Cards — spell card generator."""
    ctx.ensure_object(dict)
    ctx.obj["data_dir"] = data_dir

    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@main.command()
@click.pass_context
def info(ctx: click.Context) -> None:
    """Show data statistics (sources, classes, feats)."""
    data_dir = ctx.obj.get("data_dir")
    spells = load_spells(data_dir)
    print(f"Total spells: {len(spells)}")
    print()

    print("By source:")
    for src, count in sorted(get_sources(spells).items(), key=lambda x: -x[1]):
        print(f"  {src}: {count}")

    print()
    print("By class:")
    for cls, count in sorted(get_classes(spells).items(), key=lambda x: -x[1]):
        print(f"  {cls}: {count}")

    print()
    feats = load_feats(data_dir)
    print(f"Total feats: {len(feats)}")
    if feats:
        print()
        print("By source:")
        for src, count in sorted(get_feat_sources(feats).items(), key=lambda x: -x[1]):
            print(f"  {src}: {count}")

    print()
    features = load_class_features(data_dir)
    print(f"Total class features: {len(features)}")
    if features:
        print()
        print("By source:")
        for src, count in sorted(
            get_feature_sources(features).items(), key=lambda x: -x[1]
        ):
            print(f"  {src}: {count}")
        print()
        print("By class:")
        for cls, count in sorted(
            get_feature_classes(features).items(), key=lambda x: -x[1]
        ):
            print(f"  {cls}: {count}")

    print()
    racial_features = load_racial_features(data_dir)
    print(f"Total racial features: {len(racial_features)}")
    if racial_features:
        print()
        print("By source:")
        for src, count in sorted(
            get_racial_feature_sources(racial_features).items(), key=lambda x: -x[1]
        ):
            print(f"  {src}: {count}")
        print()
        print("By race:")
        for race, count in sorted(
            get_races(racial_features).items(), key=lambda x: -x[1]
        ):
            print(f"  {race}: {count}")


@main.command()
@click.option(
    "-s",
    "--size",
    "size",
    type=click.Choice([s.value for s in get_available_sizes()]),
    default="mtg",
    help="Card size (default: mtg)",
)
@click.option(
    "--source",
    type=str,
    default=None,
    help="Filter by source abbreviation (e.g. PHB)",
)
@click.option(
    "--class",
    "spell_class",
    type=str,
    default=None,
    help="Filter by class name (e.g. Wizard, Paladin)",
)
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(),
    default="cards",
    help="Output directory for generated files",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print what would be done without writing files",
)
@click.option(
    "--skip-overflow",
    is_flag=True,
    help="Drop spells that overflow one MTG card instead of splitting",
)
@click.option(
    "--font-size",
    type=float,
    default=None,
    help="Global font size override (pt); skips dynamic sizing",
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=False),
    default=None,
    help="Path to TOML config file (default: ttrpg-cards.toml in cwd)",
)
@click.pass_context
def spells(
    ctx: click.Context,
    size: str,
    source: str | None,
    spell_class: str | None,
    output_dir: str,
    dry_run: bool,
    skip_overflow: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate spell cards as a single PDF."""
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_spells(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        spell_class=spell_class,
        dry_run=dry_run,
        skip_overflow=skip_overflow,
        config=cfg,
        cli_font_size=font_size,
    )

    if result:
        click.echo()
        click.echo(f"Done — {len(result)} spell(s).")


@main.command()
@click.option(
    "-s",
    "--size",
    "size",
    type=click.Choice([s.value for s in get_available_sizes()]),
    default="mtg",
    help="Card size (default: mtg)",
)
@click.option(
    "--source",
    type=str,
    default=None,
    help="Filter by source abbreviation (e.g. PHB)",
)
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(),
    default="cards",
    help="Output directory for generated files",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print what would be done without writing files",
)
@click.option(
    "--font-size",
    type=float,
    default=None,
    help="Global font size override (pt); skips dynamic sizing",
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=False),
    default=None,
    help="Path to TOML config file (default: ttrpg-cards.toml in cwd)",
)
@click.pass_context
def feats(
    ctx: click.Context,
    size: str,
    source: str | None,
    output_dir: str,
    dry_run: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate feat cards as a single PDF."""
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_feats(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        dry_run=dry_run,
        config=cfg,
        cli_font_size=font_size,
    )

    if result:
        click.echo()
        click.echo(f"Done — {len(result)} feat(s).")


@main.command()
@click.option(
    "-s",
    "--size",
    "size",
    type=click.Choice([s.value for s in get_available_sizes()]),
    default="mtg",
    help="Card size (default: mtg)",
)
@click.option(
    "--source",
    type=str,
    default=None,
    help="Filter by source abbreviation (e.g. PHB)",
)
@click.option(
    "--class",
    "class_name",
    type=str,
    default=None,
    help="Filter by class name (e.g. Wizard, Paladin)",
)
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(),
    default="cards",
    help="Output directory for generated files",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print what would be done without writing files",
)
@click.option(
    "--font-size",
    type=float,
    default=None,
    help="Global font size override (pt); skips dynamic sizing",
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=False),
    default=None,
    help="Path to TOML config file (default: ttrpg-cards.toml in cwd)",
)
@click.pass_context
def features(
    ctx: click.Context,
    size: str,
    source: str | None,
    class_name: str | None,
    output_dir: str,
    dry_run: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate class feature cards as a single PDF."""
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_class_features(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        class_name=class_name,
        dry_run=dry_run,
        config=cfg,
        cli_font_size=font_size,
    )

    if result:
        click.echo()
        click.echo(f"Done — {len(result)} class feature(s).")


@main.command()
@click.option(
    "-s",
    "--size",
    "size",
    type=click.Choice([s.value for s in get_available_sizes()]),
    default="mtg",
    help="Card size (default: mtg)",
)
@click.option(
    "--source",
    type=str,
    default=None,
    help="Filter by source abbreviation (e.g. PHB)",
)
@click.option(
    "--race",
    "race_name",
    type=str,
    default=None,
    help="Filter by race name (e.g. Elf, Dwarf)",
)
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(),
    default="cards",
    help="Output directory for generated files",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print what would be done without writing files",
)
@click.option(
    "--font-size",
    type=float,
    default=None,
    help="Global font size override (pt); skips dynamic sizing",
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=False),
    default=None,
    help="Path to TOML config file (default: ttrpg-cards.toml in cwd)",
)
@click.pass_context
def racial_features(
    ctx: click.Context,
    size: str,
    source: str | None,
    race_name: str | None,
    output_dir: str,
    dry_run: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate racial feature cards as a single PDF."""
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_racial_features(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        race_name=race_name,
        dry_run=dry_run,
        config=cfg,
        cli_font_size=font_size,
    )

    if result:
        click.echo()
        click.echo(f"Done — {len(result)} racial feature(s).")


if __name__ == "__main__":
    main()
