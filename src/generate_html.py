"""Generate HTML page from models data."""

import json
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.models import FreeModel, coding_index_color, humanize_tokens, reasoning_summary

NEW_WINDOW_DAYS = 7
MAX_NEW_SHOWN = 6
EPOCH = datetime.fromtimestamp(0, tz=UTC)

TEMPLATES_DIR = Path(__file__).parent / "templates"
ASSETS_DIR = TEMPLATES_DIR / "assets"
DOCS_DIR = Path(__file__).parent.parent / "docs"
MODELS_JSON_PATH = Path(__file__).parent.parent / "models.json"

MODALITY_LABELS = {
    "text": "Text",
    "image": "Image",
    "video": "Video",
    "audio": "Audio",
    "file": "File",
}
MODALITY_ORDER = ["text", "image", "video", "audio", "file"]


def modalities_present(models: list[FreeModel]) -> list[str]:
    """Distinct input modalities across all models, in canonical display order."""
    seen = {m for model in models for m in model.architecture.input_modalities}
    return [m for m in MODALITY_ORDER if m in seen]


def load_models() -> list[FreeModel]:
    """Load models from models.json."""
    if not MODELS_JSON_PATH.exists():
        return []

    with open(MODELS_JSON_PATH) as f:
        data = json.load(f)

    models = []
    for m in data.get("models", []):
        model = FreeModel(**m)
        models.append(model)
    return models


def get_last_updated() -> tuple[str, str]:
    """Return (human-readable UTC string, ISO-8601 UTC string) for the sync time."""
    if not MODELS_JSON_PATH.exists():
        return "Unknown", ""

    with open(MODELS_JSON_PATH) as f:
        data = json.load(f)

    fetched_at = data.get("fetched_at")
    if fetched_at:
        try:
            dt = datetime.fromisoformat(fetched_at)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt.strftime("%B %d, %Y at %H:%M UTC"), dt.astimezone(UTC).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        except ValueError:
            pass
    return "Unknown", ""


def get_new_this_week(models: list[FreeModel]) -> list[FreeModel]:
    """Return models released within the last NEW_WINDOW_DAYS, sorted by rank."""
    cutoff = datetime.now(UTC) - timedelta(days=NEW_WINDOW_DAYS)
    fresh = [m for m in models if m.release_date >= cutoff and m.release_date > EPOCH]
    fresh.sort(key=lambda m: m.rank)
    return fresh


def main() -> None:
    """Generate index.html from template."""
    models = load_models()
    last_updated_human, last_updated_iso = get_last_updated()
    new_this_week = get_new_this_week(models)
    shown_new = new_this_week[:MAX_NEW_SHOWN]
    hidden_new_count = max(0, len(new_this_week) - len(shown_new))

    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html", "xml"]),
    )

    # Add custom filters and globals
    env.filters["humanize_tokens"] = humanize_tokens
    env.filters["coding_index_color"] = coding_index_color
    env.filters["reasoning_summary"] = reasoning_summary
    env.globals["coding_index_color"] = coding_index_color

    template = env.get_template("index.html.j2")

    html = template.render(
        models=models,
        last_updated=last_updated_human,
        last_updated_iso=last_updated_iso,
        total_count=len(models),
        new_this_week=shown_new,
        new_this_week_total=len(new_this_week),
        new_this_week_hidden=hidden_new_count,
        github_username="dave-atx",
        repo_name="openrouter-tracker",
        modality_list=modalities_present(models),
        modality_labels=MODALITY_LABELS,
    )

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    output_path = DOCS_DIR / "index.html"
    with open(output_path, "w") as f:
        f.write(html)

    if ASSETS_DIR.exists():
        shutil.copytree(ASSETS_DIR, DOCS_DIR / "assets", dirs_exist_ok=True)

    print(f"Generated {output_path} with {len(models)} models")


if __name__ == "__main__":
    main()
