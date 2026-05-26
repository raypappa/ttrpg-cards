"""CLI entry point for ttrpg-cards."""

from __future__ import annotations

import click

from .config import find_config, load_config
from .data_loader import (
    get_classes,
    get_feat_sources,
    get_feature_classes,
    get_feature_sources,
    get_races,
    get_racial_feature_sources,
    get_sources,
    load_class_features,
    load_feats,
    load_racial_features,
    load_spells,
)
from .generator import (
    generate_class_features,
    generate_feats,
    generate_racial_features,
    generate_spells,
)
from .models import CardSize


def _load_user_config(config_path: str | None) -> dict | None:
    """Find and load TOML config, returning None if none found."""
    found = find_config(config_path)
    if found:
        return load_config(found)
    if config_path:
        pass
    return None


def get_available_sizes() -> list[CardSize]:
    return list(CardSize)


def _get_data_dir(_ctx: click.Context, _param: click.Parameter, value: str | None) -> str | None:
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

    for _src, _count in sorted(get_sources(spells).items(), key=lambda x: -x[1]):
        pass

    for _cls, _count in sorted(get_classes(spells).items(), key=lambda x: -x[1]):
        pass

    feats = load_feats(data_dir)
    if feats:
        for _src, _count in sorted(get_feat_sources(feats).items(), key=lambda x: -x[1]):
            pass

    features = load_class_features(data_dir)
    if features:
        for _src, _count in sorted(get_feature_sources(features).items(), key=lambda x: -x[1]):
            pass
        for _cls, _count in sorted(get_feature_classes(features).items(), key=lambda x: -x[1]):
            pass

    racial_features = load_racial_features(data_dir)
    if racial_features:
        for _src, _count in sorted(
            get_racial_feature_sources(racial_features).items(), key=lambda x: -x[1]
        ):
            pass
        for _race, _count in sorted(get_races(racial_features).items(), key=lambda x: -x[1]):
            pass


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
    "--splits-only",
    is_flag=True,
    help="Only include cards that were split across multiple cards",
)
@click.option(
    "--no-splits",
    is_flag=True,
    help="Exclude cards that would split across multiple cards",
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
    splits_only: bool,
    no_splits: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate spell cards as a single PDF."""
    if splits_only and size != "3x5":
        _err = "--splits-only is only valid when --size is 3x5"
        raise click.UsageError(_err)
    if no_splits and size != "mtg":
        _err = "--no-splits is only valid when --size is mtg"
        raise click.UsageError(_err)
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_spells(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        spell_class=spell_class,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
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
    "--splits-only",
    is_flag=True,
    help="Only include cards that were split across multiple cards",
)
@click.option(
    "--no-splits",
    is_flag=True,
    help="Exclude cards that would split across multiple cards",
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
    splits_only: bool,
    no_splits: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate feat cards as a single PDF."""
    if splits_only and size != "3x5":
        _err = "--splits-only is only valid when --size is 3x5"
        raise click.UsageError(_err)
    if no_splits and size != "mtg":
        _err = "--no-splits is only valid when --size is mtg"
        raise click.UsageError(_err)
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_feats(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
        config=cfg,
        cli_font_size=font_size,
    )

    if result:
        click.echo()
        click.echo(f"Done — {len(result)} feat(s).")


@main.command("class-features")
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
    "--splits-only",
    is_flag=True,
    help="Only include cards that were split across multiple cards",
)
@click.option(
    "--no-splits",
    is_flag=True,
    help="Exclude cards that would split across multiple cards",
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
def class_features(
    ctx: click.Context,
    size: str,
    source: str | None,
    class_name: str | None,
    output_dir: str,
    dry_run: bool,
    splits_only: bool,
    no_splits: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate class feature cards as a single PDF."""
    if splits_only and size != "3x5":
        _err = "--splits-only is only valid when --size is 3x5"
        raise click.UsageError(_err)
    if no_splits and size != "mtg":
        _err = "--no-splits is only valid when --size is mtg"
        raise click.UsageError(_err)
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_class_features(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        class_name=class_name,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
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
    "--splits-only",
    is_flag=True,
    help="Only include cards that were split across multiple cards",
)
@click.option(
    "--no-splits",
    is_flag=True,
    help="Exclude cards that would split across multiple cards",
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
    splits_only: bool,
    no_splits: bool,
    font_size: float | None,
    config_path: str | None,
) -> None:
    """Generate racial feature cards as a single PDF."""
    if splits_only and size != "3x5":
        _err = "--splits-only is only valid when --size is 3x5"
        raise click.UsageError(_err)
    if no_splits and size != "mtg":
        _err = "--no-splits is only valid when --size is mtg"
        raise click.UsageError(_err)
    card_size = CardSize(size)
    cfg = _load_user_config(config_path)

    result = generate_racial_features(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        race_name=race_name,
        dry_run=dry_run,
        splits_only=splits_only,
        no_splits=no_splits,
        config=cfg,
        cli_font_size=font_size,
    )

    if result:
        click.echo()
        click.echo(f"Done — {len(result)} racial feature(s).")


if __name__ == "__main__":
    main()
