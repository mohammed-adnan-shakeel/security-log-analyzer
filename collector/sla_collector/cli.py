"""CLI entrypoint: ``sla-collector --config config.yaml``."""
import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from sla_collector.config import load_config
from sla_collector.logging_setup import configure as configure_logging
from sla_collector.runner import run


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="sla-collector",
        description="Security Log Analyzer collector",
    )
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Path to the collector config YAML",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Read once, send once, then exit (for cron-based deployments)",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    configure_logging(config.log_level)

    # Clean shutdown on SIGINT/SIGTERM
    def _handler(signum, frame):  # noqa: ARG001
        raise KeyboardInterrupt()

    signal.signal(signal.SIGINT, _handler)
    signal.signal(signal.SIGTERM, _handler)

    try:
        asyncio.run(run(config))
    except SystemExit as exc:
        sys.exit(exc.code if exc.code is not None else 1)
    except KeyboardInterrupt:
        pass