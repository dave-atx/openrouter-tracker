"""Pydantic models for OpenRouter free models data."""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ModelPricing(BaseModel):
    """Pricing information for a model."""

    prompt: str
    completion: str
    request: str = "0"
    image: str = "0"


class ModelArchitecture(BaseModel):
    """Model architecture information."""

    modality: str
    input_modalities: list[str]
    output_modalities: list[str]
    tokenizer: str
    instruct_type: str | None = None


class AABenchmarkEntry(BaseModel):
    """Artificial Analysis benchmark entry."""

    agentic_index: float | None = None
    engineering_index: float | None = None
    intelligence_index: float | None = None


class DABenchmarkEntry(BaseModel):
    """Design Arena benchmark entry."""

    arena: str
    category: str
    elo: float
    rank: int
    win_rate: float


class ModelBenchmarks(BaseModel):
    """Third-party benchmark rankings for a model."""

    artificial_analysis: AABenchmarkEntry | None = None
    design_arena: list[DABenchmarkEntry] = []


class ModelReasoning(BaseModel):
    """Reasoning effort configuration."""

    mandatory: bool = False
    default_enabled: bool = False
    supported_efforts: list[str] = []
    default_effort: str | None = None
    supports_max_tokens: bool = False


class TopProviderInfo(BaseModel):
    """Information about the top provider for a model."""

    context_length: int | None = None
    is_moderated: bool
    max_completion_tokens: int | None = None


class ModelLinks(BaseModel):
    """Related API endpoints and resources for a model."""

    details: str


class FreeModel(BaseModel):
    """Free model data from OpenRouter API."""

    id: str
    canonical_slug: str
    name: str
    created: int | str = 0
    description: str
    context_length: int
    architecture: ModelArchitecture
    pricing: ModelPricing
    top_provider: TopProviderInfo
    benchmarks: ModelBenchmarks | None = None
    reasoning: ModelReasoning | None = None
    expiration_date: str | None = None
    knowledge_cutoff: str | None = None
    hugging_face_id: str | None = None
    links: ModelLinks | None = None
    alias_target: dict | None = None
    default_parameters: dict | None = None
    supported_parameters: list[str] = []
    supported_voices: list[str] | None = None
    per_request_limits: dict | None = None

    release_date: datetime = Field(default_factory=lambda: datetime.fromtimestamp(0, tz=UTC))
    engineering_index: float | None = None
    intelligence_index: float | None = None
    is_expired: bool = False
    modalities_badges: list[str] = []
    rank: int = 0
    openrouter_url: str = ""
    three_d_elo: float | None = None
    three_d_win_rate: float | None = None
    three_d_rank: int | None = None
    # Performance metrics from endpoints (aggregated)
    avg_latency_ms: float | None = None
    avg_throughput_tps: float | None = None
    error_rate_pct: float | None = None
    token_volume_24h: int | None = None

    def model_post_init(self, __context, /) -> None:
        """Compute derived fields after initialization."""
        self.release_date = parse_slug_date(self.canonical_slug)

        if self.benchmarks and self.benchmarks.artificial_analysis:
            self.engineering_index = self.benchmarks.artificial_analysis.engineering_index
            self.intelligence_index = self.benchmarks.artificial_analysis.intelligence_index

        self.is_expired = is_expired(self.expiration_date)
        self.modalities_badges = get_modality_badges(self.architecture.input_modalities)

        # OpenRouter model page URL - use model ID with :free suffix
        self.openrouter_url = f"https://openrouter.ai/{self.id}"

        # 3D benchmark from Design Arena
        if self.benchmarks and self.benchmarks.design_arena:
            for entry in self.benchmarks.design_arena:
                if entry.category == "3d":
                    self.three_d_elo = entry.elo
                    self.three_d_win_rate = entry.win_rate
                    self.three_d_rank = entry.rank
                    break


MODALITY_ICONS = {
    "text": "📝 Text",
    "image": "🖼️ Image",
    "video": "🎥 Video",
    "audio": "🔊 Audio",
    "file": "📎 File",
}

MODELS_JSON_PATH = Path(__file__).parent.parent / "models.json"


def get_modality_badges(input_modalities: list[str]) -> list[str]:
    """Convert input modalities to display badges."""
    return [MODALITY_ICONS.get(m, m) for m in input_modalities]


def parse_slug_date(canonical_slug: str) -> datetime:
    """Extract YYYYMMDD from slug like 'org/model-20260616'."""
    import re

    match = re.search(r"-(\d{8})$", canonical_slug)
    if match:
        try:
            return datetime.strptime(match.group(1), "%Y%m%d").replace(tzinfo=UTC)
        except ValueError:
            pass
    return datetime.fromtimestamp(0, tz=UTC)


def is_expired(expiration_date: str | None) -> bool:
    """Check if model has expired."""
    if not expiration_date:
        return False
    try:
        parts = expiration_date.split("-")
        exp = date(int(parts[0]), int(parts[1]), int(parts[2]))
        return exp < datetime.now(UTC).date()
    except (ValueError, IndexError):
        return False


def humanize_tokens(n: int) -> str:
    """Convert token count to human-readable string."""
    if n >= 1_000_000_000_000:
        return f"{n / 1_000_000_000_000:.1f}T"
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def engineering_index_color(engineering_index: float | None) -> str:
    """Get CSS color class for engineering index."""
    if engineering_index is None:
        return "na"
    if engineering_index >= 60:
        return "high"
    if engineering_index >= 40:
        return "medium"
    return "low"


def reasoning_summary(reasoning: ModelReasoning | None) -> str:
    """Generate a brief summary of reasoning capabilities."""
    if not reasoning:
        return "Not specified"
    parts = []
    if reasoning.mandatory:
        parts.append("Mandatory")
    elif reasoning.default_enabled:
        parts.append("Enabled by default")
    else:
        parts.append("Optional")
    if reasoning.supported_efforts:
        efforts = ", ".join(reasoning.supported_efforts)
        parts.append(f"Efforts: {efforts}")
    return "; ".join(parts)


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


def get_fetched_at(path: Path | None = None) -> datetime:
    """Get the fetch timestamp from models.json."""
    path = path or MODELS_JSON_PATH
    if not path.exists():
        return datetime.now(UTC)

    with open(path) as f:
        data = json.load(f)

    fetched_at = data.get("fetched_at")
    if fetched_at:
        try:
            dt = datetime.fromisoformat(fetched_at)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt
        except ValueError:
            pass
    return datetime.now(UTC)


def load_json_file(path: Path) -> Any:
    """Load JSON from a file path, returning empty dict on failure."""
    if not path.exists():
        return {}
    try:
        with open(path) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}
