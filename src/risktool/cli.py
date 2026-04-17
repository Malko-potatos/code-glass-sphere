"""Command-line entry point.

    risktool analyze <git-repo> --base main --head HEAD

The CLI is a thin shell over :mod:`risktool.pipeline` so downstream tools can
call the same code path programmatically.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click
from rich.console import Console

from risktool import __version__
from risktool.config import Config
from risktool.pipeline import run
from risktool.report.renderer import render_json, render_terminal


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="risktool")
def main() -> None:
    """Graph-based code change risk analysis (local-first)."""


@main.command()
@click.argument("repo", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--base", default="main", show_default=True, help="Base ref.")
@click.option("--head", default="HEAD", show_default=True, help="Head ref.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["terminal", "json"], case_sensitive=False),
    default="terminal",
    show_default=True,
)
@click.option("--top", "top_n", default=10, show_default=True, help="How many risky nodes to show.")
@click.option("--council/--no-council", default=False, help="Enable the multi-perspective council.")
@click.option(
    "--propagation",
    type=click.Choice(["bfs", "pagerank"], case_sensitive=False),
    default=None,
    help="Override config propagation strategy.",
)
def analyze(
    repo: Path,
    base: str,
    head: str,
    output_format: str,
    top_n: int,
    council: bool,
    propagation: str | None,
) -> None:
    """Analyze ``repo`` at range ``base..head`` and print a risk report."""
    console = Console()
    cfg = Config.load(repo)
    cfg.top_n = top_n
    cfg.council.enabled = council
    if propagation:
        cfg.propagation = propagation.lower()

    result = run(repo, base, head, cfg)

    for warn in result.warnings:
        console.print(f"[yellow]warning:[/yellow] {warn}")

    if output_format.lower() == "json":
        click.echo(
            render_json(
                result.scored,
                result.council,
                meta={
                    "repo": str(repo),
                    "base": base,
                    "head": head,
                    "propagation": cfg.propagation,
                    "version": __version__,
                },
            )
        )
        return

    render_terminal(result.scored, result.council, top_n=top_n, console=console)
    if not result.scored:
        console.print(
            "[dim]No scored nodes yet. Implement the call-graph / diff parser "
            "stubs to see results.[/dim]"
        )


if __name__ == "__main__":
    sys.exit(main())
