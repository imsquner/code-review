"""A0 运行日志、心跳、进度估算与本次输出目录专属的断点。"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from threading import Event, Lock, Thread
from time import monotonic, strftime


def _duration(seconds: float) -> str:
    minutes, seconds_left = divmod(int(seconds), 60)
    return f"{minutes:02d}分{seconds_left:02d}秒"


class RunProgress:
    def __init__(self, output: Path, *, interval: float = 30.0):
        self.root = output.with_name(output.name + "_progress")
        self.checkpoints = self.root / "checkpoints"
        self.interval = interval
        self.stop = Event()
        self.lock = Lock()
        self.thread = Thread(target=self._heartbeat, name="A0-heartbeat", daemon=True)
        self.stage = "启动 A0 诊断"
        self.completed = self.total = self.computed = 0
        self.compute_seconds = 0.0

    def __enter__(self):
        self.checkpoints.mkdir(parents=True, exist_ok=True)
        self.started = monotonic()
        self.log = (self.root / "run.log").open("a", encoding="utf-8")
        try:
            self.show(self.stage)
            self.thread.start()
        except BaseException:
            self.log.close()
            raise
        return self

    def __exit__(self, error_type, error, traceback):
        self.stop.set()
        self.thread.join()
        try:
            if error_type is None:
                self.show("全部完成，七份结果已写出", finished=True)
            else:
                self.show(f"中断于 {self.stage}，{error_type.__name__} {error}")
        finally:
            self.log.close()

    def _heartbeat(self):
        while not self.stop.wait(self.interval):
            self.show()

    def show(self, stage: str | None = None, *, finished: bool = False):
        with self.lock:
            if stage is not None:
                self.stage = stage
            elapsed = monotonic() - self.started
            percent = 100 if finished else (100 * self.completed // (self.total + 1))
            eta = "估算中"
            if finished:
                eta = _duration(0)
            elif self.total and self.completed == self.total:
                eta = "汇总中"
            elif self.computed:
                eta = _duration(self.compute_seconds / self.computed * (self.total - self.completed))
            prefix = "[心跳] " if stage is None else ""
            message = (
                f"[{strftime('%H:%M:%S')}] {prefix}{self.stage} | {percent}% "
                f"| 已用 {_duration(elapsed)} | 分段预计剩余 {eta}"
            )
            print(message, file=self.log, flush=True)
            print(message, file=sys.stderr, flush=True)

    def prepare(self, source: Path, scope: dict, config: dict):
        self.total = sum(
            len(part["segments"]) for splits in scope["datasets"].values() for part in splits.values()
        )
        self.context = {
            "source": str(source.resolve()),
            "scope": scope,
            "config": config,
            "modified": {
                name: (source / name).stat().st_mtime_ns
                for splits in scope["datasets"].values() for part in splits.values() for name in part["files"]
            },
        }
        self.show(f"加载完成，共 {scope['file_count']} 份文件，{scope['total_raw_rows']:,} 行，{self.total} 段")

    def restore(self, key: str, label: str, count: int = 1):
        path = self.checkpoints / f"{key}.json"
        if not path.is_file():
            return None
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["context"] != self.context:
            return None
        self.completed += count
        self.show(f"[恢复] {label} 已完成，跳过")
        return record["result"]

    def save(self, key: str, result: dict):
        path = self.checkpoints / f"{key}.json"
        temporary = path.with_suffix(".tmp")
        record = {"context": self.context, "result": result}
        temporary.write_text(json.dumps(record, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        temporary.replace(path)

    def run_segment(self, key: str, label: str, compute):
        cached = self.restore(key, label)
        if cached is not None:
            return cached
        self.show(f"{label} 开始基础统计与多尺度分析")
        started = monotonic()
        result = compute()
        self.save(key, result)
        duration = monotonic() - started
        self.compute_seconds += duration
        self.computed += 1
        self.completed += 1
        self.show(f"{label} 完成，用时 {_duration(duration)}")
        return result
