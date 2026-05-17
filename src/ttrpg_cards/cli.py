"""CLI entry point for ttrpg-cards."""

from __future__ import annotations

import click

from .data_loader import load_spells, get_sources, get_casting_times, get_levels
from .generator import generate_spells, generate_pages
from .models import CardSize
from .templates import get_available_sizes


def _get_data_dir(ctx: click.Context, param: click.Parameter, value: str | None) -> str | None:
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
    """Show data statistics (sources, levels, casting times)."""
    data_dir = ctx.obj.get("data_dir")
    spells = load_spells(data_dir)
    print(f"Total spells: {len(spells)}")
    print()

    print("By source:")
    for src, count in sorted(get_sources(spells).items(), key=lambda x: -x[1]):
        print(f"  {src}: {count}")

    print()
    print("By level:")
    for lvl, count in sorted(get_levels(spells).items()):
        level_name = "Cantrip" if lvl == 0 else f"Level {lvl}"
        print(f"  {level_name}: {count}")

    print()
    print("By casting time:")
    for ct, count in sorted(get_casting_times(spells).items(), key=lambda x: -x[1]):
        print(f"  {ct}: {count}")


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
    "--level",
    type=int,
    default=None,
    help="Filter by spell level (0-9)",
)
@click.option(
    "--casting-time",
    "casting_time",
    type=str,
    default=None,
    help="Filter by casting time (e.g. action, bonus, reaction)",
)
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(),
    default="cards",
    help="Output directory for .tex files",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print what would be done without writing files",
)
@click.pass_context
def spells(
    ctx: click.Context,
    size: str,
    source: str | None,
    level: int | None,
    casting_time: str | None,
    output_dir: str,
    dry_run: bool,
) -> None:
    """Generate spell cards grouped by level."""
    card_size = CardSize(size)

    generated = generate_spells(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        level=level,
        casting_time=casting_time,
        dry_run=dry_run,
    )

    if generated:
        click.echo()
        click.echo(f"Generated {len(generated)} card(s).")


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
    "--level",
    type=int,
    default=None,
    help="Filter by spell level (0-9)",
)
@click.option(
    "--casting-time",
    "casting_time",
    type=str,
    default=None,
    help="Filter by casting time (e.g. action, bonus, reaction)",
)
@click.option(
    "--school",
    type=str,
    default=None,
    help="Filter by school abbreviation (e.g. C for Conjuration)",
)
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(),
    default="cards",
    help="Output directory for .tex page files",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Print what would be done without writing files",
)
@click.pass_context
def pages(
    ctx: click.Context,
    size: str,
    source: str | None,
    level: int | None,
    casting_time: str | None,
    school: str | None,
    output_dir: str,
    dry_run: bool,
) -> None:
    """Generate multi-card page layouts (8 MTG or 4 3×5 per page)."""
    card_size = CardSize(size)

    generated = generate_pages(
        data_dir=ctx.obj.get("data_dir"),
        output_dir=output_dir,
        size=card_size,
        source=source,
        level=level,
        casting_time=casting_time,
        school=school,
        dry_run=dry_run,
    )

    if generated:
        click.echo()
        click.echo(f"Generated {len(generated)} card references across page files.")


if __name__ == "__main__":
    main()
