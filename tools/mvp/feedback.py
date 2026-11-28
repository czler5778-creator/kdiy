"""User-reported match feedback linked to an immutable learning-case revision.

Reports are observations, not verified win rates or automatic acceptance evidence.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from engine import InputError, ROOT

MAX_BYTES = 4 * 1024 * 1024
OUTCOMES = {"win", "loss", "draw"}


def _text(value, name, maximum, required=False):
    if not isinstance(value, str) or len(value) > maximum or (required and not value.strip()):
        raise InputError(name + "无效或过长")
    return value.strip()


class FeedbackStore:
    def __init__(self, path=None):
        self.path = Path(path or ROOT / "data/feedback/battle-feedback.json")
        self.lock = threading.RLock()

    def _read(self):
        if not self.path.exists():
            return {"schema": 1, "reports": []}
        if self.path.is_symlink() or self.path.stat().st_size > MAX_BYTES:
            raise InputError("实战反馈库路径或大小异常，未改写")
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise InputError("实战反馈库不可读，未改写") from error
        if not isinstance(value, dict) or set(value) != {"schema", "reports"} or value["schema"] != 1 \
                or not isinstance(value["reports"], list):
            raise InputError("实战反馈库格式无效，未改写")
        return value

    def list(self, case_id=None):
        with self.lock:
            reports = self._read()["reports"]
        if case_id:
            reports = [row for row in reports if row["case_id"] == case_id]
        counts = {key: sum(row["outcome"] == key for row in reports) for key in sorted(OUTCOMES)}
        return {"reports": reports, "counts": counts,
                "scope": "用户自行报告的对局记录；未核实对手、环境与样本代表性，不推算真实胜率"}

    def record(self, catalog, learning_store, payload):
        if not isinstance(payload, dict) or set(payload) - {"case_id", "expected_revision", "played_at",
                                                       "outcome", "opponent", "notes", "match_ref"}:
            raise InputError("实战反馈字段无效")
        case_id = _text(payload.get("case_id"), "案例 ID", 32, True)
        case = learning_store.get(case_id)
        if case is None:
            raise InputError("学习案例不存在")
        revision = case["revisions"][-1]
        expected = payload.get("expected_revision")
        if type(expected) is not int or expected != revision["revision"]:
            raise InputError("案例修订已变化，请刷新后再记录")
        draft = revision["draft"]
        if draft["game_version"] != catalog.profile["game_version"] or draft["release_id"] != catalog.release_id:
            raise InputError("历史版本案例不能作为现役实战反馈")
        played_at = _text(payload.get("played_at"), "对局日期", 10, True)
        try:
            if date.fromisoformat(played_at).isoformat() != played_at:
                raise ValueError()
        except ValueError as error:
            raise InputError("对局日期须为 YYYY-MM-DD") from error
        if date.fromisoformat(played_at) > datetime.now(timezone.utc).date():
            raise InputError("对局日期不能在未来")
        outcome = payload.get("outcome")
        if outcome not in OUTCOMES:
            raise InputError("结果须为 win/loss/draw")
        code = (draft.get("decks") or {}).get("after") or draft["code"]
        normalized = catalog.export(catalog.parse(code))
        row = {"id": uuid.uuid4().hex, "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "source": "user_report", "case_id": case_id, "case_revision": expected,
               "game_version": draft["game_version"], "release_id": draft["release_id"],
               "mode": draft["mode"], "goal": draft["goal"],
               "deck_sha256": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
               "model": draft.get("model"), "played_at": played_at, "outcome": outcome,
               "opponent": _text(payload.get("opponent", ""), "对手说明", 120),
               "notes": _text(payload.get("notes", ""), "对局说明", 1000),
               "match_ref": _text(payload.get("match_ref", ""), "对局引用", 160)}
        with self.lock:
            data = self._read()
            if len(data["reports"]) >= 10000:
                raise InputError("反馈记录已达到容量上限，先导出归档")
            data["reports"].append(row)
            raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
            if len(raw) > MAX_BYTES:
                raise InputError("反馈库超过 4MB，先导出归档")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix="feedback-", suffix=".tmp", dir=self.path.parent)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(name, self.path)
            finally:
                if os.path.exists(name):
                    os.unlink(name)
        return row
