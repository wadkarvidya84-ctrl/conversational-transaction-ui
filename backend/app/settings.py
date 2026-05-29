from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppSettings:
    app_name: str
    llm_provider: str
    adk_model: str
    debug_logging: bool
    google_api_key_present: bool
    openai_api_key_present: bool
    allow_fallback_model: bool
    llm_turn_timeout_seconds: int
    followup_turn_timeout_seconds: int
    llm_eval_mode: str
    search_phase_delay_ms: int
    redis_url: str
    redis_ttl_seconds: int
    require_redis: bool

    @property
    def model_provider(self) -> str:
        provider = self.llm_provider.strip().lower()
        if provider in {"google", "openai", "local"}:
            return provider
        if self.adk_model.startswith("openai/"):
            return "openai"
        if self.adk_model.startswith(("ollama/", "ollama_chat/")):
            return "local"
        return "google"

    @property
    def llm_enabled(self) -> bool:
        if self.model_provider == "openai":
            return self.openai_api_key_present
        if self.model_provider == "local":
            return True
        return self.google_api_key_present

    @property
    def agent_demo_mode(self) -> str:
        if self.llm_enabled:
            return f"live_llm_{self.model_provider}"
        return "deterministic_fallback" if self.allow_fallback_model else "disabled"


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def load_settings() -> AppSettings:
    backend_dir = Path(__file__).resolve().parents[1]
    repo_dir = backend_dir.parent
    _load_env_file(backend_dir / ".env")
    _load_env_file(repo_dir / ".env")

    return AppSettings(
        app_name=os.getenv("APP_NAME", "declarative-flight-demo"),
        llm_provider=os.getenv("LLM_PROVIDER", ""),
        adk_model=os.getenv("ADK_MODEL", "gemini-2.5-flash"),
        debug_logging=os.getenv("DEBUG_LOGGING", "true").strip().lower() != "false",
        google_api_key_present=bool(os.getenv("GOOGLE_API_KEY")),
        openai_api_key_present=bool(os.getenv("OPENAI_API_KEY")),
        allow_fallback_model=os.getenv("ALLOW_FALLBACK_MODEL", "true").strip().lower() != "false",
        llm_turn_timeout_seconds=int(os.getenv("LLM_TURN_TIMEOUT_SECONDS", "30")),
        followup_turn_timeout_seconds=int(os.getenv("FOLLOWUP_TURN_TIMEOUT_SECONDS", "45")),
        llm_eval_mode=os.getenv("LLM_EVAL_MODE", "a2ui-transactional"),
        search_phase_delay_ms=int(os.getenv("SEARCH_PHASE_DELAY_MS", "700")),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        redis_ttl_seconds=int(os.getenv("REDIS_TTL_SECONDS", "3600")),
        require_redis=os.getenv("REQUIRE_REDIS", "false").strip().lower() == "true",
    )
