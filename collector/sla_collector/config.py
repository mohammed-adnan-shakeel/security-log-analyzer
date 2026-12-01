from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class LogSourceConfig:
    path: str


@dataclass
class Config:
    api_url: str
    collector_key: str
    log_sources: list[LogSourceConfig]
    state_dir: Path = field(default_factory=lambda: Path("./.sla-collector-state"))
    heartbeat_interval_seconds: int = 60
    read_interval_seconds: int = 5
    send_interval_seconds: int = 10
    batch_size: int = 200
    http_timeout_seconds: int = 30
    log_level: str = "INFO"
    max_queue_size: int = 100_000


def load_config(path: Path) -> Config:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}

    for required in ("api_url", "collector_key", "log_sources"):
        if required not in data:
            raise ValueError(f"Missing required config field: {required}")

    sources = [LogSourceConfig(path=str(s["path"])) for s in data["log_sources"]]
    if not sources:
        raise ValueError("log_sources must have at least one entry")

    return Config(
        api_url=str(data["api_url"]).rstrip("/"),
        collector_key=str(data["collector_key"]),
        log_sources=sources,
        state_dir=Path(data.get("state_dir", "./.sla-collector-state")),
        heartbeat_interval_seconds=int(data.get("heartbeat_interval_seconds", 60)),
        read_interval_seconds=int(data.get("read_interval_seconds", 5)),
        send_interval_seconds=int(data.get("send_interval_seconds", 10)),
        batch_size=int(data.get("batch_size", 200)),
        http_timeout_seconds=int(data.get("http_timeout_seconds", 30)),
        log_level=str(data.get("log_level", "INFO")),
        max_queue_size=int(data.get("max_queue_size", 100_000)),
    )