from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from pipecat.frames.frames import BotStartedSpeakingFrame, UserStoppedSpeakingFrame

from voice_agent.cli import main
from voice_agent.latency import (
    LatencyTracker,
    build_latency_observer,
    percentile,
    summarize_latencies,
)
from voice_agent.transcript import TranscriptLogger, read_transcript


def test_latency_tracker_normal_and_ignored_events():
    tracker = LatencyTracker()
    assert tracker.on_bot_started(10.0) is None

    tracker.on_user_stopped(100.0)
    sample = tracker.on_bot_started(101.25)
    assert sample is not None
    assert sample.latency_s == 1.25

    # Lần gọi thứ hai không có UserStopped mới phải trả None.
    assert tracker.on_bot_started(102.0) is None


@pytest.mark.asyncio
async def test_latency_observer_writes_jsonl(tmp_path):
    transcript = TranscriptLogger("abc123", log_dir=tmp_path)
    observer = build_latency_observer(transcript)

    user_frame = UserStoppedSpeakingFrame()
    bot_frame = BotStartedSpeakingFrame()

    await observer.on_push_frame(SimpleNamespace(frame=user_frame))
    # Frame trùng id (đi qua nhiều processor) không ghi đè hoặc đếm lặp.
    await observer.on_push_frame(SimpleNamespace(frame=user_frame))
    await observer.on_push_frame(SimpleNamespace(frame=bot_frame))
    await observer.on_push_frame(SimpleNamespace(frame=bot_frame))

    records = read_transcript(transcript.path)
    assert len(records) == 1
    assert records[0]["role"] == "latency"
    assert isinstance(records[0]["latency_s"], float)
    assert records[0]["latency_s"] >= 0.0


def test_percentile_and_summarize_latencies(tmp_path):
    assert percentile([0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0], 90) == 4.5

    log_file = tmp_path / "transcript-test.jsonl"
    rows = [
        {"ts": 1.0, "session": "t", "role": "user", "text": "xin chao"},
        {"ts": 2.0, "session": "t", "role": "latency", "text": "latency=1.000s", "latency_s": 1.0},
        {"ts": 3.0, "session": "t", "role": "latency", "text": "latency=2.000s", "latency_s": 2.0},
        {"ts": 4.0, "session": "t", "role": "latency", "text": "latency=3.000s", "latency_s": 3.0},
    ]
    log_file.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    stats = summarize_latencies([log_file])
    assert stats["count"] == 3
    assert stats["mean"] == 2.0
    assert stats["p90"] == 3.0


def test_cli_latency_command(tmp_path, capsys):
    log_file = tmp_path / "transcript-cli.jsonl"
    rows = [
        {"ts": 1.0, "session": "c", "role": "latency", "text": "latency=0.800s", "latency_s": 0.8},
        {"ts": 2.0, "session": "c", "role": "latency", "text": "latency=1.200s", "latency_s": 1.2},
    ]
    log_file.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    code = main(["latency", str(log_file)])
    out = capsys.readouterr().out
    assert code == 0
    assert "Số lượt: 2" in out
    assert "Trung bình: 1.000s" in out
    assert "p90: 1.200s" in out
