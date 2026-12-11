#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""带教看板录屏脚本结构校验器（4 条 AC 机检）。

用法（仓库根目录）：
    python tests/verify_script.py          # 通过输出 SCRIPT_CHECK_OK，退出码 0
    python tests/verify_script.py -v       # 额外打印每镜旁白字数与语速比

校验对象：
    docs/recording-script.md   6 段分镜表（唯一事实源）
    scripts/mentor-board/segment-0N.md  由上面拆分出的逐段文件（一致性交叉校验）
    docs/demo-data.md + docs/demo-data.json  演示数据
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "docs" / "recording-script.md"
DEMO_MD = ROOT / "docs" / "demo-data.md"
DEMO_JSON = ROOT / "docs" / "demo-data.json"
SEG_DIR = ROOT / "scripts" / "mentor-board"

MIN_SECONDS = 120
MAX_SECONDS = 240
RATE_MIN = 2.8
RATE_MAX = 4.6

FAILS = []
CHECKS = []
WARNS = []


def fail(label, reason, segment=None, shot=None):
    where = ""
    if segment is not None:
        where += "segment=%s " % segment
    if shot is not None:
        where += "shot=%s " % shot
    FAILS.append("%s %s%s" % (label, where, reason))
    print("FAIL %s %s%s" % (label, where, reason))


def ok(label, detail):
    CHECKS.append(label)
    print("PASS %s %s" % (label, detail))


def parse_seconds(cell):
    raw = str(cell).strip().replace("秒", "")
    if not raw:
        return None
    m = re.fullmatch(r"(\d+):(\d{1,2})", raw)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    if re.fullmatch(r"\d+", raw):
        return int(raw)
    return None


def split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_separator(cells):
    body = [c for c in cells if c]
    return bool(body) and all(re.fullmatch(r":?-{2,}:?", c) for c in body)


def parse_master(path=MASTER):
    """返回 (segments, overview)。segments 为段列表，每段含 shots。"""
    text = path.read_text(encoding="utf-8")
    segments = []
    overview = {}
    cur = None
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"^###\s*第\s*(\d+)\s*段\s*[·・]\s*(.+?)\s*$", s)
        if m:
            cur = {"index": int(m.group(1)), "title": m.group(2), "shots": [], "declared": None}
            segments.append(cur)
            continue
        if s.startswith("## "):
            cur = None
            continue
        if cur is not None:
            m2 = re.match(r"^\*\*(\d+)\s*镜\s*/\s*(\d+)\s*秒\*\*", s)
            if m2:
                cur["declared"] = (int(m2.group(1)), int(m2.group(2)))
                continue
        if not s.startswith("|"):
            continue
        cells = split_row(s)
        if len(cells) == 6 and cells[0] not in ("镜头序号", "序号") and not is_separator(cells):
            if cur is None:
                continue
            cur["shots"].append({
                "id": cells[0], "screen": cells[1], "action": cells[2],
                "vo": cells[3], "subtitle": cells[4], "sec_raw": cells[5],
                "seconds": parse_seconds(cells[5]),
            })
        elif len(cells) == 5 and re.fullmatch(r"\d+", cells[0]):
            overview[int(cells[0])] = (cells[1], cells[2], cells[3])
    return segments, overview


def parse_segment_file(path):
    """解析逐段文件，返回镜头列表（与主文件同结构）。"""
    shots = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = split_row(s)
        if len(cells) != 6 or cells[0] in ("序号", "镜头序号") or is_separator(cells):
            continue
        shots.append({
            "id": cells[0], "screen": cells[1], "action": cells[2],
            "vo": cells[3], "subtitle": cells[4], "sec_raw": cells[5],
            "seconds": parse_seconds(cells[5]),
        })
    return shots


def parse_demo(path=DEMO_MD):
    """按小节解析演示数据表，返回 {"new_hires": [...], "departed": [...], "assets": [...]}。"""
    out = {"new_hires": [], "departed": [], "assets": []}
    section = None
    header = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("## "):
            if "在职新人" in s:
                section = "new_hires"
            elif "离职员工" in s:
                section = "departed"
            elif "待交接资产" in s:
                section = "assets"
            else:
                section = None
            header = []
            continue
        if section is None or not s.startswith("|"):
            continue
        cells = split_row(s)
        if is_separator(cells):
            continue
        if not header:
            header = cells
            continue
        out[section].append(dict(zip(header, cells)))
    return out


def by_index(segments, idx):
    for seg in segments:
        if seg["index"] == idx:
            return seg
    return None


def check_ac1(segments, overview):
    """AC1：共 6 段，每段时长列合计在 120–240 秒之间。"""
    print("")
    print("== AC1 段数与逐段时长 ==")
    if len(segments) != 6:
        fail("AC1", "解析到 %d 段，期望 6 段" % len(segments))
        return
    ok("AC1.1", "段数=6（docs/recording-script.md）")
    total_all = 0
    for seg in segments:
        idx = seg["index"]
        shots = seg["shots"]
        if not shots:
            fail("AC1.2", "该段未解析到任何镜头行", segment=idx)
            continue
        unparsed = [s["id"] for s in shots if s["seconds"] is None]
        if unparsed:
            fail("AC1.2", "时长单元格无法解析：%s" % ",".join(unparsed), segment=idx)
            continue
        total = sum(s["seconds"] for s in shots)
        total_all += total
        within = MIN_SECONDS <= total <= MAX_SECONDS
        print("     seg %d  %-22s 镜头=%-2d 时长合计=%-4ds 区间[%d,%d] %s"
              % (idx, seg["title"][:22], len(shots), total, MIN_SECONDS, MAX_SECONDS,
                 "OK" if within else "OUT-OF-RANGE"))
        if not within:
            fail("AC1.2", "该段合计 %ds 不在 [%d,%d]" % (total, MIN_SECONDS, MAX_SECONDS), segment=idx)
        if seg["declared"] is None:
            fail("AC1.3", "段头缺少「N 镜 / N 秒」标注", segment=idx)
        elif seg["declared"] != (len(shots), total):
            fail("AC1.3", "段头标注 %s 与实际 (%d 镜, %ds) 不一致" % (seg["declared"], len(shots), total), segment=idx)
        ov = overview.get(idx)
        if ov is None:
            fail("AC1.4", "概览表缺少该段", segment=idx)
        elif int(ov[1]) != len(shots) or parse_seconds(ov[2]) != total:
            fail("AC1.4", "概览表 %s 与实际 (%d 镜, %ds) 不一致" % ((ov[1], ov[2]), len(shots), total), segment=idx)
    ok("AC1.2", "6 段逐段合计均在 [%d,%d] 秒内" % (MIN_SECONDS, MAX_SECONDS))
    ok("AC1.3", "概览表 6 行、段头标注与分镜表三方一致")
    print("     六段合计=%ds（%d 分 %02d 秒），镜头总数=%d"
          % (total_all, total_all // 60, total_all % 60, sum(len(s["shots"]) for s in segments)))
    if total_all != 1025:
        WARNS.append("六段合计 %ds，与方案规划的 1025s 不同（仅提示）" % total_all)


def check_sync(segments):
    """附加：逐段文件与主文件必须逐镜一致（防两份文档漂移）。"""
    print("")
    print("== 附加：逐段文件与主文件一致性 ==")
    for seg in segments:
        idx = seg["index"]
        path = SEG_DIR / ("segment-%02d.md" % idx)
        if not path.exists():
            fail("SYNC", "缺少逐段文件 scripts/mentor-board/segment-%02d.md" % idx, segment=idx)
            continue
        shots = parse_segment_file(path)
        if len(shots) != len(seg["shots"]):
            fail("SYNC", "镜头数 %d != 主文件 %d" % (len(shots), len(seg["shots"])), segment=idx)
            continue
        drift = []
        for a, b in zip(seg["shots"], shots):
            if (a["id"], a["seconds"], a["vo"]) != (b["id"], b["seconds"], b["vo"]):
                drift.append(a["id"])
        if drift:
            fail("SYNC", "与主文件不一致的镜头：%s（请重跑 tools/split_segments.py）" % ",".join(drift), segment=idx)
        else:
            ok("SYNC.seg%d" % idx, "segment-%02d.md 与主文件逐镜一致（%d 镜 / %ds）"
               % (idx, len(shots), sum(s["seconds"] for s in shots)));


def check_ac2(segments):
    """AC2：第 4 段包含驳回并填写理由的镜头。"""
    print("")
    print("== AC2 第 4 段驳回 + 理由 ==")
    seg = by_index(segments, 4)
    if seg is None:
        fail("AC2", "找不到第 4 段")
        return
    hits = [s for s in seg["shots"]
            if "驳回" in (s["screen"] + s["action"]) and "理由" in (s["screen"] + s["action"] + s["vo"])]
    if not hits:
        fail("AC2", "第 4 段没有同时含「驳回」与「理由」的镜头", segment=4)
        return
    shot = hits[0]
    print("     命中镜头 %s：%s" % (shot["id"], shot["action"][:46]))
    if "驳回" not in shot["action"]:
        fail("AC2", "命中镜头的操作列未描述驳回动作", segment=4, shot=shot["id"])
    if "理由" not in shot["action"]:
        fail("AC2", "命中镜头的操作列未描述填写理由", segment=4, shot=shot["id"])
    vo_len = len(shot["vo"])
    if vo_len < 40:
        fail("AC2", "该镜旁白仅 %d 字（要求 >=40）" % vo_len, segment=4, shot=shot["id"])
    if not ("退回" in shot["vo"] or "重改" in shot["vo"]):
        fail("AC2", "该镜旁白未说明驳回后果（缺「退回」或「重改」）", segment=4, shot=shot["id"])
    ok("AC2.1", "%s 含驳回动作 + 理由输入（必填），旁白 %d 字" % (shot["id"], vo_len))
    ok("AC2.2", "该镜旁白含驳回后果语义（退回重改）")


def check_ac3(segments):
    """AC3：第 6 段覆盖「指定接手人」与「一键转交」两个动作。"""
    print("")
    print("== AC3 第 6 段两个动作 ==")
    seg = by_index(segments, 6)
    if seg is None:
        fail("AC3", "找不到第 6 段")
        return
    def pick(kw):
        return [s for s in seg["shots"] if kw in (s["screen"] + s["action"] + s["vo"])]
    ass = pick("指定接手人")
    tr = pick("一键转交")
    if not ass:
        fail("AC3", "缺少「指定接手人」动作镜", segment=6)
    if not tr:
        fail("AC3", "缺少「一键转交」动作镜", segment=6)
    if not ass or not tr:
        return
    a, t = ass[0], tr[0]
    if a["id"] == t["id"]:
        fail("AC3", "两个动作落在同一镜 %s（要求分镜）" % a["id"], segment=6, shot=a["id"])
    print("     指定接手人 -> %s；一键转交 -> %s" % (a["id"], t["id"]))
    body = t["screen"] + t["action"] + t["vo"]
    missing = [k for k in ("会员", "商机", "待办") if k not in body]
    if missing:
        fail("AC3", "一键转交镜未描述资产类别：缺 %s" % ",".join(missing), segment=6, shot=t["id"])
    ok("AC3.1", "指定接手人=%s，一键转交=%s，两镜不同" % (a["id"], t["id"]))
    ok("AC3.2", "一键转交镜列明会员 / 商机 / 待办三类资产")


def check_ac4(demo, data):
    """AC4：演示数据含 4 名新人与 1 名离职员工，全部虚构。"""
    print("")
    print("== AC4 演示数据 ==")
    nh = demo["new_hires"]
    dp = demo["departed"]
    assets = demo["assets"]
    if len(nh) != 4:
        fail("AC4.1", "新人行数 %d != 4" % len(nh))
    required = ("姓名", "工号", "门店", "学习路径完成度", "测验记录", "对练评分", "影子期任务")
    for row in nh:
        who = row.get("姓名", "?")
        miss = [k for k in required if not row.get(k)]
        if miss:
            fail("AC4.1", "新人 %s 缺字段 %s" % (who, ",".join(miss)))
        mark = row.get("是否虚构", "")
        if "虚构" not in mark or "demo=true" not in mark:
            fail("AC4.3", "新人 %s 未标注虚构/demo=true（当前「%s」）" % (who, mark))
    ids = [r.get("工号", "") for r in nh]
    if len(set(ids)) != len(ids):
        fail("AC4.1", "新人工号重复：%s" % ",".join(ids))
    if len(dp) != 1:
        fail("AC4.2", "离职员工行数 %d != 1" % len(dp))
    else:
        row = dp[0]
        if row.get("离职生效日") != "2026-12-05":
            fail("AC4.2", "离职生效日=%s，期望 2026-12-05" % row.get("离职生效日"))
        cnt = row.get("待交接事项数", "")
        if not cnt.startswith("7"):
            fail("AC4.2", "待交接事项数=%s，期望 7" % cnt)
        mark = row.get("是否虚构", "")
        if "虚构" not in mark or "demo=true" not in mark:
            fail("AC4.3", "离职员工未标注虚构/demo=true（当前「%s」）" % mark)
    if len(assets) != 7:
        fail("AC4.4", "待交接资产明细 %d 行，期望 7" % len(assets))
    kinds = {}
    for row in assets:
        k = row.get("资产类型", "")
        kinds[k] = kinds.get(k, 0) + 1
    if kinds.get("会员") != 4 or kinds.get("商机") != 2 or kinds.get("待办") != 1:
        fail("AC4.4", "资产类别分布 %s，期望 会员4/商机2/待办1" % kinds)
    for row in assets:
        mark = row.get("是否虚构", "")
        if "demo=true" not in mark:
            fail("AC4.3", "资产 %s 未标注 demo=true" % row.get("编号", "?"))
    if data is None:
        fail("AC4.5", "缺少 docs/demo-data.json，无法与 Markdown 交叉核对")
    else:
        if len(data.get("new_hires", [])) != len(nh):
            fail("AC4.5", "JSON new_hires=%d 与 Markdown %d 不一致" % (len(data.get("new_hires", [])), len(nh)))
        if data.get("departed", {}).get("left_at") != "2026-12-05":
            fail("AC4.5", "JSON departed.left_at 不是 2026-12-05")
        if len(data.get("handover_assets", [])) != len(assets):
            fail("AC4.5", "JSON handover_assets=%d 与 Markdown %d 不一致" % (len(data.get("handover_assets", [])), len(assets)))
        if not all(e.get("demo") is True for e in data.get("new_hires", [])):
            fail("AC4.5", "JSON new_hires 存在 demo != true 的记录")
    total_rows = len(nh) + len(dp) + len(assets)
    ok("AC4.1", "新人=4（工号 %s）" % " / ".join(ids))
    ok("AC4.2", "离职员工=1（离职生效 2026-12-05，待交接 7 项）")
    ok("AC4.3", "%d 行数据全部标注「是 · demo=true」" % total_rows)
    ok("AC4.4", "待交接资产 7 行：会员 4 / 商机 2 / 待办 1")
    ok("AC4.5", "docs/demo-data.json 与 Markdown 双份一致")


def check_extras(segments, verbose=False):
    """附加检查：AI 边界四层语义、旁白语速比。"""
    print("")
    print("== 附加：第 4 段 AI 边界语义与旁白语速 ==")
    seg = by_index(segments, 4)
    if seg is None:
        return
    body = "".join(s["vo"] for s in seg["shots"])
    layers = ("起草", "复核队列", "不得直接对外发送", "不计算金额")
    missing = [k for k in layers if k not in body]
    if missing:
        fail("EXTRA.1", "第 4 段旁白缺少 AI 边界语义：%s" % ",".join(missing), segment=4)
    else:
        ok("EXTRA.1", "AI 边界四层语义齐备：起草 / 复核队列 / 不得直接对外发送 / 不计算金额")
    ratios = []
    for seg in segments:
        for s in seg["shots"]:
            if not s["seconds"]:
                continue
            ratio = len(s["vo"]) / float(s["seconds"])
            ratios.append((ratio, seg["index"], s["id"]))
            if verbose:
                print("     %s 旁白=%d 字 / %ds = %.2f 字/秒" % (s["id"], len(s["vo"]), s["seconds"], ratio))
    slow = [r for r in ratios if r[0] < RATE_MIN]
    fast = [r for r in ratios if r[0] > RATE_MAX]
    if slow:
        WARNS.append("语速偏慢（<%.1f 字/秒）：%s" % (RATE_MIN, ",".join("%s=%.2f" % (r[2], r[0]) for r in slow)))
    if fast:
        WARNS.append("语速偏快（>%.1f 字/秒）：%s" % (RATE_MAX, ",".join("%s=%.2f" % (r[2], r[0]) for r in fast)))
    lo = min(ratios)[0]
    hi = max(ratios)[0]
    print("     语速区间 %.2f–%.2f 字/秒（设计区间 %.1f–%.1f，超出仅告警）" % (lo, hi, RATE_MIN, RATE_MAX))
    ok("EXTRA.2", "%d 镜旁白语速实测 %.2f–%.2f 字/秒" % (len(ratios), lo, hi))


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    verbose = "-v" in sys.argv[1:]
    print("verify_script.py · 带教看板录屏脚本结构校验")
    print("repo root: . (脚本位置 tests/verify_script.py，向上两级)")
    if not MASTER.exists():
        print("FAIL 缺少 %s" % MASTER)
        print("SCRIPT_CHECK_FAILED failed=1")
        return 1
    segments, overview = parse_master()
    demo = parse_demo()
    data = None
    if DEMO_JSON.exists():
        data = json.loads(DEMO_JSON.read_text(encoding="utf-8"))
    check_ac1(segments, overview)
    check_sync(segments)
    check_ac2(segments)
    check_ac3(segments)
    check_ac4(demo, data)
    check_extras(segments, verbose)
    print("")
    print("== 汇总 ==")
    for w in WARNS:
        print("WARN %s" % w)
    print("checks=%d warnings=%d failed=%d" % (len(CHECKS), len(WARNS), len(FAILS)))
    if FAILS:
        print("SCRIPT_CHECK_FAILED failed=%d" % len(FAILS))
        return 1
    print("SCRIPT_CHECK_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

