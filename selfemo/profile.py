"""加载公开资料并为卡片和个人主页准备共用的三语展示数据。
Load public profile settings and prepare localized data for the cards and personal site.
"""

# 标准库导入 / Standard library imports
import os
import re
import tomllib
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
from pathlib import Path
from subprocess import check_output
from urllib.parse import urlsplit

# 本地模块导入 / Local package imports
from .snapshot import Snapshot


@dataclass(frozen=True)
class ThemePalette:
    """统一存放带井号的主题颜色，供 SVG 与 CSS 直接使用。
    Store theme colors with leading hashes for direct use in SVG and CSS.
    """

    bg: str  # 卡片底色 / Card background
    ink: str  # 正文颜色 / Body text
    gold: str  # 字段标签 / Field labels
    blue: str  # 资料值与月份 / Profile values and months
    dim: str  # 分隔线与引导点 / Dividers and dotted leaders
    teal: str  # 标题与新增行 / Headings and additions
    red: str  # 删除行 / Deletions
    levels: tuple[str, str, str, str, str]  # 贡献等级 0 到 4 / Contribution levels 0 to 4
    shades: tuple[str, ...]  # 按灰度递增的八档头像色 / Eight avatar colors in luminance order


@dataclass(frozen=True)
class ProfileConfig:
    """保留多语种配置，延迟到构建各语言视图时选取译文。
    Preserve multilingual settings until each localized view is built.
    """

    github_user: str  # 已校验的 GitHub 用户名 / Validated GitHub username
    prompt: str  # 终端标题 / Terminal heading
    groups: dict[str, dict[str, str | dict[str, str]]]  # 资料分组及原始译文 / Profile groups and translations


@dataclass(frozen=True)
class ProfileRow:
    """把资料行的显示值与可选链接分开。
    Separate the displayed value of a profile row from its optional link.
    """

    key: str  # 翻译表中的字段键 / Field key in the translation table
    label: str  # 本地化字段名 / Localized field name
    value: str  # 脱敏并整理后的显示文本 / Privacy-aware display text
    href: str | None = None  # 仅公开联系方式可点击 / Only public contacts can be linked


@dataclass(frozen=True)
class ProfileGroup:
    """按配置顺序归集可见的资料行。
    Collect visible profile rows in configuration order.
    """

    name: str  # 配置节名 / Configuration section name
    rows: tuple[ProfileRow, ...]  # 当前语言的非空资料行 / Nonempty rows in this language


@dataclass(frozen=True)
class ActionLink:
    """让操作按钮共享链接目标、文案与配色位置。
    Share the target, caption and palette slot of an action button.
    """

    kind: str  # 按钮图标键 / Button icon key
    label: str  # 本地化按钮文本 / Localized button caption
    url: str  # 已校验的目标地址 / Validated destination
    color_slot: str  # 由按钮位置决定的主题色名 / Palette name determined by button position


@dataclass(frozen=True)
class NavItem:
    """描述 README 语言导航中的一项。
    Describe one entry in the README language selector.
    """

    code: str  # 语言资源目录名 / Language asset directory
    name: str  # 语言自称 / Language name in its own script
    url: str  # 对应语言的 GitHub 页面 / GitHub page for this language
    is_current: bool  # 当前语言以粗体显示 / Bold the current language


@dataclass(frozen=True)
class CalendarCell:
    """保存单日贡献等级及其在日历中的位置。
    Store a day's contribution level and position in the calendar.
    """

    iso_date: str  # 用于展示的日期字符串 / Display date in ISO format
    day: date  # 用于格式化月份的日期 / Date for localized month formatting
    level: int  # 贡献色阶索引 / Contribution color index
    col: int  # 从首周算起的周序号 / Week index from the first week
    row: int  # 周日为第零行 / Zero-based row starting on Sunday
    x: float  # 方格左边界 / Left edge of the cell
    y: int  # 方格上边界 / Top edge of the cell
    show_month: bool  # 月初且右侧空间足够 / Month starts with room for its label


@dataclass(frozen=True)
class LocalizedView:
    """集中存放一种语言下的显示内容及导航。
    Gather the display content and navigation for one language.
    """

    lang: str  # 资源语言键 / Asset language key
    lang_name: str  # 展示用语言名 / Display name of the language
    html_lang: str  # HTML 语言标记 / HTML language tag
    readme_filename: str  # 对应的 README 文件名 / Matching README filename
    ui: Mapping[str, object]  # 本地化文案与星期标签 / Localized copy and weekday labels
    groups: tuple[ProfileGroup, ...]  # 可见资料分组 / Visible profile groups
    links: tuple[ActionLink, ...]  # 按展示顺序排列的按钮 / Buttons in display order
    navigation: tuple[NavItem, ...]  # 标明当前语言的导航 / Navigation with current language marked
    focus_tagline: str  # 头像下方的短标语 / Short tagline beneath the avatar
    summary: str  # 年度贡献总数文案 / Annual contribution summary
    active_label: str  # 活跃天数文案 / Active day caption
    month_labels: tuple[tuple[float, str], ...]  # 月份横坐标和文案 / Month positions and labels


@dataclass(frozen=True)
class SiteContext:
    """让各渲染器复用同一份快照、几何数据和本地化内容。
    Share one snapshot, layout and localized content across renderers.
    """

    user: str  # 主页所属账号 / Profile owner
    prompt: str  # 终端提示符 / Terminal prompt
    snapshot: Snapshot  # 头像、统计与日历的共同来源 / Shared avatar, statistics and calendar source
    ascii_rows: tuple[tuple[tuple[int, str], ...], ...]  # 每行的色阶与字符段 / Color bands and text runs by row
    calendar_cells: tuple[CalendarCell, ...]  # 按日期排列的方格 / Cells in chronological order
    active_days: int  # 有贡献的天数 / Days with contributions
    latest_date: str  # 日历末日 / Final calendar date
    views: dict[str, LocalizedView]  # 按语言键索引的视图 / Views keyed by language


# 用户名最长 39 字符，连字符两侧必须是字母或数字 / Limit names to 39 characters with internal single hyphens
GITHUB_USER_PATTERN: re.Pattern[str] = re.compile(
    r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}"
)
LANG_ORDER: tuple[str, ...] = ("en", "zh", "zh-Hant")  # 译文与导航的固定顺序 / Translation and navigation order
HTML_LANGS: dict[str, str] = {"en": "en", "zh": "zh-CN", "zh-Hant": "zh-Hant"}  # 网页语言 / HTML languages
PAGES: dict[str, tuple[str, str]] = {
    "en": ("English", "README.md"),  # 默认主页 / Default profile
    "zh": ("简体中文", "README.zh-CN.md"),  # 简体版 / Simplified Chinese
    "zh-Hant": ("繁體中文", "README.zh-Hant.md"),  # 繁体版 / Traditional Chinese
}
LINK_ICONS: dict[str, str] = {
    "PROJECTS": "M1 5h9l3 3h11v14H1Z M6 13l4 3-4 3m7 0h6",  # 项目目录 / Project folder
    "GITEE": "M22 6H8Q3 6 3 11v7q0 5 5 5h10q5 0 5-5v-5H12v4h6",  # 码云标志 / Gitee mark
    "ACTIVITY": "M1 14h5l4-10 5 19 4-12 3 3h4",  # 活动曲线 / Activity trace
    "EMAIL": "M1 5h24v17H1Z M1 6l12 10L25 6",  # 信封 / Envelope
    "WEBSITE": "M1 13h24M13 1a12 12 0 1 0 .1 0M13 1q-11 12 0 24q11-12 0-24",  # 地球 / Globe
}
THEMES: dict[str, ThemePalette] = {
    "dark": ThemePalette(  # 深色主题 / Dark theme
        bg="#0d1524", ink="#e4ecff", gold="#f8be83", blue="#97dff3",  # 底色与文字 / Background and text
        dim="#536581", teal="#64e2c0", red="#ff8d98",  # 分隔线与强调色 / Dividers and accents
        levels=("#1b2a41", "#364e70", "#338291", "#45c8b5", "#ffd399"),  # 贡献等级 / Contributions
        shades=(  # 深色头像由冷到暖 / Cool-to-warm avatar on dark
            "#263754", "#405877", "#6290ab", "#8ec4d4", "#b7dae2", "#f1d1b2", "#ffdcaa", "#fff2de",
        ),
    ),
    "light": ThemePalette(  # 浅色主题 / Light theme
        bg="#f7faff", ink="#152740", gold="#9c4818", blue="#14598e",  # 底色与文字 / Background and text
        dim="#91a2bb", teal="#007b71", red="#bc3752",  # 分隔线与强调色 / Dividers and accents
        levels=("#e1eaf4", "#b1d9e5", "#66b5c2", "#12818b", "#b85321"),  # 贡献等级 / Contributions
        shades=(  # 浅色头像由浅到深 / Light-to-dark avatar on light
            "#dce7f2", "#b4cce1", "#7da5c0", "#4283a2", "#176284", "#1c476e", "#502f3e", "#823712",
        ),
    ),
}

# 每个词条依次对应 LANG_ORDER 中的三种语言 / Each entry follows the explicit LANG_ORDER sequence
TRANSLATIONS = {
    # 系统与个人资料字段 / System and personal profile fields
    "OS": ("OS", "操作系统", "作業系統"),
    "Uptime": ("Uptime", "运行时间", "運行時間"),
    "Host": ("Host", "所在地区", "所在地區"),
    "Kernel": ("Kernel", "专业方向", "專業方向"),
    "IDE": ("IDE", "开发工具", "開發工具"),
    "Frameworks": ("Frameworks", "技术框架", "技術框架"),
    "Languages.Programming": ("Languages.Programming", "编程语言", "程式設計語言"),
    "Languages.Computer": ("Languages.Computer", "计算机语言", "電腦語言"),
    "Languages.Real": ("Languages.Real", "自然语言", "自然語言"),
    "Focus.AI": ("Focus.AI", "AI 研究方向", "AI 研究方向"),
    "Hobbies.Software": ("Hobbies.Software", "软件爱好", "軟件愛好"),
    "Hobbies.Hardware": ("Hobbies.Hardware", "硬件爱好", "硬件愛好"),
    "Hobbies.Other": ("Hobbies.Other", "兴趣爱好", "興趣愛好"),
    # 联系方式 / Contact fields
    "Email": ("Email", "邮箱", "電郵"),
    "Website": ("Website", "个人网站", "個人網站"),
    "Social": ("Social", "社交平台", "社交平台"),
    # 操作按钮 / Action buttons
    "PROJECTS": ("PROJECTS", "开源项目", "開源項目"),
    "GITEE": ("GITEE", "Gitee", "Gitee"),
    "EMAIL": ("EMAIL", "电子邮件", "電子郵件"),
    "WEBSITE": ("WEBSITE", "个人网站", "個人網站"),
    "ACTIVITY": ("ACTIVITY", "贡献动态", "貢獻動態"),
    # 保密提示与运行时间 / Privacy notice and uptime
    "private": ("Temporarily confidential", "暂时保密", "暫時保密"),
    "age": ("{} year{suffix}", "{} 岁", "{} 歲"),
    "github": ("{} year{suffix} on GitHub", "GitHub 账号 {} 年", "GitHub 帳戶 {} 年"),
    # GitHub 统计 / GitHub statistics
    "stats": ("GitHub Stats", "GitHub 统计", "GitHub 統計"),
    "Repos": ("Repos", "公开仓库", "公開倉庫"),
    "Stars": ("Stars", "获星数", "獲星數"),
    "Commits": ("Commits", "提交次数", "提交次數"),
    "Followers": ("Followers", "关注者", "關注者"),
    "Net Lines": ("Net Lines", "净增行数", "淨增行數"),
    # 贡献日历 / Contribution calendar
    "summary": ("{} contributions in the last year", "过去一年共 {} 次贡献", "過去一年共 {} 次貢獻"),
    "active": ("{} active days", "活跃 {} 天", "活躍 {} 天"),
    "month": ("{0:%b}", "{0.month}月", "{0.month}月"),
    "weekdays": (("Mon", "Wed", "Fri"), ("周一", "周三", "周五"), ("週一", "週三", "週五")),
    "Less": ("Less", "少", "少"),
    "More": ("More", "多", "多"),
}


def display_width(text: object) -> int:
    """按等宽字体的字符格数估算显示宽度。
    Estimate the display width in monospace character cells.

    Args:
        text: 文本或数值 / Text or numeric value.

    Returns:
        排版所需的字符格数 / Character cells needed for layout.
    """
    # 宽字符和全角字符占两格，其余占一格 / Wide and fullwidth characters occupy two cells
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in str(text))


def validate_link_url(url: str) -> str:
    """校验可点击的 HTTPS 或邮件地址。
    Validate a clickable HTTPS or mail link.

    Args:
        url: 未经展示处理的目标地址 / Original link before display formatting.

    Returns:
        校验通过的原始地址 / Original validated URL.
    """
    # 解析器会移除这些控制字符，必须在解析前拒绝 / Reject controls before the parser strips them
    if any(char in url for char in "\r\n\t"):
        raise ValueError("Link URL contains a control character")
    # HTTPS 必须指向非空主机 / Require an actual host for HTTPS
    parsed = urlsplit(url)
    if parsed.scheme == "https" and parsed.hostname:
        return url
    # 收件人必须非空，允许附带邮件参数 / Require a recipient and allow mail query parameters
    if parsed.scheme == "mailto" and parsed.path.strip():
        return url
    raise ValueError("Expected an HTTPS URL with a host or a mailto URL with a recipient")


def load_profile(path: Path) -> ProfileConfig:
    """显式读取公开配置并校验 GitHub 用户名。
    Read public settings on demand and validate the GitHub username.

    Args:
        path: 资料配置文件路径 / Path to the profile TOML file.

    Returns:
        账号、提示符与多语种资料分组 / Account, prompt and multilingual profile groups.
    """
    # 账号信息独立于需要逐行展示的资料分组 / Separate account settings from displayed profile groups
    groups = tomllib.loads(path.read_text(encoding="utf-8"))
    account = groups.pop("account")
    # 用户名用于构造 GitHub 请求及导航路径 / The username becomes part of GitHub request and navigation paths
    github_user = account["github"]
    if not isinstance(github_user, str) or not GITHUB_USER_PATTERN.fullmatch(github_user):
        raise ValueError(f"Invalid GitHub username: {github_user!r}")
    return ProfileConfig(github_user, account["prompt"], groups)


def resolve_uptime(
    mode: str,
    created: str,
    ui: Mapping[str, object],
    *,
    lunar_birthday: str | None = None,
    today: date | None = None,
) -> str:
    """按公开设置显示周岁、账号年限、保密提示或隐藏该行。
    Show age, account age or a privacy notice, or hide the row as configured.

    Args:
        mode: 运行时间显示方式 / Uptime display mode.
        created: GitHub 账号创建日期 / GitHub account creation date.
        ui: 当前语言的文案 / Localized captions.
        lunar_birthday: 可选的农历生日 / Optional lunar birthday.
        today: 指定的计算日期 / Optional reference date.

    Returns:
        本地化运行时间或空字符串 / Localized uptime or an empty string.
    """
    # 空模式不占用卡片行高 / Empty mode reserves no row on the card
    if not mode:
        return ""
    # 空白密钥与未提供生日均显示保密提示 / Treat blank birthday secrets as missing
    birthday = (lunar_birthday or "").strip()
    if mode == "private" or (mode == "age" and not birthday):
        return ui["private"]

    # 固定东八区，避免依赖系统时区数据库 / Use UTC+8 without a system time zone database
    now = today or datetime.now(timezone(timedelta(hours=8))).date()
    # 账号年限按快照中的公历日期计算 / Account age uses the Gregorian date from the snapshot
    if mode == "github":
        born = date.fromisoformat(created)
    elif mode == "age":
        # 只报告格式要求，避免将生日写入错误信息 / Keep the secret out of format errors
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", birthday):
            raise ValueError("Expected LUNAR_BIRTHDAY in YYYY-MM-DD format")
        # 用 Node ICU 反查农历生日对应的公历日期 / Find the Gregorian birth date using Node ICU
        js = """
        const [y, m, d] = process.env.LUNAR_BIRTHDAY.split("-");
        const fmt = new Intl.DateTimeFormat("en-u-ca-chinese", {
            year: "numeric", month: "numeric", day: "numeric", timeZone: "Asia/Shanghai"
        });
        for (let i = 1; i <= 425; i++) {
            const dt = new Date(Date.UTC(+y, 0, i));
            const p = Object.fromEntries(fmt.formatToParts(dt).map(t => [t.type, t.value]));
            if (+p.relatedYear === +y && p.month === String(+m) && +p.day === +d) {
                console.log(dt.toISOString().slice(0, 10));
                process.exit(0);
            }
        }
        process.exit(1);
        """
        # 生日只通过子进程环境传递，命令行保持静态 / Pass the birthday through the environment only
        result = check_output(
            ["node", "-e", js],
            env={**os.environ, "LUNAR_BIRTHDAY": birthday},
            text=True,
            timeout=30,
        )
        born = date.fromisoformat(result.strip())
    else:
        raise ValueError("Expected private, age, github or empty")

    # 尚未到周年日时扣除未满的一年 / Count only completed years as of the reference date
    years = now.year - born.year - ((now.month, now.day) < (born.month, born.day))
    return ui[mode].format(years, suffix="" if years == 1 else "s")


def build_site_context(
    config: ProfileConfig,
    snapshot: Snapshot,
    *,
    lunar_birthday: str | None = None,
    today: date | None = None,
) -> SiteContext:
    """一次构建三种语言与两套主题共用的展示数据。
    Build shared presentation data for all three languages and both themes.

    Args:
        config: 已加载的公开资料 / Loaded public profile.
        snapshot: 当前账号的 GitHub 快照 / GitHub snapshot for this account.
        lunar_birthday: 可选的农历生日 / Optional lunar birthday.
        today: 计算年限时使用的日期 / Optional reference date for age calculations.

    Returns:
        包含头像、日历和三语视图的上下文 / Context with avatar, calendar and localized views.
    """
    # 字符序列的两个前导空格保留最暗区域的留白 / Two leading spaces keep the darkest pixels blank
    ramp = "  .,:;i!+*ox%#M@"
    ascii_rows = []
    # 每行独立分段，防止相邻两行的同色像素合并 / Restart color runs for each 64-pixel row
    for index in range(40):
        pixels = snapshot.pixels[index * 64:index * 64 + 64]
        spans = []
        # 每 32 个灰度值为一个色阶，字符仍按原始灰度选取 / Group by shade but map glyphs per pixel
        for band, group in groupby(pixels, key=lambda p: p // 32):
            # 沿用原头像的非线性亮度曲线 / Preserve the avatar's nonlinear luminance curve
            chars = "".join(ramp[int((p / 255) ** 0.88 * (len(ramp) - 1))] for p in group)
            spans.append((band, chars))
        ascii_rows.append(tuple(spans))

    # 按实际日期排序，贡献等级大于零才算活跃 / Sort by date and count only positive levels as active
    days = sorted((date.fromisoformat(key), level) for key, level in snapshot.days.items())
    active_days = sum(level > 0 for _, level in days)
    # 将第一列对齐到首日所在周的周日 / Align the first column with the preceding or same Sunday
    first = days[0][0].toordinal() - (days[0][0].weekday() + 1) % 7
    # 包含首尾不完整周，均分 980 像素的绘图区 / Fit all weeks, including partial weeks, into 980 pixels
    step = 980 / (((days[-1][0].toordinal() - first) // 7) + 1)
    calendar_cells = []
    for day, level in days:
        # 每周一列，周日到周六依次向下 / Lay out one week per column, Sunday through Saturday
        col, row = divmod(day.toordinal() - first, 7)
        x = round(74 + step * col, 2)
        y = 81 + row * 18
        # 靠近右边界时省略月初标签 / Omit month labels too close to the right edge
        show_month = day.day == 1 and x < 1020
        calendar_cells.append(CalendarCell(day.isoformat(), day, level, col, row, x, y, show_month))

    # 固定按钮目标由已校验的账号构造，所有语言共用 / Build shared GitHub targets from the validated account
    user = config.github_user
    github = f"https://github.com/{user}"
    projects_url = validate_link_url(github + "?tab=repositories")
    activity_url = validate_link_url(github + "?tab=overview#js-contribution-activity")

    # 对每个不同的联系方式只解析一次，资料行与按钮共用原始链接 / Resolve each distinct contact once for rows and buttons
    contact_urls = {}
    for field_key, raw in config.groups["Contact"].items():
        # 同一字段的多种译文可以共用地址 / Translations of a field may share the same URL
        values = {raw[lang] for lang in LANG_ORDER} if isinstance(raw, dict) else {raw}
        for value in values:
            # 隐藏和保密字段均不产生链接 / Never link hidden or private fields
            if not value or value == "private":
                continue
            # 只有符合公开邮箱规则的地址才能生成邮件按钮 / Only eligible public addresses get a mail button
            if field_key == "Email":
                if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
                    contact_urls[field_key, value] = validate_link_url("mailto:" + value)
            # 网站与 Gitee 是按钮目标，其他联系方式也可显示纯文本 / Keep plain text for non-URL contact details
            elif field_key in ("Website", "Gitee") or value.startswith("https://"):
                contact_urls[field_key, value] = validate_link_url(value)

    views = {}
    # 按固定语言顺序选取译文，不依赖页面字典的插入顺序 / Index translations independently of page insertion order
    for index, lang in enumerate(LANG_ORDER):
        ui = {key: values[index] for key, values in TRANSLATIONS.items()}
        lang_name, readme_filename = PAGES[lang]
        # 在判断空值前先选取当前语言，允许单独隐藏一条译文 / Select translations before hiding empty rows
        profile = {
            name: {key: raw[lang] if isinstance(raw, dict) else raw for key, raw in fields.items()}
            for name, fields in config.groups.items()
        }
        groups = []
        contacts = {}
        # 固定组间顺序，各组内沿用 TOML 字段顺序 / Keep section order fixed and TOML field order within sections
        for group_name in ("system", "Languages", "Focus", "Hobbies", "Contact"):
            rows = []
            for field_key, value in profile[group_name].items():
                href = None
                # 仅系统分组的 Uptime 具有日期语义 / Interpret Uptime only in the system section
                if group_name == "system" and field_key == "Uptime":
                    value = resolve_uptime(
                        value, snapshot.created, ui, lunar_birthday=lunar_birthday, today=today,
                    )
                # 用本地化提示替代保密标记，且不附加链接 / Localize private rows without attaching a link
                elif value == "private":
                    value = ui["private"]
                elif group_name == "Contact":
                    # 保留链接完整路径，前缀与尾斜杠仅从显示文本中去除 / Shorten display text only
                    href = contact_urls.get((field_key, value))
                    if href:
                        contacts[field_key] = href
                    value = value.removeprefix("https://").rstrip("/")
                # 隐藏空值，保持分组内行距 / Empty fields consume no row spacing
                if not value:
                    continue
                # 系统与联系方式使用短键，其余字段按分组限定 / Qualify keys outside system and contact
                key = field_key if group_name in ("system", "Contact") else f"{group_name}.{field_key}"
                # 未翻译的专名如 Gitee 保留原文 / Keep untranslated names such as Gitee intact
                rows.append(ProfileRow(key, ui.get(key, key), value, href))
            # 整组隐藏时不留空隙 / Omit spacing for fully hidden groups
            if rows:
                groups.append(ProfileGroup(group_name, tuple(rows)))

        # 项目固定在首位，公开的 Gitee 独占中间位置 / Projects comes first, followed by public Gitee if present
        targets = [("PROJECTS", projects_url)]
        if "Gitee" in contacts:
            targets.append(("GITEE", contacts["Gitee"]))
        # 末位依次选择邮箱、网站或贡献动态 / Prefer email, then website, then activity for the final button
        if "Email" in contacts:
            targets.append(("EMAIL", contacts["Email"]))
        elif "Website" in contacts:
            targets.append(("WEBSITE", contacts["Website"]))
        else:
            targets.append(("ACTIVITY", activity_url))
        # 颜色跟随位置，只有两个按钮时末位仍用蓝色 / The second slot stays blue even with only two buttons
        links = tuple(
            ActionLink(kind, ui[kind], url, color)
            for (kind, url), color in zip(targets, ("teal", "blue", "gold"))
        )

        # 英文指向账号主页，中文版本使用 main 分支上的 README / Link English to the profile and Chinese to main
        navigation = []
        for code in LANG_ORDER:
            name, page = PAGES[code]
            url = github if code == "en" else f"{github}/{user}/blob/main/{page}"
            navigation.append(NavItem(code, name, url, code == lang))

        # 忽略首尾空白，过长或空白的标语改用账号名 / Measure trimmed focus text and use the username if it does not fit
        focus = profile["Focus"].get("AI", "").strip()
        focus_tagline = user
        if 0 < display_width(focus) < 17:
            # 保留逐字间隔与分项斜杠的原有排版 / Preserve letter spacing and separators between topics
            focus_tagline = "   /   ".join(" ".join(topic.strip()) for topic in focus.split(","))

        # 仅英文计数为一时改用单数，保留年度总数的原始分隔符 / Use singular English only for one, preserving digit grouping
        summary = ui["summary"].format(snapshot.total)
        if lang == "en" and snapshot.total == "1":
            summary = "1 contribution in the last year"
        # 活跃天数与贡献总数分别判断单复数 / Inflect active days independently of contribution count
        active_label = ui["active"].format(active_days)
        if lang == "en" and active_days == 1:
            active_label = "1 active day"
        # 月份标签与对应方格共用横坐标 / Anchor month labels to their calendar cells
        month_labels = tuple(
            (cell.x, ui["month"].format(cell.day)) for cell in calendar_cells if cell.show_month
        )
        # 两种输出都消费同一语言的完整视图 / Both outputs consume the same localized view
        views[lang] = LocalizedView(
            lang, lang_name, HTML_LANGS[lang], readme_filename, ui, tuple(groups), links,
            tuple(navigation), focus_tagline, summary, active_label, month_labels,
        )

    # 最后日期取自贡献日历，离线渲染时不随系统日期变化 / Use the calendar end date even when rendering offline
    return SiteContext(
        user, config.prompt, snapshot, tuple(ascii_rows), tuple(calendar_cells),
        active_days, calendar_cells[-1].iso_date, views,
    )
