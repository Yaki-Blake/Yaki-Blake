#!/usr/bin/env python3
"""仿照 yoshi389111/github-profile-3d-contrib 的等距方块图，画「每天合并了几个 PR」：一天一格，合并越多柱子越高。

用法：
    python generate_bars.py --user Yaki-Blake --out assets/pr-merge-3d.svg --dark-out assets/pr-merge-3d-dark.svg

环境变量 GH_TOKEN 可选；--data 指向 generate.py 导出的 data.json 时不请求 API。
"""
import argparse
import bisect
import json
import math
import os
import sys
from datetime import date, timedelta

import generate

THEMES = {
    "light": dict(fg="#00000f", bg="#ffffff", weak="gray", strong="#111133",
                  levels=[((239, 239, 239), (200, 200, 200), (167, 167, 167)), ((216, 232, 135), (181, 194, 113), (151, 162, 95)),
                           ((140, 197, 105), (117, 165, 88), (98, 138, 74)), ((71, 160, 66), (59, 134, 55), (50, 112, 46)),
                           ((29, 106, 35), (24, 89, 29), (20, 74, 25))],
                  merged="#2da44e", opened="#dbab09", closed="#8c959f"),
    "dark": dict(fg="#eeeeff", bg="#00000f", weak="#aaaaaa", strong="#ffc837",
                 levels=[((68, 68, 68), (57, 57, 57), (48, 48, 48)), ((27, 125, 40), (23, 105, 33), (19, 88, 28)),
                         ((36, 167, 54), (30, 140, 45), (25, 117, 38)), ((45, 209, 67), (38, 175, 56), (31, 146, 47)),
                         ((87, 218, 105), (73, 182, 88), (61, 153, 74))],
                 merged="#2dd36b", opened="#ffc837", closed="#aaaaaa"),
}
W, H = 1280, 850
WEEKS, STEP_X, STEP_Y = 53, 20, 11.547
ORIGIN = (140, 154.18)


def rgb(c):
    return "rgb(%d, %d, %d)" % c


def render(user, prs, t, today):
    def md(p):
        return date.fromisoformat(p["pull_request"]["merged_at"][:10])

    merged = [p for p in prs if p.get("pull_request", {}).get("merged_at")]
    open_n = sum(1 for p in prs if p["state"] == "open")
    closed_n = len(prs) - len(merged) - open_n
    per_day = {}
    for p in merged:
        per_day[md(p)] = per_day.get(md(p), 0) + 1

    # 从「今天往前 52 周、对齐到周日」开始铺格子，7 行是一周里的 7 天
    start = today - timedelta(days=today.weekday() + 6 + 52 * 7)
    first_day = min(per_day) if per_day else today

    def level(n):
        return 0 if n == 0 else 1 if n == 1 else 2 if n <= 3 else 3 if n <= 6 else 4

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
           f'<style>* {{ font-family: "Ubuntu", "Helvetica", "Arial", "Noto Sans SC", "Microsoft YaHei", sans-serif; }}'
           f'.fill-fg {{ fill: {t["fg"]}; }} .fill-bg {{ fill: {t["bg"]}; }} .fill-weak {{ fill: {t["weak"]}; }}'
           f' .fill-strong {{ fill: {t["strong"]}; }} .stroke-weak {{ stroke: {t["weak"]}; }}</style>',
           f'<rect x="0" y="0" width="{W}" height="{H}" class="fill-bg"></rect>']

    # 和原图一样：越靠右下角的格子越晚出界，只画落在画布内的
    for week in range(WEEKS + 1):
        for row in range(7):
            d = start + timedelta(days=week * 7 + row)
            if d > today:
                break
            x = ORIGIN[0] - STEP_X * row + STEP_X * week
            y = ORIGIN[1] + STEP_Y * row + STEP_Y * week
            if y > H - 40:
                continue
            n = per_day.get(d, 0)
            lv = level(n)
            top, left, right = (rgb(c) for c in t["levels"][lv])
            h = 2.6 if n == 0 else 2.6 + 23 * math.log10(n + 1)
            # 柱子越高，整组越往上提，侧面才不会被后面画的格子盖住（和原图一致）
            y -= (h - 2.6) * 1.1547
            label = f"{d.isoformat()} · {n} merged" if n else f"{d.isoformat()} · 无合并"
            out.append(
                f'<g transform="translate({x:.2f} {y:.2f})"><title>{label}</title>'
                f'<rect stroke="none" x="0" y="0" width="18" height="18" transform="skewY(-30) skewX(40.89) scale(1 1.15)" fill="{top}"></rect>'
                f'<rect stroke="none" x="0" y="0" width="18" height="{h:.2f}" transform="skewY(30) scale(1 1.15)" fill="{left}"></rect>'
                f'<rect stroke="none" x="0" y="0" width="18" height="{h:.2f}" transform="translate(18 10.39) skewY(-30) scale(1 1.15)" fill="{right}"></rect>'
                f'</g>')

    # 右上：状态环 + 图例
    cx, cy, r_out, r_in = 980, 250, 90, 55
    total = max(len(prs), 1)
    segs = [("Merged", len(merged), t["merged"]), ("Open", open_n, t["opened"]), ("Closed", closed_n, t["closed"])]
    angle = -math.pi / 2
    for name, v, color in segs:
        if v == 0:
            continue
        sweep = v / total * 2 * math.pi
        a2 = angle + sweep
        x1, y1 = cx + r_out * math.cos(angle), cy + r_out * math.sin(angle)
        x2, y2 = cx + r_out * math.cos(a2), cy + r_out * math.sin(a2)
        x3, y3 = cx + r_in * math.cos(a2), cy + r_in * math.sin(a2)
        x4, y4 = cx + r_in * math.cos(angle), cy + r_in * math.sin(angle)
        big = 1 if sweep > math.pi else 0
        out.append(
            f'<g><title>{name}: {v}</title><path fill="{color}" d="M{x1:.2f} {y1:.2f} A{r_out} {r_out} 0 {big} 1 {x2:.2f} {y2:.2f}'
            f' L{x3:.2f} {y3:.2f} A{r_in} {r_in} 0 {big} 0 {x4:.2f} {y4:.2f} Z"></path></g>')
        angle = a2
    for i, (name, v, color) in enumerate(segs):
        yy = cy - 45 + i * 36
        out.append(f'<rect x="{cx + 120}" y="{yy - 14}" width="18" height="18" fill="{color}"></rect>'
                   f'<text x="{cx + 146}" y="{yy}" font-size="20" class="fill-fg">{name} {v}</text>')

    # 左下：总数
    rate = f"{len(merged) / (len(merged) + closed_n) * 100:.0f}%" if merged or closed_n else "—"
    out.append(f'<text style="font-size: 32px; font-weight: bold;" x="384" y="830" text-anchor="end" class="fill-strong">{len(merged)}</text>')
    out.append(f'<text style="font-size: 24px;" x="394" y="830" text-anchor="start" class="fill-fg">merged PRs</text>')
    out.append(f'<text style="font-size: 20px;" x="640" y="830" text-anchor="start" class="fill-fg">PR {len(prs)} · Open {open_n} · Closed {closed_n} · 合并率 {rate}</text>')
    out.append(f'<text style="font-size: 16px;" x="1260" y="20" dominant-baseline="hanging" text-anchor="end" class="fill-weak">{first_day.isoformat()} / {today.isoformat()} · @{user}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dark-out")
    ap.add_argument("--data")
    a = ap.parse_args()

    if a.data:
        with open(a.data, encoding="utf-8") as f:
            blob = json.load(f)
        prs = blob["prs"]
    else:
        prs = generate.fetch_data(a.user, os.environ.get("GH_TOKEN"))[1]

    targets = [(a.out, "light")] + ([(a.dark_out, "dark")] if a.dark_out else [])
    for path, theme in targets:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(render(a.user, prs, THEMES[theme], date.today()))
        print(f"wrote {path}")


if __name__ == "__main__":
    sys.exit(main())
