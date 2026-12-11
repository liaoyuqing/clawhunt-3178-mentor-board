#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交付物隐私扫描：确认仓库内不出现平台密钥、IP、localhost、口令与私钥。

用法（仓库根目录）：
    python tools/privacy_scan.py        # 命中即退出码 1

扫描范围：.md / .py / .json / .txt / .log 等文本文件，跳过二进制与导出件。
跳过自身与本脚本的报告文件 docs/checks/privacy-scan.log（报告里逐条回显规则名与命中样本，
自己扫自己必然命中规则名）。
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = Path(__file__).resolve()
TEXT_SUFFIXES = {".md", ".py", ".json", ".txt", ".log", ".yml", ".yaml", ".toml", ".cfg", ".ini"}

PATTERNS = [
    ("platform_key", re.compile(r"cph_[A-Za-z0-9]{4,}")),
    ("ipv4", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")),
    ("localhost", re.compile(r"localhost", re.IGNORECASE)),
    ("loopback", re.compile(r"127\.0\.0\.1")),
    ("private_key", re.compile(r"BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY")),
    ("password_assign", re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*[^\s<]{3,}")),
]


def iter_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.resolve() == SELF:
            continue
        if path.name == "privacy-scan.log":
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        if "__pycache__" in path.parts or ".git" in path.parts:
            continue
        yield path


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    hits = []
    scanned = 0
    for path in iter_files():
        scanned += 1
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for name, rx in PATTERNS:
            for m in rx.finditer(text):
                line_no = text.count("\n", 0, m.start()) + 1
                hits.append((path.relative_to(ROOT).as_posix(), line_no, name, m.group(0)[:40]))
    print("privacy_scan.py · 扫描 %d 个文本文件，规则 %d 条" % (scanned, len(PATTERNS)))
    for rel, line_no, name, sample in hits:
        print("HIT %s:%d [%s] %s" % (rel, line_no, name, sample))
    if hits:
        print("PRIVACY_SCAN_FAILED hits=%d" % len(hits))
        return 1
    print("PRIVACY_SCAN_OK 无平台密钥 / IP / localhost / 口令 / 私钥")
    return 0


if __name__ == "__main__":
    sys.exit(main())

