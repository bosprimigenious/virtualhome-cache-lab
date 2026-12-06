#!/usr/bin/env python3
"""Build data60/: all 60 task files in 5 sessions of 12 consecutive tasks.

指导书第 3 节要求"评测使用全部 5 个会话（共 60 个任务）"，README 也写明
"每会话 12 个连续任务"；但 data/sessions.json 由 gen_trajectories.py 以默认
tasks_per_session=8 生成，只引用了 task_0000-0039。本脚本不改动任何任务文件，
仅复制 data/tasks/ 并用生成器自带的 generate_sessions(tasks, 5, 12) 重写会话
划分。data/ 原样保留，用于与实验包参考结果对齐。
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data"))
from gen_trajectories import generate_sessions  # noqa: E402

src, dst = ROOT / "data", ROOT / "data60"
if dst.exists():
    shutil.rmtree(dst)
shutil.copytree(src / "tasks", dst / "tasks")
tasks = [json.loads(p.read_text()) for p in sorted((dst / "tasks").glob("task_*.json"))]
sessions = generate_sessions(tasks, n_sessions=5, tasks_per_session=12)
(dst / "sessions.json").write_text(json.dumps(sessions, ensure_ascii=False, indent=2))
print(len(tasks), "tasks;", [len(s["task_ids"]) for s in sessions], "tasks per session")
