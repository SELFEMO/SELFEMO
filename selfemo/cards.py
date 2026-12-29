"""用共用展示数据渲染 GitHub 个人资料卡、操作按钮、贡献日历与三语 README。
Render GitHub profile cards, buttons, contribution calendars and multilingual READMEs from shared data.
"""

# 标准库导入 / Standard library imports
from html import escape
from pathlib import Path

# 本地模块导入 / Local package imports
from .profile import LINK_ICONS, THEMES, SiteContext, display_width


def render_svgs(context: SiteContext, lang: str, theme_name: str) -> dict[str, str]:
    """在内存中生成一种语言和主题的整套 SVG。
    Render a complete set of SVGs in memory for one language and theme.

    Args:
        context: 共用的展示数据 / Shared presentation data.
        lang: 语言目录名 / Language directory name.
        theme_name: 深色或浅色主题名 / Dark or light theme name.

    Returns:
        以不含主题后缀的资源名为键的 SVG 文本 / SVG text keyed by asset name without the theme suffix.
    """
    # 一套卡片共用译文和配色 / Share captions and colors across this set of cards
    view = context.views[lang]
    ui = view.ui
    theme = THEMES[theme_name]
    # 完整文档与当前画布的元素分开存放 / Keep completed documents separate from the current drawing
    svgs = {}
    elements = []

    def text(x, y, label, color, size=17, anchor="start"):
        """在指定基线上绘制转义后的文字。
        Draw escaped text on the specified baseline.
        """
        # 数值和用户文本共用同一转义边界 / Escape numeric and user-supplied labels at the same boundary
        elements.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'text-anchor="{anchor}">{escape(str(label))}</text>'
        )

    def box(x, y, width, height, color, radius=0):
        """绘制分隔线、光标或日历方格。
        Draw a divider, cursor or calendar cell.
        """
        # 直角矩形也显式保留圆角属性 / Keep the radius attribute even for square corners
        elements.append(
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{color}"/>'
        )

    def finish(name, width, height, title):
        """封装当前画布并为下一张卡片清空绘图缓冲。
        Wrap the current drawing and clear the element buffer for the next card.
        """
        # 每个文件独立包含三组动画，仅在允许动态效果时启用 / Embed all animations and honor reduced motion
        header = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="monospace" xml:space="preserve">
<title>{escape(title)}</title>
<style>text,tspan {{white-space:pre}}
@media (prefers-reduced-motion:no-preference) {{
.satellite {{animation:orbit 10s linear infinite}}
.cursor {{animation:blink 1.2s step-end infinite}}
.pulse {{animation:twinkle 4s ease-in-out infinite}}
}}

@keyframes orbit {{
0%,100% {{transform:translate(0px,0px)}}
12.5% {{transform:translate(-5px,7px)}}
25% {{transform:translate(-22px,15px)}}
37.5% {{transform:translate(-40px,19px)}}
50% {{transform:translate(-48px,18px)}}
62.5% {{transform:translate(-43px,11px)}}
75% {{transform:translate(-26px,3px)}}
87.5% {{transform:translate(-8px,-1px)}}
}}
@keyframes blink {{50% {{opacity:0}}}}
@keyframes twinkle {{50% {{opacity:.3}}}}
</style>
<rect width="{width}" height="{height}" rx="16" fill="{theme.bg}"/>
'''
        # 闭合标签紧跟最后一个元素，文件末尾只留一个换行 / Close on the last element's line and end with one LF
        svgs[name] = header + "\n".join(elements) + "</svg>\n"
        elements.clear()

    def section(y, title):
        """绘制标题、剩余空间内的分隔线与末端方块。
        Draw a heading, a divider in the remaining space and a terminal square.
        """
        # 标题左侧与资料字段对齐 / Align headings with the profile labels
        text(448, y, title, theme.teal, 18)
        # 每个等宽字符格预留 11 像素 / Reserve 11 pixels per monospace cell
        start = 468 + display_width(title) * 11
        # 长提示符占满行时省略分隔线，避免非正宽度 / Skip nonpositive divider widths for long prompts
        if start < 1045:
            box(start, y - 6, 1045 - start, 1, theme.dim)
        # 末端标记不随标题长度移动 / Keep the end marker fixed regardless of title length
        box(1048, y - 9, 6, 6, theme.gold)

    def field(y, label, value, x=448, end=1054):
        """在一行内对齐字段名、引导点与字段值。
        Align the label, dotted leader and value within one row.
        """
        # 全角字符按两格计，数字按显示文本计 / Count wide glyphs twice and numbers as displayed
        label_width = display_width(label)
        value_width = display_width(value)
        # 给冒号和间隔留出六格，缩小字号时保留浮点精度 / Reserve six cells and retain fractional font sizes
        size = min(17, (end - x) / (0.625 * (label_width + value_width + 6)))
        # 字段名和值分别贴齐左右边界 / Anchor the label and value at opposite edges
        text(x, y, label + ":", theme.gold, size)
        text(end, y, value, theme.blue, size, "end")
        # 跳过冒号和一个空格后开始绘制引导点 / Start the leader after the colon and a space
        start = x + (label_width + 2) * size * 0.62
        # 每点占九像素，字段值前留八像素 / Allow nine pixels per dot with an eight-pixel gap before the value
        dots = int((end - start - value_width * size * 0.62 - 8) / 9)
        if dots > 0:
            text(round(start), y, "." * dots, theme.dim, 14)

    # 终端标题下方从第 65 像素开始排版 / Start the first row at pixel 65 beneath the terminal heading
    section(37, context.prompt)
    y = 65
    # 视图只包含可见分组，整组隐藏时不占高度 / Only visible groups consume vertical space
    for group in view.groups:
        for row in group.rows:
            # 各组内保持相同的基线间距 / Use a uniform baseline interval within each group
            field(y, row.label, row.value)
            y += 23
        # 最后一组结束后也保留组间距 / Keep the trailing gap after the last group too
        y += 13

    # 短资料也要给左侧头像留足高度 / Reserve room for the portrait even with a short profile
    y = max(438, y + 6)
    section(y, ui["stats"])
    # 仓库与星标位于两列首行 / Pair repositories and stars in the first row
    metrics = context.snapshot.metrics
    field(y + 27, ui["Repos"], metrics.repos, end=713)
    field(y + 27, ui["Stars"], metrics.stars, 763)
    # 提交数带千分位，关注者数量沿用原始整数 / Group commit digits and leave followers ungrouped
    field(y + 51, ui["Commits"], f"{metrics.commits:,}", end=713)
    field(y + 51, ui["Followers"], context.snapshot.followers, 763)
    # 净增行数在左列，右列分色显示增删明细 / Show net lines on the left and color the breakdown on the right
    field(y + 75, ui["Net Lines"], f"{metrics.net_lines:,}", end=713)
    text(763, y + 75, f"+{metrics.added:,}", theme.teal)
    text(1054, y + 75, f"-{metrics.deleted:,}", theme.red, 17, "end")
    # 提示符静止，只有紧随其后的光标闪烁 / Blink only the cursor following the fixed prompt
    text(448, y + 116, ">", theme.gold, 21)
    elements.append('<g class="cursor">')
    box(471, y + 99, 10, 20, theme.teal)
    elements.append("</g>")

    # 头像与边框以整个画布的整数中线为基准 / Center the portrait and frame on the canvas midpoint
    height = y + 141
    center = height // 2
    # 同一色阶的连续字符共用一个 tspan / Put each run of equal luminance band in a single tspan
    for index, row in enumerate(context.ascii_rows):
        spans = "".join(
            f'<tspan fill="{theme.shades[band]}">{escape(chars)}</tspan>' for band, chars in row
        )
        # 保留字符段间的原始空白及 11 像素行距 / Preserve whitespace between runs and the 11-pixel row pitch
        elements.append(
            f'<text x="222" y="{center - 211 + 11 * index}" font-size="10" text-anchor="middle" '
            f'font-weight="bold">{spans}</text>'
        )
    # 先绘制上方两角，再绘制下方两角 / Draw the upper corners before the lower pair
    for x, sy in ((24, center - 226), (420, center - 226), (24, center + 226), (420, center + 226)):
        # 每条边从角点向内延伸 17 像素 / Extend both arms 17 pixels inward from each corner
        dx = 1 if x < 200 else -1
        dy = 1 if sy < center else -1
        elements.append(
            f'<path d="M{x + dx * 17} {sy}H{x}v{dy * 17}" fill="none" stroke="{theme.dim}" stroke-width="2"/>'
        )
    # 行星与轨道共用旋转中心，卫星单独运动 / Rotate the planet and ring together and animate the satellite separately
    elements.append(
        f'<g transform="translate(222 36) rotate(-20)" stroke="{theme.teal}" fill="none">'
        '<ellipse rx="26" ry="6"/><circle r="12"/></g>'
    )
    elements.append(f'<circle class="satellite" cx="246" cy="27" r="3.5" fill="{theme.gold}"/>')
    # 标语相对底边定位，跟随资料卡高度 / Position the tagline relative to the card's bottom edge
    text(222, height - 25, view.focus_tagline, theme.teal, 14, "middle")
    finish("profile", 1080, height, context.user + " · Orbit")

    # 按钮编号与 README 中的链接顺序一致 / Match button indices to the README link order
    for index, link in enumerate(view.links):
        # 图标和下划线共用按钮所在位置的强调色 / Use the slot's accent for both icon and underline
        accent_color = getattr(theme, link.color_slot)
        box(16, 60, 328, 3, accent_color)
        # 图标按按钮类型选择，不依赖译文 / Select the icon by kind independently of the translated caption
        elements.append(
            f'<path d="{LINK_ICONS[link.kind]}" transform="translate(105 18)" stroke="{accent_color}" '
            'fill="none" stroke-linejoin="round" stroke-width="2.3"/>'
        )
        # 可见文字与辅助阅读标题保持一致 / Use the same caption for visible text and the accessible title
        text(148, 38, link.label, theme.ink, 18)
        finish(f"link{index}", 360, 66, link.label)

    # 年度贡献和活跃天数共用顶部基线 / Align annual contributions and active days on one baseline
    text(26, 36, view.summary, theme.ink, 18)
    text(1054, 36, view.active_label, theme.teal, 16, "end")
    # 月份标签依日期排列，随对应的月初方格依次取用 / Consume month labels alongside their matching cells
    months = iter(view.month_labels)
    for cell in context.calendar_cells:
        # 保持月份标签紧邻且先于当日方格 / Emit the month immediately before its first day's cell
        if cell.show_month:
            x, month = next(months)
            text(x, 69, month, theme.blue, 14)
        # 两种主题共用方格位置，仅替换等级颜色 / Share positions between themes and vary only the level colors
        box(cell.x, cell.y, 15, 15, theme.levels[cell.level], 3)
    # 隔行标注周一、周三和周五 / Label alternate rows for Monday, Wednesday and Friday
    for index, label in enumerate(ui["weekdays"]):
        text(26, 111 + index * 36, label, theme.ink, 14)
    # 页脚日期取日历末日，离线渲染也保持一致 / Use the calendar end date for a stable offline footer
    text(26, 237, "ORBIT  /  " + context.latest_date, theme.blue, 14)
    # 图例从左到右依次显示五档贡献色 / Show the five contribution levels from left to right
    text(857, 237, ui["Less"], theme.ink, 14)
    for index, color in enumerate(theme.levels):
        box(901 + 19 * index, 224, 15, 15, color, 3)
    text(1003, 237, ui["More"], theme.ink, 14)
    # 日期后的脉冲点位于最后一个绘图层 / Paint the pulsing date marker last
    elements.append(f'<circle class="pulse" cx="242" cy="232" r="4" fill="{theme.teal}"/>')
    finish("calendar", 1080, 258, view.summary)
    return svgs


def render_readme(context: SiteContext, lang: str) -> str:
    """生成带语言导航和深浅主题图片的 README 文本。
    Render a README with language navigation and theme-aware pictures.

    Args:
        context: 共用的展示数据 / Shared presentation data.
        lang: 语言目录名 / Language directory name.

    Returns:
        以一个换行结尾的 Markdown 文本 / Markdown text ending with a single newline.
    """
    # 导航、按钮和日历标题均来自同一语言视图 / Keep navigation, buttons and calendar captions in one language
    view = context.views[lang]

    def picture(name, label, width=100):
        """为深浅主题配对同一资源的两张图片。
        Pair dark and light variants of one asset.
        """
        # 各语言的 README 都从仓库根目录引用图片 / Resolve every localized README image from the repository root
        path = f"./assets/{lang}/{name}"
        # 深色偏好匹配 source，其余情况使用浅色图片 / Match dark mode explicitly and use light images otherwise
        return (
            f'<picture><source media="(prefers-color-scheme: dark)" srcset="{path}-dark.svg">'
            f'<img width="{width}%" src="{path}-light.svg" alt="{escape(label)}"></picture>'
        )

    # 当前语言加粗，其余链接沿用账号主页或 main 分支地址 / Bold this language and keep profile or main links
    navigation = " · ".join(
        f"**{item.name}**" if item.is_current else f"[{item.name}]({item.url})"
        for item in view.navigation
    )
    # 资料卡和日历各自占满一行 / Give the profile and calendar their own full-width rows
    profile = picture("profile", context.user + " · Orbit")
    calendar = picture("calendar", view.summary)
    # 预留百分之零点一，避免并排按钮换行 / Leave 0.1 percent free to keep buttons on one line
    width = round(99.9 / len(view.links), 1)
    # 链接之间不插入空白，地址仅在写入属性时转义 / Join anchors without spaces and escape URLs at output
    buttons = "".join(
        f'<a href="{escape(link.url)}">{picture("link" + str(index), link.label, width)}</a>'
        for index, link in enumerate(view.links)
    )
    # 段落间保留一个空行 / Separate the four blocks with one blank line
    return "\n\n".join((navigation, profile, buttons, calendar)) + "\n"


def build_readme_assets(context: SiteContext, root: Path) -> None:
    """将各语言的 README 与配套 SVG 写入仓库。
    Write localized READMEs and their SVG assets to the repository.

    Args:
        context: 共用的展示数据 / Shared presentation data.
        root: 仓库根目录 / Repository root.

    Returns:
        无返回值，文件写入指定目录 / None, files are written under the specified root.
    """
    # 资源目录使用语言键，README 则保留各自的文件名 / Use language keys for assets and localized README filenames
    for lang, view in context.views.items():
        directory = root / "assets" / lang
        directory.mkdir(parents=True, exist_ok=True)
        # 同一目录内以主题后缀区分两套卡片 / Distinguish the two sets by theme suffix within one directory
        for theme_name in THEMES:
            for name, svg in render_svgs(context, lang, theme_name).items():
                # 显式使用 UTF-8 和 LF，避免平台改变文件字节 / Keep UTF-8 and LF stable across platforms
                path = directory / f"{name}-{theme_name}.svg"
                path.write_text(svg, encoding="utf-8", newline="\n")
        # 两套图片写完后再写对应的 README / Write the matching README after both image sets
        (root / view.readme_filename).write_text(render_readme(context, lang), encoding="utf-8", newline="\n")
