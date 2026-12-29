"""将共享资料渲染为可离线阅读的单文件 Orbit 主页。
Render the shared profile as a self-contained Orbit page for offline reading.
"""

# 标准库导入 / Standard library imports
import html
import json
from pathlib import Path
from urllib.parse import urlsplit

# 本地模块导入 / Local package imports
from .profile import HTML_LANGS, LANG_ORDER, LINK_ICONS, THEMES, SiteContext


# 每种语言按目标主题提供终端命令和无障碍说明 / Pair commands and accessible labels by target theme
_THEME_LABELS = {
    "en": {
        "dark": ("$ theme --dark", "Switch to dark mode"),
        "light": ("$ theme --light", "Switch to light mode"),
    },
    "zh": {
        "dark": ("$ 主题 --深色", "切换到深色主题"),
        "light": ("$ 主题 --浅色", "切换到浅色主题"),
    },
    "zh-Hant": {
        "dark": ("$ 主題 --深色", "切換到深色主題"),
        "light": ("$ 主題 --淺色", "切換到淺色主題"),
    },
}

# 窄屏提示随页面语言切换 / Localize the narrow-screen calendar hint
_CALENDAR_HINTS = {
    "en": "↔ Scroll to see all months",
    "zh": "↔ 左右滑动查看全年",
    "zh-Hant": "↔ 左右滑動查看全年",
}

# 仅用样式为同一份头像和日历换色 / Recolor a single portrait and calendar through CSS
_STYLE = """/* 页面与终端控件 / Page and terminal controls */
* { box-sizing: border-box }
body {
    margin: 0 auto;
    padding: 20px 0 36px;
    width: min(1080px, 100% - 36px);
    color: var(--ink);
    background: var(--page-bg);
    font: clamp(14px, 1.47vw, 16px)/1.45 ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
}
.pending body { visibility: hidden }
h1, h2, dl, dd, pre, p { margin: 0; font: inherit }
button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; padding: 7px 11px }
a { color: inherit; text-underline-offset: 3px }
:focus-visible { outline: 2px solid var(--blue); outline-offset: 3px }
.topbar, .languages, .calendar-head, .calendar-foot, .legend { display: flex; align-items: center }
.topbar, .calendar-head, .calendar-foot { justify-content: space-between; flex-wrap: wrap; gap: 8px }
.topbar { margin-bottom: 14px; font-size: 14px }
html:not(.ready) .topbar { display: none }
.languages, #theme-toggle { border: 1px solid var(--lv0); border-radius: 9px; background: var(--bg) }
button[aria-pressed="true"] { border-radius: 8px; color: var(--bg); background: var(--teal) }
#theme-toggle, button[aria-pressed="false"]:hover { color: var(--teal) }
#theme-toggle:hover { border-color: var(--teal) }
.card { background: var(--bg); border: 1px solid var(--lv0); border-radius: 16px }

/* 轨道、取景框和字符头像 / Orbit, viewfinder and ASCII portrait */
.profile-card { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 26px; padding: 22px 26px }
.portrait-col { display: flex; flex-direction: column; justify-content: space-between; align-items: center; gap: 14px }
.portrait-col, .heading, .cursor, .added, #active { color: var(--teal) }
.frame { position: relative; padding: 8px 10px }
.frame svg { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none }
.ascii { font-size: clamp(6px, 1.55vw, 10px); font-weight: bold; line-height: 1.1; font-variant-ligatures: none }
.s0 { color: var(--s0) } .s1 { color: var(--s1) } .s2 { color: var(--s2) } .s3 { color: var(--s3) }
.s4 { color: var(--s4) } .s5 { color: var(--s5) } .s6 { color: var(--s6) } .s7 { color: var(--s7) }
.tagline { font-size: 14px; white-space: pre-wrap; overflow-wrap: anywhere; max-width: 40ch; text-align: center }

/* 终端资料与统计 / Terminal fields and statistics */
.info-col { overflow-wrap: anywhere }
.heading { display: flex; align-items: center; font-size: 1.125em; margin-bottom: 8px; gap: 6px }
.heading::before { content: ""; order: 1; flex: 1; height: 1px; margin-left: 8px; background: var(--dim) }
.heading::after { content: ""; order: 2; width: 6px; height: 6px; flex: none; background: var(--gold) }
dl + dl { margin-top: 13px }
.row { display: flex; align-items: baseline; gap: .75ch }
.row > :first-child { color: var(--gold); flex: none; max-width: 48% }
.row > :first-child::after { content: ":" }
.row::before {
    content: ""; order: 1; flex: 1 0 1ch; height: 2px;
    background: radial-gradient(circle, var(--dim) 1px, transparent 1.3px) left center / 9px 2px;
}
.row > :last-child { order: 2; text-align: right; color: var(--blue); min-width: 0 }
.row dd { text-wrap: balance }
.row a:hover { color: var(--teal) }
.info-col h2 { margin-top: 20px }
.stats { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 7% }
.changes { display: flex; justify-content: space-between; color: var(--red) }
.prompt { color: var(--gold); font-size: 21px; line-height: 1; margin-top: 20px }
.cursor { display: inline-block; width: 10px; height: 20px; vertical-align: bottom; background: currentColor }

/* 操作卡片 / Action cards */
.links-grid { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 14px; margin: 14px 0 }
.teal { --accent: var(--teal) } .blue { --accent: var(--blue) } .gold { --accent: var(--gold) }
.links-grid a {
    display: flex; justify-content: center; align-items: center; gap: 16px; position: relative;
    height: 66px; text-decoration: none; font-size: 1.125em;
}
.links-grid a:hover { color: var(--accent); border-color: var(--accent) }
.links-grid a::after { content: ""; position: absolute; inset: auto 16px 3px; height: 3px; background: var(--accent) }
.links-grid svg { width: 27px; height: 27px; stroke: var(--accent); fill: none; stroke-linejoin: round; stroke-width: 2.3 }

/* 小屏只滚动日期网格，保留总览和图例 / Scroll only the grid, keeping totals and the legend visible */
.calendar-card { padding: 18px 0 }
.calendar-head, .calendar-foot { padding: 0 26px }
.calendar-head h2 { font-size: 1.125em }
.calendar-wrap { overflow-x: auto; overflow-y: hidden }
.calendar-wrap svg { display: block; width: 100%; min-width: 864px; margin: -30px 0; font-size: 14px; fill: var(--blue) }
.calendar-wrap rect:hover { stroke: var(--ink); stroke-width: 2px }
.calendar-hint { display: none; margin: 4px 0 10px; color: var(--blue); font-size: 13px; text-align: center }
.calendar-foot { color: var(--blue); font-size: 14px }
.pulse { display: inline-block; margin-left: 1ch; background: var(--teal); width: 8px; height: 8px; border-radius: 50% }
.legend { color: var(--ink); gap: 4px }
.legend i { width: 15px; height: 15px; border-radius: 3px }
.legend span { margin: 0 5px }
.lv0 { fill: var(--lv0); background: var(--lv0) }
.lv1 { fill: var(--lv1); background: var(--lv1) }
.lv2 { fill: var(--lv2); background: var(--lv2) }
.lv3 { fill: var(--lv3); background: var(--lv3) }
.lv4 { fill: var(--lv4); background: var(--lv4) }

/* 窄屏布局 / Narrow layouts */
@media (width < 900px) {
    .profile-card { grid-template-columns: minmax(0, 1fr) }
    .calendar-hint { display: block }
}
@media (width < 560px) {
    body { width: calc(100% - 24px); padding-top: 12px }
    .topbar { font-size: clamp(11px, 3.2vw, 14px) }
    button { padding: 9px 5px }
    .profile-card { padding: 16px 14px }
    .tagline { max-width: 100%; font-size: 12px }
    .stats { grid-template-columns: minmax(0, 1fr) }
    .links-grid { grid-auto-flow: row; gap: 8px }
    .links-grid a { height: 56px }
    .calendar-head, .calendar-foot { padding: 0 14px }
    .calendar-foot { margin-top: 10px }
}

/* 遵循系统动效偏好 / Respect motion preferences */
@media (prefers-reduced-motion: no-preference) {
    .satellite { animation: orbit 10s linear infinite }
    .cursor { animation: blink 1.2s step-end infinite }
    .pulse { animation: twinkle 4s ease-in-out infinite }
    @keyframes orbit {
        0%,100% {transform:translate(0px,0px)}
        12.5% {transform:translate(-5px,7px)}
        25% {transform:translate(-22px,15px)}
        37.5% {transform:translate(-40px,19px)}
        50% {transform:translate(-48px,18px)}
        62.5% {transform:translate(-43px,11px)}
        75% {transform:translate(-26px,3px)}
        87.5% {transform:translate(-8px,-1px)}
    }
    @keyframes blink {50% {opacity:0}}
    @keyframes twinkle {50% {opacity:.3}}
}"""

# 仅在切换语言时重建可变长度的资料和操作列表 / Rebuild variable lists only on language changes
_SCRIPT = """/* 主题与存储 / Theme and storage */
const $ = selector => document.querySelector(selector);
const views = JSON.parse($("#orbit-i18n").textContent), toggle = $("#theme-toggle");
const system = matchMedia("(prefers-color-scheme: dark)");
const save = (key, value) => { try { localStorage.setItem(key, value); } catch {} };
const nextTheme = () => (root.dataset.theme || (system.matches ? "dark" : "light")) === "dark" ? "light" : "dark";
function showTheme() {
    const [command, label] = views[lang].theme[nextTheme()];
    toggle.textContent = command;
    toggle.setAttribute("aria-label", label);
}
system.addEventListener("change", () => { if (!root.dataset.theme) showTheme(); });
toggle.onclick = () => { root.dataset.theme = nextTheme(); save("orbit-theme", root.dataset.theme); showTheme(); };

/* 按当前译文重建链接与图标 / Build links and icons for the selected language */
function anchor(url, label) {
    const a = document.createElement("a");
    a.href = url;
    a.textContent = label;
    if (a.protocol === "https:") { a.target = "_blank"; a.rel = "noopener noreferrer"; }
    return a;
}
const svgNode = tag => document.createElementNS("http://www.w3.org/2000/svg", tag);
const buttons = document.querySelectorAll("[data-set-lang]");
function translate(code) {
    lang = code;
    root.lang = tags[lang];
    const view = views[lang], groups = $("#groups"), links = $(".links-grid");
    buttons.forEach(b => b.setAttribute("aria-pressed", b.dataset.setLang === lang));
    document.querySelectorAll("[data-i18n]").forEach(el => el.textContent = view.text[el.dataset.i18n]);
    document.querySelectorAll(".calendar-wrap text").forEach((el, i) => el.textContent = view.axis[i]);
    groups.textContent = links.textContent = "";
    for (const rows of view.groups) {
        const dl = document.createElement("dl");
        for (const [label, value, href] of rows) {
            const row = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
            row.className = "row";
            const parts = lang === "en" ? label.split(".") : [label];
            parts.forEach((part, i) => {
                if (i) dt.append(".", document.createElement("wbr"));
                dt.append(part);
            });
            if (href) dd.append(anchor(href, value)); else dd.textContent = value;
            row.append(dt, dd);
            dl.append(row);
        }
        groups.append(dl);
    }
    for (const [label, url, slot, icon] of view.links) {
        const a = anchor(url, label), svg = svgNode("svg"), path = svgNode("path");
        a.className = "card " + slot;
        svg.setAttribute("viewBox", "-1 -1 29 29");
        svg.setAttribute("aria-hidden", "true");
        path.setAttribute("d", icon);
        svg.append(path);
        a.prepend(svg);
        links.append(a);
    }
    showTheme();
}
buttons.forEach(b => b.onclick = () => { translate(b.dataset.setLang); save("orbit-lang", lang); });
if (lang === "en") showTheme(); else translate(lang);
root.className = "ready";"""


def _escape(value: object) -> str:
    """统一转义 HTML 文本和带引号的属性值。
    Escape HTML text and quoted attribute values consistently.
    """
    # 先统一数值和字符串，再按 HTML 规则转义 / Convert numbers and strings before HTML escaping
    return html.escape(str(value), quote=True)


def _href(url: str) -> str:
    """为已校验的网页或邮件地址生成链接属性。
    Format attributes for a validated web or mail link.
    """
    # 仅网页链接需要隔离新窗口 / Isolate new windows for web links only
    attrs = f'href="{_escape(url)}"'
    if urlsplit(url).scheme == "https":
        attrs += ' target="_blank" rel="noopener noreferrer"'
    return attrs


def _script_json(payload: dict) -> str:
    """序列化内联数据，阻止文本提前结束脚本元素。
    Serialize inline data without letting text terminate the script element.
    """
    # 键序与分隔符固定，避免离线重建时引入差异 / Fix key order and separators for stable rebuilds
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    # 脚本原始文本中使用 JSON 转义，解析后恢复原文 / Use reversible JSON escapes in script raw text
    return (
        data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
        .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    )


def _palette(name: str) -> str:
    """将卡片色板映射到页面的 CSS 自定义属性。
    Map the card palette to CSS custom properties.
    """
    # 只有页面底色单独定义，卡片和图形均使用共享颜色 / Only the page backdrop is separate
    palette = THEMES[name]
    colors = {"page-bg": "#080e19" if name == "dark" else "#eef4fb"}
    # 保持色阶索引与头像、日历中的类名一致 / Match shade and level indices to graphic classes
    colors.update((key, getattr(palette, key)) for key in ("bg", "ink", "gold", "blue", "dim", "teal", "red"))
    colors.update((f"lv{i}", color) for i, color in enumerate(palette.levels))
    colors.update((f"s{i}", color) for i, color in enumerate(palette.shades))
    # 仅写入固定的主题属性与色值 / Emit the fixed theme properties and colors
    return "".join(f"--{_escape(key)}:{_escape(value)};" for key, value in colors.items())


def render_index_html(context: SiteContext) -> str:
    """预渲染英文主页，并嵌入语言和主题切换所需的数据与脚本。
    Prerender the English site and embed the data and scripts for language and theme changes.

    Args:
        context: 与卡片共用的资料和快照 / Profile and snapshot shared with the cards.

    Returns:
        以换行结尾的独立 HTML5 页面 / Self-contained HTML5 document ending in a newline.
    """
    # 默认视图保证无脚本时也能阅读完整资料 / Keep the full profile readable without JavaScript
    en = context.views["en"]
    metrics = context.snapshot.metrics
    # 数值不随语言变化，统一沿用卡片的千分位格式 / Share the cards' numeric formatting across languages
    stats = {
        "Repos": metrics.repos,
        "Stars": metrics.stars,
        "Commits": f"{metrics.commits:,}",
        "Followers": context.snapshot.followers,
        "Net Lines": f"{metrics.net_lines:,}",
    }
    # 只发送页面需要的译文，不重复头像、日期和统计数字 / Omit shared graphics and counts from translations
    payload = {}
    for code in LANG_ORDER:
        view = context.views[code]
        # 固定文案按键更新，坐标轴按月份再星期的绘制顺序更新 / Key fixed labels and order axis labels by drawing
        payload[code] = {
            "theme": _THEME_LABELS[code],
            "text": {
                **{key: view.ui[key] for key in ("stats", *stats, "Less", "More")},
                "tagline": view.focus_tagline,
                "summary": view.summary,
                "active": view.active_label,
                "calendarHint": _CALENDAR_HINTS[code],
            },
            "axis": [name for _, name in view.month_labels] + list(view.ui["weekdays"]),
            # 译文可单独隐藏资料行或改变按钮种类 / Localized values can hide rows or change button kinds
            "groups": [[(row.label, row.value, row.href) for row in group.rows] for group in view.groups],
            "links": [(link.label, link.url, link.color_slot, LINK_ICONS[link.kind]) for link in view.links],
        }

    # 语言按钮始终显示各自的本名 / Keep each language name in its own script
    languages = "".join(
        f'<button data-set-lang="{_escape(item.code)}" lang="{_escape(HTML_LANGS[item.code])}" '
        f'aria-pressed="{_escape(str(item.is_current).lower())}">{_escape(item.name)}</button>'
        for item in en.navigation
    )
    # 从亮色默认值开始，首绘前按实际主题同步按钮 / Start with the light default and sync before first paint
    command, label = _THEME_LABELS["en"]["dark"]
    dark = _palette("dark")
    # 每行仅在色阶变化时开启新片段，保留空格和换行 / Preserve whitespace and split runs only at shade changes
    portrait = "\n".join(
        "".join(f'<span class="s{_escape(band)}">{_escape(chars)}</span>' for band, chars in row)
        for row in context.ascii_rows
    )
    # 每个资料组独立排版，隐藏项不占空间 / Give each visible group its own definition list
    groups = []
    for group in en.groups:
        rows = []
        for row in group.rows:
            # 仅上下文已附链接的公开联系方式可点击 / Link only public contacts marked by the context
            value = _escape(row.value)
            if row.href:
                value = f'<a {_href(row.href)}>{value}</a>'
            # 转义后在句点后添加软换行，不改变复制文本 / Let escaped labels wrap after dots without altering copied text
            field_label = _escape(row.label).replace(".", ".<wbr>")
            # 中间的引导点由样式补足，不混入复制文本 / Leave leaders to CSS so they stay out of copied text
            rows.append(f'<div class="row"><dt>{field_label}</dt><dd>{value}</dd></div>')
        groups.append(f'<dl>{"".join(rows)}</dl>')

    # 标签带翻译键，数字与增删行数在切换时原位保留 / Key captions while keeping counts in place
    stat_rows = "".join(
        f'<div class="row"><span data-i18n="{_escape(key)}">{_escape(en.ui[key])}</span>'
        f'<span>{_escape(value)}</span></div>'
        for key, value in stats.items()
    )
    # 颜色由按钮位置决定，路径由操作类型决定 / Take color from position and path from action kind
    links = "".join(
        f'<a class="card {_escape(link.color_slot)}" {_href(link.url)}>'
        f'<svg viewBox="-1 -1 29 29" aria-hidden="true"><path d="{_escape(LINK_ICONS[link.kind])}"/></svg>'
        f'{_escape(link.label)}</a>'
        for link in en.links
    )
    # 月份与星期分别对齐共享方格的列和行 / Align month and weekday captions to shared columns and rows
    months = "".join(f'<text x="{_escape(x)}" y="69">{_escape(name)}</text>' for x, name in en.month_labels)
    weekdays = "".join(
        f'<text x="26" y="{_escape(111 + 36 * i)}">{_escape(name)}</text>'
        for i, name in enumerate(en.ui["weekdays"])
    )
    # 上下文已按日期排序，悬停方格即可读取对应日期 / Use the chronological cells and expose dates on hover
    cells = "\n".join(
        f'<rect class="lv{_escape(cell.level)}" x="{_escape(cell.x)}" y="{_escape(cell.y)}" '
        f'width="15" height="15" rx="3"><title>{_escape(cell.iso_date)}</title></rect>'
        for cell in context.calendar_cells
    )
    # 图例复用方格色阶 / Reuse the cell color scale in the legend
    legend = "".join(f'<i class="lv{_escape(i)}"></i>' for i in range(5))

    # 首绘前解析偏好，禁用脚本时原生媒体查询仍能切换主题 / Resolve preferences before paint with CSS for no JS
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>{_escape(context.user)} · Orbit</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%230d1524'/%3E%3Cg transform='rotate(-20 32 32)' stroke='%2364e2c0' stroke-width='3' fill='none'%3E%3Cellipse cx='32' cy='32' rx='27' ry='6'/%3E%3Ccircle cx='32' cy='32' r='14'/%3E%3C/g%3E%3Ccircle cx='56' cy='23' r='5' fill='%23f8be83'/%3E%3C/svg%3E">
<script>
/* 首绘偏好 / First-paint preferences */
const root = document.documentElement, tags = {_script_json(HTML_LANGS)};
const read = key => {{ try {{ return localStorage.getItem(key); }} catch {{}} }};
const saved = read("orbit-theme");
if (saved === "dark" || saved === "light") root.dataset.theme = saved;
const query = new URLSearchParams(location.search).get("lang");
let lang = [query, read("orbit-lang")].find(code => Object.hasOwn(tags, code)) || "en";
root.lang = tags[lang];
root.className = "pending";
</script>
<style>
/* 系统主题与手动选择 / System theme and manual override */
:root, html[data-theme="light"] {{ color-scheme: light; {_palette("light")} }}
@media (prefers-color-scheme: dark) {{
    :root {{ color-scheme: dark; {dark} }}
}}
html[data-theme="dark"] {{ color-scheme: dark; {dark} }}
{_STYLE}
</style>
</head>
<body>
<header class="topbar">
    <div class="languages">{languages}</div>
    <button id="theme-toggle" aria-label="{_escape(label)}">{_escape(command)}</button>
</header>
<main class="card profile-card">
    <div class="portrait-col">
        <svg width="64" height="40" viewBox="-32 -20 64 40" aria-hidden="true">
            <g transform="rotate(-20)" stroke="currentColor" fill="none"><ellipse rx="26" ry="6"/><circle r="12"/></g>
            <circle class="satellite" cx="24" cy="-9" r="3.5" fill="var(--gold)"/>
        </svg>
        <div class="frame">
            <svg viewBox="0 0 396 452" preserveAspectRatio="none" aria-hidden="true">
                <path d="M18 1H1v17M378 1h17v17M18 451H1v-17M378 451h17v-17" fill="none" stroke="var(--dim)" stroke-width="2"/>
            </svg>
            <pre class="ascii" aria-hidden="true">{portrait}</pre>
        </div>
        <p class="tagline" data-i18n="tagline">{_escape(en.focus_tagline)}</p>
    </div>
    <div class="info-col">
        <h1 class="heading">{_escape(context.prompt)}</h1>
        <div id="groups">{"".join(groups)}</div>
        <h2 class="heading" data-i18n="stats">{_escape(en.ui["stats"])}</h2>
        <div class="stats">
            {stat_rows}
            <div class="changes"><span class="added">+{_escape(f"{metrics.added:,}")}</span><span>-{_escape(f"{metrics.deleted:,}")}</span></div>
        </div>
        <p class="prompt" aria-hidden="true">&gt; <span class="cursor"></span></p>
    </div>
</main>
<nav class="links-grid">{links}</nav>
<section class="card calendar-card" aria-labelledby="summary">
    <div class="calendar-head">
        <h2 id="summary" data-i18n="summary">{_escape(en.summary)}</h2>
        <span id="active" data-i18n="active">{_escape(en.active_label)}</span>
    </div>
    <div class="calendar-wrap" tabindex="0">
        <svg viewBox="0 0 1080 258" role="img" aria-labelledby="summary active">
            {months}{weekdays}
            {cells}
        </svg>
    </div>
    <p class="calendar-hint" data-i18n="calendarHint">{_escape(_CALENDAR_HINTS["en"])}</p>
    <div class="calendar-foot">
        <span>ORBIT / <time>{_escape(context.latest_date)}</time><i class="pulse"></i></span>
        <div class="legend">
            <span data-i18n="Less">{_escape(en.ui["Less"])}</span>{legend}<span data-i18n="More">{_escape(en.ui["More"])}</span>
        </div>
    </div>
</section>
<script id="orbit-i18n" type="application/json">{_script_json(payload)}</script>
<script>
{_SCRIPT}
</script>
</body>
</html>
"""


def build_pages(context: SiteContext, docs_dir: Path) -> None:
    """写出静态主页与关闭 Jekyll 的空标记文件。
    Write the static homepage and the empty marker that disables Jekyll.

    Args:
        context: 共用的站点展示数据 / Shared presentation data.
        docs_dir: GitHub Pages 发布目录 / GitHub Pages publishing directory.

    Returns:
        无，直接写入发布目录 / None, writes to the publishing directory.
    """
    # 首次发布时建立站点根目录 / Create the site root on first publication
    docs_dir.mkdir(parents=True, exist_ok=True)
    # 零字节标记让 Pages 直接提供静态文件 / Use an empty marker for static hosting
    (docs_dir / ".nojekyll").write_bytes(b"")
    # 显式指定编码与行尾，保持跨平台字节一致 / Fix encoding and line endings across platforms
    (docs_dir / "index.html").write_text(render_index_html(context), encoding="utf-8", newline="\n")
