"""Tests for the HTML generator: New this week section + synced time markup."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.generate_html import (
    DOCS_DIR,
    get_last_updated,
    get_new_this_week,
)
from src.models import (
    FreeModel,
    ModelArchitecture,
    ModelPricing,
    TopProviderInfo,
    engineering_index_color,
    humanize_tokens,
    reasoning_summary,
)

TEMPLATES_DIR = Path(__file__).parent.parent / "src" / "templates"


def _make_model(
    slug: str,
    name: str | None = None,
    *,
    engineering_index: float | None = 50.0,
    rank: int = 1,
    expired: bool = False,
) -> FreeModel:
    return FreeModel(
        id=f"openai/{slug}",
        canonical_slug=slug,
        name=name or slug,
        description="test",
        context_length=128_000,
        architecture=ModelArchitecture(
            modality="text->text",
            input_modalities=["text"],
            output_modalities=["text"],
            tokenizer="GPT",
        ),
        pricing=ModelPricing(prompt="0", completion="0"),
        top_provider=TopProviderInfo(is_moderated=False),
        expiration_date="2000-01-01" if expired else None,
        benchmarks=None,
        rank=rank,
    )


def _fresh_slug(days_ago: int) -> str:
    dt = datetime.now(UTC) - timedelta(days=days_ago)
    return f"vendor/test-{dt.strftime('%Y%m%d')}"


def _render(**ctx) -> str:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html", "xml"]),
    )
    env.filters["humanize_tokens"] = humanize_tokens
    env.filters["engineering_index_color"] = engineering_index_color
    env.filters["reasoning_summary"] = reasoning_summary
    env.globals["engineering_index_color"] = engineering_index_color
    defaults: dict = {
        "models": [],
        "last_updated": "Unknown",
        "last_updated_iso": "",
        "total_count": 0,
        "new_this_week": [],
        "new_this_week_total": 0,
        "new_this_week_hidden": 0,
        "github_username": "dave-atx",
        "repo_name": "openrouter-tracker",
        "modality_list": ["text"],
        "modality_labels": {"text": "Text"},
    }
    defaults.update(ctx)
    return env.get_template("index.html.j2").render(**defaults)


class TestGetNewThisWeek:
    def test_includes_recent_models(self) -> None:
        m1 = _make_model(_fresh_slug(days_ago=1))
        m2 = _make_model(_fresh_slug(days_ago=6))
        old = _make_model(_fresh_slug(days_ago=30))
        result = get_new_this_week([m1, old, m2])
        ids = [m.id for m in result]
        assert m1.id in ids
        assert m2.id in ids
        assert old.id not in ids

    def test_excludes_epoch_sentinel(self) -> None:
        no_date = _make_model("vendor/no-date-here")
        result = get_new_this_week([no_date])
        assert result == []

    def test_sorted_by_rank(self) -> None:
        m_low = _make_model(_fresh_slug(days_ago=1), rank=10)
        m_high = _make_model(_fresh_slug(days_ago=2), rank=3)
        m_mid = _make_model(_fresh_slug(days_ago=3), rank=7)
        result = get_new_this_week([m_low, m_high, m_mid])
        assert [m.rank for m in result] == [3, 7, 10]

    def test_empty_input(self) -> None:
        assert get_new_this_week([]) == []


class TestGetLastUpdated:
    def test_missing_file_returns_unknown(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("src.generate_html.MODELS_JSON_PATH", Path("/nonexistent.json"))
        human, iso = get_last_updated()
        assert human == "Unknown"
        assert iso == ""

    def test_parses_iso_timestamp(self, tmp_path: Path) -> None:
        path = tmp_path / "models.json"
        path.write_text('{"fetched_at": "2026-09-07T06:00:00+00:00"}')
        import src.generate_html as gen

        monkey = pytest.MonkeyPatch()
        monkey.setattr(gen, "MODELS_JSON_PATH", path)
        try:
            human, iso = gen.get_last_updated()
        finally:
            monkey.undo()
        assert "UTC" in human
        assert iso == "2026-09-07T06:00:00Z"


class TestTemplateRendersNewThisWeekSection:
    def test_section_present_when_empty(self) -> None:
        html = _render()
        assert 'class="new-this-week"' in html
        assert "New this week" in html
        assert "Nothing new this week." in html

    def test_section_renders_models(self) -> None:
        m1 = _make_model(_fresh_slug(days_ago=1), name="Fresh A")
        m2 = _make_model(_fresh_slug(days_ago=2), name="Fresh B")
        html = _render(
            new_this_week=[m1, m2],
            new_this_week_total=2,
            new_this_week_hidden=0,
        )
        assert "Nothing new this week." not in html
        assert 'class="new-this-week-grid"' in html
        assert "Fresh A" in html
        assert "Fresh B" in html
        assert "2 added" in html

    def test_section_shows_more_link_when_truncated(self) -> None:
        models = [_make_model(_fresh_slug(days_ago=i), name=f"M{i}", rank=i + 1) for i in range(8)]
        html = _render(
            new_this_week=models[:6],
            new_this_week_total=8,
            new_this_week_hidden=2,
        )
        assert "+2 more" in html

    def test_section_present_above_browser(self) -> None:
        html = _render()
        new_pos = html.find('class="new-this-week"')
        browser_pos = html.find('class="browser"')
        assert 0 <= new_pos < browser_pos


class TestSyncedTimeMarkup:
    def test_emits_time_element_with_iso(self) -> None:
        html = _render(
            last_updated="September 07, 2026 at 06:00 UTC",
            last_updated_iso="2026-09-07T06:00:00Z",
        )
        assert 'id="synced-at"' in html
        assert 'datetime="2026-09-07T06:00:00Z"' in html
        assert "September 07, 2026" in html

    def test_falls_back_when_iso_missing(self) -> None:
        html = _render(last_updated="Unknown", last_updated_iso="")
        assert 'id="synced-at"' in html
        assert 'datetime=""' in html

    def test_includes_localization_script(self) -> None:
        html = _render()
        assert "synced-at" in html
        assert (
            "toLocaleDateString" in html or "toLocaleString" in html or "toLocaleTimeString" in html
        )


def test_docs_dir_path() -> None:
    assert DOCS_DIR.name == "docs"
