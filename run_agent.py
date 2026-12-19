"""Run the Wingspan AI Endpoint Monitoring Agent standalone in the foreground."""

from __future__ import annotations

import logging
import time

from agent.config import AgentConfig
from agent.monitor import EndpointMonitorAgent


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    cfg = AgentConfig.from_env()
    agent = EndpointMonitorAgent(
        config=cfg,
        on_sample=lambda m, a: logging.info(
            "Sample: CPU=%.1f%% RAM=%.1f%% Disk=%.1f%% Net=%s Status=%s Anomalies=%d",
            m["cpu_percent"],
            m["ram_percent"],
            m["disk_percent"],
            "UP" if m["network_connected"] else "DOWN",
            m["status"],
            len(a),
        ),
    )
    agent.start()
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        logging.info("Stopping Wingspan AI agent...")
        agent.stop()


if __name__ == "__main__":
    main()
