#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 docs/recording-script.md（唯一事实源）拆成逐段文件与目录文件。

用法（仓库根目录）：
    python tools/split_segments.py

生成：
    scripts/mentor-board/segment-01.md ... segment-06.md   每段一张 6 列镜头表
    scripts/mentor-board/index.md                          6 段目录 + 时长汇总 + 录制检查清单
    scripts/mentor-board/demo-data.md                      docs/demo-data.md 的副本

不要手改派生文件：改文案请改 docs/recording-script.md，然后重跑本脚本与
python tests/verify_script.py（后者会逐镜比对主文件与逐段文件）。
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from verify_script import DEMO_MD, MASTER, SEG_DIR, parse_master  # noqa: E402

SEG_HEADER = "| 序号 | 画面 | 操作 | 旁白全文 | 字幕要点 | 时长(秒) |"
SEG_SEP = "| --- | --- | --- | --- | --- | --- |"
IDX_HEADER = "| 段号 | 段名 | 镜头数 | 时长合计(秒) | 文件 |"
IDX_SEP = "| --- | --- | --- | --- | --- |"


def cell(text):
    return text.replace("|", "／").strip()


def render_segment(seg):
    title = seg["title"]
    shots = seg["shots"]
    total = sum(s["seconds"] or 0 for s in shots)
    lines = []
    lines.append("# 第 %d 段 · %s" % (seg["index"], title))
    lines.append("")
    lines.append("> 由 `docs/recording-script.md` 自动拆分生成，勿手改；改文案请改主文件后重跑 `python tools/split_segments.py`。")
    lines.append("")
    lines.append("**%d 镜 / %d 秒**" % (len(shots), total))
    lines.append("")
    lines.append(SEG_HEADER)
    lines.append(SEG_SEP)
    for s in shots:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            cell(s["id"]), cell(s["screen"]), cell(s["action"]),
            cell(s["vo"]), cell(s["subtitle"]), s["sec_raw"]))
    lines.append("")
    return "\n".join(lines) + "\n"


def render_index(segments, checklist):
    lines = []
    lines.append("# 带教看板录屏脚本 · 六段目录")
    lines.append("")
    lines.append("> 演示数据，非真实业务。本目录与逐段文件均由 `docs/recording-script.md` 派生，主文件才是事实源。")
    lines.append("")
    lines.append(IDX_HEADER)
    lines.append(IDX_SEP)
    total_shots = 0
    total_sec = 0
    for seg in segments:
        n = len(seg["shots"])
        sec = sum(s["seconds"] or 0 for s in seg["shots"])
        total_shots += n
        total_sec += sec
        lines.append("| %d | %s | %d | %d | `segment-%02d.md` |" % (
            seg["index"], cell(seg["title"]), n, sec, seg["index"]))
    lines.append("| 合计 | — | %d | %d | — |" % (total_shots, total_sec));
    lines.append("")
    lines.append("合计 %d 镜 / %d 秒（%d 分 %02d 秒）。单段须落在 120–240 秒内，逐段实测值见 `docs/checks/verify.log`。"
               % (total_shots, total_sec, total_sec // 60, total_sec % 60))
    lines.append("")
    lines.append("## 录制前检查清单")
    lines.append("")
    for item in checklist:
        lines.append(item)
    lines.append("")
    lines.append("## 校验与导出")
    lines.append("")
    lines.append("```bash")
    lines.append("python tools/split_segments.py      # 主文件 -> 逐段文件 + 本目录（改文案后必跑）")
    lines.append("python tests/verify_script.py       # AC1–AC4 机检，含主文件与逐段文件逐镜比对")
    lines.append("python tools/build_exports.py       # 生成 docs/exports/mentor-board.docx 与 .pdf")
    lines.append("```")
    lines.append("")
    return "\n".join(lines) + "\n"


def load_checklist(text):
    items = []
    in_section = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("## "):
            in_section = "录制前检查清单" in s
            continue
        if in_section and s.startswith("- [ ]"):
            items.append(s)
    return items


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if not MASTER.exists():
        print("FAIL 主文件不存在：%s" % MASTER)
        return 1
    segments, _ = parse_master()
    if len(segments) != 6:
        print("FAIL 主文件解析到 %d 段，期望 6 段" % len(segments))
        return 1
    SEG_DIR.mkdir(parents=True, exist_ok=True)
    for seg in segments:
        path = SEG_DIR / ("segment-%02d.md" % seg["index"])
        path.write_text(render_segment(seg), encoding="utf-8", newline="\n")
        print("wrote %-46s %d 镜 / %ds"
              % (path.relative_to(ROOT).as_posix(), len(seg["shots"]),
                 sum(s["seconds"] or 0 for s in seg["shots"])))
    checklist = load_checklist(MASTER.read_text(encoding="utf-8"))
    index_path = SEG_DIR / "index.md"
    index_path.write_text(render_index(segments, checklist), encoding="utf-8", newline="\n")
    total = sum(sum(s["seconds"] or 0 for s in seg["shots"]) for seg in segments)
    print("wrote %-46s 6 段 / %d 秒 / 检查清单 %d 项"
          % (index_path.relative_to(ROOT).as_posix(), total, len(checklist)))
    if DEMO_MD.exists():
        dst = SEG_DIR / "demo-data.md"
        shutil.copyfile(DEMO_MD, dst)
        print("copied docs/demo-data.md -> %s (%d bytes)" % (dst.relative_to(ROOT).as_posix(), dst.stat().st_size))
    print("OK 派生文件已更新；下一步 python tests/verify_script.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())

