#!/usr/bin/env python3
"""生成「按年排列的 PR 时间线」SVG：每年一条线，从账号注册年份画到今年，线上的点是已合并的 PR。

用法：
    python generate.py --user Yaki-Blake --out assets/pr-timeline.svg --dark-out assets/pr-timeline-dark.svg

环境变量 GH_TOKEN 可选：设置后带 Authorization 头请求，避免在 CI 里被匿名限流。
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

THEMES = {
    "light": {
        "bg": "#ffffff",
        "title": "#1f2328",
        "text": "#59636e",
        "line": "#d1d9e0",
        "line_progress": "#8c959f",
        "glow": "#ffffff",
        "dot_old": (185, 225, 194),
        "dot_new": (45, 164, 78),
        "dot_deep": (15, 83, 35),
    },
    "dark": {
        "bg": "#0d1117",
        "title": "#f0f6fc",
        "text": "#9198a1",
        "line": "#3d444d",
        "line_progress": "#6e7681",
        "glow": "#0d1117",
        "dot_old": (46, 160, 67),
        "dot_new": (165, 255, 190),
        "dot_deep": (26, 127, 55),
    },
}
MONTHS = ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"]
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', Helvetica, Arial, sans-serif"


def api_get(url, token=None):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "pr-timeline-generator",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_data(user, token):
    """返回 (账号注册日期, 全部 PR 列表)。"""
    created = datetime.strptime(api_get(f"https://api.github.com/users/{user}", token)["created_at"], "%Y-%m-%dT%H:%M:%SZ").date()
    prs, page = [], 1
    while True:
        query = urllib.parse.quote(f"is:pr author:{user}")
        items = api_get(f"https://api.github.com/search/issues?q={query}&per_page=100&page={page}", token).get("items", [])
        prs.extend(items)
        if len(items) < 100:
            break
        page += 1
    return created, prs


def mix(a, b, t):
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def render(user, created, prs, theme):
    t = THEMES[theme]
    today = date.today()
    years = list(range(created.year, today.year + 1))

    merged = [p for p in prs if p.get("pull_request", {}).get("merged_at")]
    open_n = sum(1 for p in prs if p["state"] == "open")
    closed_n = len(prs) - len(merged) - open_n
    rate = f"{len(merged) / (len(merged) + closed_n) * 100:.0f}%" if merged or closed_n else "—"

    def merged_date(p):
        return datetime.strptime(p["pull_request"]["merged_at"], "%Y-%m-%dT%H:%M:%SZ").date()

    first = min(merged_date(p) for p in merged) if merged else today
    span = max((today - first).days, 1)

    left, right, count_w = 150, 24, 120
    width = 860
    plot_w = width - left - right - count_w
    row_h, header_h, top_pad = 72, 96, 28
    height = top_pad + header_h + row_h * len(years) + 44
    r = 6

    def x_of(d):
        # 一条线就是一年：按当年第几天线性映射到 1 月~12 月
        days_in_year = 366 if (d.year % 4 == 0 and (d.year % 100 != 0 or d.year % 400 == 0)) else 365
        return left + plot_w * ((d.timetuple().tm_yday - 1) / days_in_year)

    def color_of(d):
        return mix(t["dot_old"], t["dot_new"], 1 - (today - d).days / span)

    out = []
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{FONT}">')
    out.append(f'<rect width="{width}" height="{height}" rx="12" fill="{t["bg"]}"/>')

    # 顶部总计数
    y0 = top_pad + 22
    out.append(f'<text x="{left}" y="{y0}" font-size="20" font-weight="600" fill="{t["title"]}">PR 时间线</text>')
    stats = [("Merged", len(merged)), ("Open", open_n), ("Closed", closed_n), ("合并率", rate)]
    def text_w(s, cjk_w, ascii_w):
        return sum(cjk_w if ord(c) > 0x2E80 else ascii_w for c in s)

    sx = width - right
    for label, value in reversed(stats):
        lw = text_w(label, 13, 7.2)
        out.append(f'<text x="{sx - lw:.1f}" y="{y0}" font-size="13" fill="{t["text"]}">{esc(label)}</text>')
        sx -= lw + 10 + text_w(str(value), 20, 12.5)
        out.append(f'<text x="{sx:.1f}" y="{y0}" font-size="20" font-weight="600" fill="{t["title"]}">{value}</text>')
        sx -= 40
    out.append(f'<text x="{left}" y="{y0 + 26}" font-size="12" fill="{t["text"]}">@{esc(user)} · 每年一条线 · 点是已合并的 PR · 点越大=当天合并越多 · {today.isoformat()} 更新</text>')

    # 月份刻度
    axis_y = top_pad + header_h - 14
    for m in range(12):
        # 每 1/12 宽一个月，和 x_of() 的按天映射在平年里对齐
        x = left + plot_w * m / 12
        if m:
            out.append(f'<line x1="{x:.1f}" y1="{axis_y}" x2="{x:.1f}" y2="{axis_y + 6}" stroke="{t["line"]}" stroke-width="1"/>')
        out.append(f'<text x="{x:.1f}" y="{axis_y - 6}" font-size="11" fill="{t["text"]}" text-anchor="middle">{MONTHS[m]}</text>')

    for i, year in enumerate(years):
        cy = top_pad + header_h + row_h * i + row_h / 2
        x_end = width - right - count_w
        is_current = year == today.year
        line_x2 = x_of(date(year, 12, 31)) if not is_current else x_of(today)
        out.append(f'<line x1="{left}" y1="{cy}" x2="{x_end:.1f}" y2="{cy}" stroke="{t["line"]}" stroke-width="2" stroke-linecap="round"/>')
        out.append(f'<line x1="{left}" y1="{cy}" x2="{line_x2:.1f}" y2="{cy}" stroke="{t["line_progress"]}" stroke-width="2" stroke-linecap="round"/>')
        out.append(f'<text x="{left - 14}" y="{cy + 5}" font-size="16" font-weight="600" fill="{t["title"]}" text-anchor="end">{year}</text>')

        # 同一天合并多个 PR 时点不位移：数量越多点越大（面积和数量成正比），并在点上方标数字
        by_day = {}
        for p in merged:
            d = merged_date(p)
            if d.year == year:
                by_day.setdefault(d, []).append(p)
        glows, dots, last_lx = [], [], None
        for d, group in sorted(by_day.items()):
            x, n = x_of(d), len(group)
            color = color_of(d)
            rr = r * (n ** 0.5 if n > 1 else 1)
            group.sort(key=lambda p: p["number"])
            label = "\n".join(
                f"#{p['number']} {p['title']}\n{p['repository_url'].rsplit('/repos/', 1)[-1]} · {d.isoformat()} 合并"
                for p in group
            )
            glows.append(f'<circle cx="{x:.1f}" cy="{cy}" r="{rr + 2.5:.1f}" fill="{t["glow"]}"/>')
            dots.append(
                f'<g><title>{esc(label)}</title>'
                f'<circle cx="{x:.1f}" cy="{cy}" r="{rr:.1f}" fill="{color}"/></g>'
            )
            if n > 1:
                # 相邻两天的数字会叠在一起，向右错开一点
                lx = x if last_lx is None else max(x, last_lx + 15)
                last_lx = lx
                dots.append(
                    f'<text x="{lx:.1f}" y="{cy - rr - 5:.1f}" font-size="12" font-weight="600" fill="{t["title"]}" '
                    f'text-anchor="middle" paint-order="stroke" stroke="{t["bg"]}" stroke-width="3">{n}</text>'
                )
        # 先画完所有底衬再画点，否则相邻点的底衬会把旁边已画好的点咬掉一块
        out.extend(glows)
        out.extend(dots)
        n = sum(len(g) for g in by_day.values())
        if n:
            out.append(f'<text x="{x_end + 16}" y="{cy + 5}" font-size="13" fill="{t["text"]}">{n} merged</text>')

    out.append("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dark-out")
    ap.add_argument("--data", help="可选：从本地 JSON 文件读取 PR 列表而不是请求 API（调试用）")
    a = ap.parse_args()

    token = os.environ.get("GH_TOKEN")
    if a.data:
        with open(a.data, encoding="utf-8") as f:
            blob = json.load(f)
        created, prs = date.fromisoformat(blob["created"]), blob["prs"]
    else:
        created, prs = fetch_data(a.user, token)

    for path, theme in [(a.out, "light")] + ([(a.dark_out, "dark")] if a.dark_out else []):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(render(a.user, created, prs, theme))
        print(f"wrote {path}")


if __name__ == "__main__":
    sys.exit(main())
