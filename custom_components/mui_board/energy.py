"""Today's solar power per hour, from the recorder's 5-minute statistics (no HA imports here)."""

from __future__ import annotations

from datetime import datetime, timezone

STEP_H = 5 / 60  # one 5-minute statistic, in hours


def hourly(rows: list[dict], tz, scale: float = 1.0) -> tuple[list[int | None], float]:
    """5-minute statistics rows ({"start": datetime or epoch s, "mean": value}) ->
    (mean W per local hour 0..23, None without data; kWh so far). scale: to W (1000 for kW)."""
    buckets: list[list[float]] = [[] for _ in range(24)]
    for r in rows:
        mean, start = r.get("mean"), r.get("start")
        if mean is None or start is None:
            continue
        if isinstance(start, (int, float)):
            start = datetime.fromtimestamp(start, timezone.utc)
        buckets[start.astimezone(tz).hour].append(max(0.0, float(mean)) * scale)
    hours = [round(sum(b) / len(b)) if b else None for b in buckets]
    kwh = sum(sum(b) for b in buckets) * STEP_H / 1000
    return hours, round(kwh, 2)
