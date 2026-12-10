#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
打卡明细归档：把 ntfy 上的打卡消息抓到仓库里，永久保存。

ntfy 免费版消息只在内存里留 12 小时，过期就没了。
这个脚本由 GitHub Actions 每小时执行一次，每次把还在缓存里的消息抓下来，
按 ntfy 消息 id 去重后追加进 dau/archive/<日期>.jsonl。
再按设备号聚合成 dau/day/<日期>.json，算出当天真实人数。

时间一律按北京时间（UTC+8）归日。
"""
import json
import os
import sys
import urllib.request
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

TOPIC = "mmy-dau-7k2p9x4t"
SRC = "https://ntfy.sh/%s/json?poll=1&since=all" % TOPIC
TZ = timezone(timedelta(hours=8))
ROOT = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dau")
)
ARCHIVE = os.path.join(ROOT, "archive")
DAY = os.path.join(ROOT, "day")


def log(msg):
    print("[dau] %s" % msg, flush=True)


def fetch():
    """抓 ntfy 当前还在缓存里的全部消息。失败返回 None（本轮跳过，不算错误）。"""
    req = urllib.request.Request(SRC, headers={"User-Agent": "mmy-dau-archive"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            body = r.read().decode("utf-8", "replace")
    except Exception as e:
        log("抓取失败：%s" % e)
        return None

    out = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            o = json.loads(line)
        except Exception:
            continue
        if o.get("event") != "message":
            continue
        msg = (o.get("message") or "").strip()
        ts = o.get("time") or 0
        mid = o.get("id") or ""
        if not msg or not ts or not mid:
            continue
        out.append({"id": mid, "ts": int(ts), "msg": msg})
    log("ntfy 当前缓存 %d 条" % len(out))
    return out


def parse(msg):
    """消息格式：时间 | 机型 | 版本 | 设备号。对不上就返回 None。"""
    parts = [p.strip() for p in msg.split("|")]
    if len(parts) < 4:
        return None
    return {"t": parts[0], "model": parts[1], "ver": parts[2], "dev": parts[3]}


def day_of(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d")


def load_existing():
    """读已有的归档，返回 (已存在的消息 id 集合, {日期: [记录]})"""
    ids = set()
    by_day = {}
    if not os.path.isdir(ARCHIVE):
        return ids, by_day
    for fn in sorted(os.listdir(ARCHIVE)):
        if not fn.endswith(".jsonl"):
            continue
        date = fn[:-6]
        rows = []
        with open(os.path.join(ARCHIVE, fn), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                rows.append(o)
                if o.get("id"):
                    ids.add(o["id"])
        by_day[date] = rows
    return ids, by_day


def save_jsonl(date, rows):
    os.makedirs(ARCHIVE, exist_ok=True)
    rows = sorted(rows, key=lambda x: x["ts"])
    path = os.path.join(ARCHIVE, date + ".jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def save_day(date, rows):
    """按设备号去重，一台设备一天只算一个人"""
    first = OrderedDict()
    for r in sorted(rows, key=lambda x: x["ts"]):
        dev = r.get("dev") or ""
        if not dev:
            continue
        if dev not in first:
            first[dev] = r
    devices = [
        {"t": r["t"], "model": r["model"], "ver": r["ver"], "dev": dev}
        for dev, r in first.items()
    ]
    obj = {
        "date": date,
        "count": len(devices),
        "raw": len(rows),
        "devices": devices,
    }
    os.makedirs(DAY, exist_ok=True)
    path = os.path.join(DAY, date + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # 人看的版本：沿用 11-10 到 12-08 那批历史文件的格式
    #   11-16 06:26 | vivo V2134A | 1.8.121 | i8mfna
    # 一天一个 dau/<日期>.txt，原始条数，不去重
    txt = os.path.join(ROOT, date + ".txt")
    lines = [
        "%s | %s | %s | %s" % (r.get("t", ""), r.get("model", ""), r.get("ver", ""), r.get("dev", ""))
        for r in sorted(rows, key=lambda x: x["ts"])
    ]
    # 保护历史：仓库里已有的当天文件如果比这次抓到的更全，就不覆盖
    if os.path.exists(txt):
        try:
            with open(txt, encoding="utf-8") as f:
                old_n = sum(1 for line in f if line.strip())
        except Exception:
            old_n = 0
        if old_n > len(lines):
            log("%s 已有 %d 行，多于本次 %d 行，保留原文件" % (date, old_n, len(lines)))
            return obj
    with open(txt, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    return obj


def save_latest(best):
    obj = {
        "date": best["date"],
        "count": best["count"],
        "raw": best["raw"],
        "updated": datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(ROOT, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def save_readme():
    text = """# 打卡归档

由 GitHub Actions 每小时自动抓取一次 ntfy 上的打卡消息，永久保存。

## 看哪儿

- **`<日期>.txt`** —— 一天一个文件，一行一条，就是最直观的那份：
  `12-10 19:31 | vivo V2047A | 1.0.45 | fgdmq1`
  格式和 2026-11-10 到 12-08 那批老文件完全一致，历史连得上。
- `latest.json` —— 最近一天的真实人数
- `day/<日期>.json` —— 某天的设备名单（已按设备号去重）
- `archive/<日期>.jsonl` —— 原始消息，一行一条，带 ntfy 消息 id，用来去重

## 字段说明

`day/<日期>.json`

| 字段 | 含义 |
|---|---|
| `date` | 日期（北京时间） |
| `count` | 去重后的真实设备数 |
| `raw` | 当天收到的原始打卡条数 |
| `devices[].t` | 打卡时间 |
| `devices[].model` | 手机品牌型号 |
| `devices[].ver` | App 版本 |
| `devices[].dev` | 设备号 |

`count` 和 `raw` 对不上是正常的：同一台设备重装、清数据会重复打卡，`raw` 会多算，`count` 才是真实人数。

## 注意

ntfy 免费版消息只保留 12 小时，本仓库每小时抓一次，有 12 倍余量，不会漏。

2026-12-09 和 12-10 早期的明细在启用本流程之前就已经过期，补不回来了，从 12-10 16:30 之后开始是完整的。
"""
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as f:
        f.write(text)


def main():
    msgs = fetch()
    if msgs is None:
        return 0

    known, by_day = load_existing()
    added = 0
    for m in msgs:
        if m["id"] in known:
            continue
        p = parse(m["msg"])
        if not p:
            log("格式对不上，跳过：%s" % m["msg"][:60])
            continue
        date = day_of(m["ts"])
        rec = {
            "id": m["id"],
            "ts": m["ts"],
            "t": p["t"],
            "model": p["model"],
            "ver": p["ver"],
            "dev": p["dev"],
        }
        by_day.setdefault(date, []).append(rec)
        known.add(m["id"])
        added += 1

    if added == 0:
        log("没有新打卡，本轮不写文件")
        return 0

    log("新增 %d 条" % added)
    best = None
    for date, rows in sorted(by_day.items()):
        save_jsonl(date, rows)
        obj = save_day(date, rows)
        log("%s  去重后 %d 人，原始 %d 条" % (date, obj["count"], obj["raw"]))
        if best is None or date > best["date"]:
            best = obj

    if best:
        save_latest(best)
    save_readme()
    return 0


if __name__ == "__main__":
    sys.exit(main())