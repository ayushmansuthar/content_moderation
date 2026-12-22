#!/usr/bin/env python3
"""CLI entry point for Approach 2 (hybrid) POC.

What this script does (in order):
  1. Load settings from .env
  2. Load ContentItems from samples/sample_items.json
  3. Run Approach2Pipeline (Layer 1 free+rules → Layer 2 selective Haiku)
  4. Print a Rich table
  5. Write output/results.json

Start here when exploring, then open:
  ARCHITECTURE.md  → big-picture flow
  moderation/pipeline.py  → hybrid routing logic
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from moderation.config import ROOT, get_settings
from moderation.models import ContentItem, ContentType, Decision, ModerationResult
from moderation.pipeline import Approach2Pipeline

console = Console()


def load_items(path: Path) -> list[ContentItem]:
    """Parse sample JSON and turn each row into a ContentItem."""
    data = json.loads(path.read_text(encoding="utf-8"))
    items: list[ContentItem] = []
    for row in data:
        # Resolve relative media paths against this POC folder
        fp = row.get("file_path")
        if fp and not Path(fp).is_absolute():
            row = {**row, "file_path": str((ROOT / fp).resolve())}
        items.append(ContentItem(**row))
    return items


MEDIA_TYPES = {
    ".mp4": ContentType.VIDEO, ".mov": ContentType.VIDEO, ".mkv": ContentType.VIDEO,
    ".webm": ContentType.VIDEO, ".avi": ContentType.VIDEO,
    ".jpg": ContentType.IMAGE, ".jpeg": ContentType.IMAGE, ".png": ContentType.IMAGE,
    ".webp": ContentType.IMAGE, ".gif": ContentType.IMAGE,
    ".wav": ContentType.AUDIO, ".mp3": ContentType.AUDIO, ".m4a": ContentType.AUDIO,
    ".ogg": ContentType.AUDIO,
}


def scan_media_dir(folder: Path) -> list[ContentItem]:
    """One ContentItem per supported media file under `folder`; id = relative path without extension."""
    return [
        ContentItem(
            id=p.relative_to(folder).with_suffix("").as_posix(),
            content_type=MEDIA_TYPES[p.suffix.lower()],
            file_path=str(p),
        )
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p.suffix.lower() in MEDIA_TYPES
    ]


@click.command()
@click.option(
    "--samples",
    type=click.Path(path_type=Path),
    default=ROOT / "samples" / "sample_items.json",
    help="JSON list of ContentItem objects",
)
@click.option(
    "--out",
    type=click.Path(path_type=Path),
    default=ROOT / "output" / "results.json",
    help="Where to write full ModerationResult JSON",
)
@click.option(
    "--media-dir",
    type=click.Path(path_type=Path, exists=True, file_okay=False),
    default=None,
    help="Moderate every media file in this folder instead of --samples",
)
@click.option("--item-id", multiple=True, help="Run only this sample id (repeatable)")
def main(samples: Path, out: Path, media_dir: Path | None, item_id: tuple[str, ...]) -> None:
    # ----- 1) Config -----
    settings = get_settings()
    console.print(
        f"[bold]Approach 2 POC[/bold] | mode={settings.mode} | "
        f"OpenAI={'set' if settings.openai_api_key else 'mock'} | "
        f"Anthropic={'set' if settings.anthropic_api_key else 'mock'}"
    )

    # ----- 2) Load samples (optionally filter by --item-id) -----
    items = scan_media_dir(media_dir) if media_dir else load_items(samples)
    if item_id:
        items = [i for i in items if i.id in item_id]
        if not items:
            console.print(f"[red]No item with id in {list(item_id)}[/red]")
            sys.exit(1)

    # ----- 3) Hybrid pipeline -----
    pipe = Approach2Pipeline(settings)
    results = []
    for item in items:
        console.print(f"[dim]Running {item.id} ({item.content_type.value})…[/dim]")
        try:
            results.append(pipe.run(item))
        except Exception as exc:
            console.print(f"[red]{item.id} failed: {exc}[/red]")
            results.append(
                ModerationResult(
                    item_id=item.id,
                    content_type=item.content_type or ContentType.VIDEO,
                    approach=pipe.name,
                    decision=Decision.NEEDS_REVIEW,
                    flagged=True,
                    reasons=[f"Pipeline error: {exc}"],
                    layers=["error"],
                )
            )

    # ----- 4) Console table -----
    table = Table(title="Approach 2 — Hybrid", show_lines=True)
    table.add_column("ID", style="cyan")
    table.add_column("Type")
    table.add_column("Decision")
    table.add_column("Haiku")   # Layer 2 ran?
    table.add_column("Layers")  # openai → local_rules → haiku_routed …
    table.add_column("Reasons")

    for r in results:
        color = {
            "allow": "green",
            "flag": "yellow",
            "block": "red",
            "escalate": "magenta",
            "needs_review": "magenta",
        }.get(r.decision.value, "white")
        table.add_row(
            r.item_id,
            r.content_type.value,
            f"[{color}]{r.decision.value}[/{color}]",
            "yes" if r.routed_to_haiku else "no",
            ", ".join(r.layers[:4]) + ("…" if len(r.layers) > 4 else ""),
            "; ".join(r.reasons)[:80],
        )
    console.print(table)

    blocked = sum(1 for r in results if r.decision.value == "block")
    flagged = sum(1 for r in results if r.decision.value == "flag")
    haiku = sum(1 for r in results if r.routed_to_haiku)
    console.print(
        f"  → {len(results)} items | block={blocked} flag={flagged} haiku_routed={haiku}\n"
    )

    # ----- 5) Save JSON -----
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "approach": "2_hybrid",
        "mode": settings.mode,
        "results": [r.model_dump(mode="json") for r in results],
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    console.print(f"[dim]Wrote {out}[/dim]")


if __name__ == "__main__":
    main()