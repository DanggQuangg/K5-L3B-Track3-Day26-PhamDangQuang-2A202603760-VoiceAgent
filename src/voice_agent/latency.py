"""Đo latency tự động giữa UserStoppedSpeakingFrame và BotStartedSpeakingFrame."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from pathlib import Path

from .transcript import TranscriptLogger, read_transcript


@dataclass
class LatencySample:
    user_stopped_ts: float
    bot_started_ts: float
    latency_s: float


class LatencyTracker:
    """Theo dõi thời điểm ngừng nói của người dùng và bắt đầu nói của bot."""

    def __init__(self) -> None:
        self._user_stopped_ts: float | None = None

    def on_user_stopped(self, ts: float | None = None) -> None:
        self._user_stopped_ts = time.time() if ts is None else ts

    def on_bot_started(self, ts: float | None = None) -> LatencySample | None:
        if self._user_stopped_ts is None:
            return None
        bot_ts = time.time() if ts is None else ts
        latency_s = bot_ts - self._user_stopped_ts
        user_ts = self._user_stopped_ts
        self._user_stopped_ts = None
        if latency_s < 0:
            return None
        return LatencySample(
            user_stopped_ts=round(user_ts, 3),
            bot_started_ts=round(bot_ts, 3),
            latency_s=round(latency_s, 3),
        )


def build_latency_observer(transcript: TranscriptLogger):
    """Tạo Pipecat observer ghi latency từng lượt vào transcript JSONL."""
    from pipecat.frames.frames import BotStartedSpeakingFrame, UserStoppedSpeakingFrame
    from pipecat.observers.base_observer import BaseObserver, FramePushed

    class LatencyObserver(BaseObserver):
        def __init__(self) -> None:
            super().__init__()
            self._tracker = LatencyTracker()
            self._seen_frames: set[int] = set()

        async def on_push_frame(self, data: FramePushed) -> None:
            frame = data.frame
            frame_id = id(frame)
            if frame_id in self._seen_frames:
                return
            if isinstance(frame, UserStoppedSpeakingFrame):
                self._seen_frames.add(frame_id)
                self._tracker.on_user_stopped()
            elif isinstance(frame, BotStartedSpeakingFrame):
                self._seen_frames.add(frame_id)
                sample = self._tracker.on_bot_started()
                if sample is not None:
                    transcript.write(
                        "latency",
                        f"latency={sample.latency_s:.3f}s",
                        latency_s=sample.latency_s,
                        user_stopped_ts=sample.user_stopped_ts,
                        bot_started_ts=sample.bot_started_ts,
                    )

    return LatencyObserver()


def extract_latencies(records: list[dict]) -> list[float]:
    values: list[float] = []
    for rec in records:
        if rec.get("role") == "latency" and isinstance(rec.get("latency_s"), int | float):
            values.append(float(rec["latency_s"]))
    return values


def percentile(values: list[float], p: float) -> float:
    if not values:
        raise ValueError("Danh sách rỗng")
    ordered = sorted(values)
    idx = math.ceil((p / 100.0) * len(ordered)) - 1
    idx = max(0, min(idx, len(ordered) - 1))
    return ordered[idx]


def summarize_latencies(paths: list[Path]) -> dict[str, float | int]:
    values: list[float] = []
    for path in paths:
        values.extend(extract_latencies(read_transcript(path)))
    if not values:
        return {"count": 0, "mean": 0.0, "p90": 0.0, "min": 0.0, "max": 0.0}
    return {
        "count": len(values),
        "mean": round(sum(values) / len(values), 3),
        "p90": round(percentile(values, 90), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }
