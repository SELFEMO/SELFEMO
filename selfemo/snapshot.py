"""从 GitHub 采集头像、仓库统计与贡献日历，并管理本地离线快照。
Fetch GitHub avatar pixels, repository metrics and contributions, and cache them for offline use.
"""

# 标准库导入 / Standard library imports
import json
import os
import re
from collections.abc import Mapping
from dataclasses import astuple, dataclass
from html.parser import HTMLParser
from pathlib import Path
from shutil import which
from subprocess import check_output
from time import sleep
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class GitHubMetrics:
    """按快照缓存的六项顺序保存仓库统计。
    Store repository metrics in the six-field order used by the snapshot cache.
    """

    repos: int  # 公开仓库总数，含 fork / All public repositories including forks
    stars: int  # 全部公开仓库的星标总数 / Stars across all public repositories
    sources: int  # 排除 fork 和主页后的源码仓库数 / Source repositories excluding forks and the profile
    commits: int  # 本人在源码仓库的提交数 / User commits in source repositories
    added: int  # 本人新增的代码行数 / Lines added by the user
    deleted: int  # 本人删除的代码行数 / Lines deleted by the user

    @property
    def net_lines(self) -> int:
        """计算代码净增行数，允许结果为负。
        Compute the signed change in line count.
        """
        return self.added - self.deleted


@dataclass(frozen=True)
class Snapshot:
    """为所有语言和主题提供同一次采集的 GitHub 数据。
    Share a single GitHub data capture across languages and themes.
    """

    user: str  # 快照所属账号 / GitHub account that owns the snapshot
    pixels: tuple[int, ...]  # 按行排列的 64×40 灰度头像 / Row-major 64×40 grayscale avatar
    metrics: GitHubMetrics  # 仓库与个人贡献统计 / Repository and user contribution metrics
    created: str  # 账号创建日期 / Account creation date (YYYY-MM-DD)
    followers: int  # 账号关注者人数 / Account follower count
    days: dict[str, int]  # 每天的贡献等级 / Calendar dates mapped to levels 0–4
    total: str  # 保留 GitHub 千位分隔符的年度总数 / Annual total with GitHub's digit grouping

    def to_dict(self) -> dict[str, object]:
        """将快照序列化为七键缓存结构。
        Serialize the snapshot to the seven-key cache format.
        """
        # 像素和统计均写成 JSON 数组，统计第三项始终为源码仓库数 / Keep sources at index 2 of the metrics array
        return {
            "user": self.user,
            "pixels": list(self.pixels),
            "metrics": list(astuple(self.metrics)),
            "created": self.created,
            "followers": self.followers,
            "days": self.days,
            "total": self.total,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object], expected_user: str) -> "Snapshot":
        """在缓存入口校验账号、头像、统计与日历并还原快照。
        Validate the account, avatar, metrics and calendar when decoding the cache.
        """
        # 禁止复用其他账号的离线数据 / Reject cached data from another account
        if raw.get("user") != expected_user:
            raise ValueError(f"Snapshot does not belong to {expected_user}")

        # 每个头像像素对应一个无符号字节 / Each avatar pixel represents one unsigned byte
        pixels = raw.get("pixels")
        if not isinstance(pixels, list) or len(pixels) != 2560 or any(
            type(pixel) is not int or not 0 <= pixel <= 255 for pixel in pixels
        ):
            raise ValueError("Expected 2560 grayscale pixels in the range 0–255")

        # 六项统计按位置解包，不能漏掉源码仓库数 / Preserve all six positional metrics including sources
        metrics = raw.get("metrics")
        if not isinstance(metrics, list) or len(metrics) != 6:
            raise ValueError("Expected six repository metrics")

        # 等级直接索引五色日历色板 / Levels index the five calendar colors directly
        days = raw.get("days")
        if not isinstance(days, dict) or any(
            type(level) is not int or not 0 <= level <= 4 for level in days.values()
        ):
            raise ValueError("Expected calendar levels in the range 0–4")

        # 将缓存数组还原为像素元组和具名统计 / Restore the pixel tuple and named metrics
        return cls(
            user=expected_user,
            pixels=tuple(pixels),
            metrics=GitHubMetrics(*metrics),
            created=raw["created"],
            followers=raw["followers"],
            days=days,
            total=raw["total"],
        )


def fetch_github_json(path: str, token: str | None) -> dict | list:
    """请求 GitHub API，遇到统计计算未完成时按原间隔重试。
    Query the GitHub API and retry at the existing intervals while statistics are pending.
    """
    # 首次立即请求，后续为 GitHub 留出统计时间 / Start immediately and allow time for GitHub to compute stats
    for delay in (0, 3, 6, 12, 20):
        sleep(delay)
        # GitHub API 要求请求标识客户端 / Identify the client to the GitHub API
        req = Request("https://api.github.com/" + path, headers={"User-Agent": "github-profile-card"})
        # 仅向初始请求添加令牌，重定向时不转发 / Keep the token off redirected requests
        if token:
            req.add_unredirected_header("Authorization", f"Bearer {token}")
        # 限制每次网络请求的等待时间 / Bound the wait for each request
        with urlopen(req, timeout=30) as response:
            # 无统计内容时按空贡献列表处理 / Treat no content as an empty contributor list
            if response.status == 204:
                return []
            # 仅在计算完成后解析 JSON / Decode JSON only when GitHub has finished computing
            if response.status == 200:
                return json.load(response)
    # 尚未完成的统计不能作为零值缓存 / Never cache pending statistics as zero
    raise RuntimeError(f"GitHub is still computing {path}. Retry later.")


def fetch_avatar_pixels(url: str) -> tuple[int, ...]:
    """从 GitHub 下载头像并用 ImageMagick 转为灰度像素。
    Download the GitHub avatar and convert it to grayscale pixels with ImageMagick.
    """
    # 解析器会移除部分控制字符，需检查原始网址 / Check the raw URL for controls stripped during parsing
    if any(char in url for char in "\r\n\t"):
        raise ValueError("Invalid avatar URL")
    # 仅向 GitHub 头像域名发起 HTTPS 请求 / Require HTTPS on the GitHub avatar host
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "avatars.githubusercontent.com":
        raise ValueError("Invalid avatar URL")

    # 在线更新时请求最新头像 / Request a fresh avatar for online updates
    with urlopen(Request(url, headers={"Cache-Control": "no-cache"}), timeout=30) as response:
        # 多读一个字节以识别超过上限的图片 / Read one extra byte to detect oversized images
        data = response.read(10_000_001)
    # 保留原有大小上限和图像文件头检查 / Preserve the size limit and image signature checks
    if len(data) > 10_000_000 or not data.startswith((b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF")):
        raise ValueError("Invalid avatar")

    # Windows 系统的 convert.exe 是磁盘工具 / Windows ships a disk utility named convert.exe
    executable = which("magick") or (None if os.name == "nt" else which("convert"))
    if not executable:
        raise RuntimeError("ImageMagick is required to convert the avatar. Install magick on PATH.")
    # 从标准输入读取首帧，沿用原有背景、锐化和灰度参数 / Read frame zero from stdin with the original filters
    pixels = check_output(
        [
            executable, "-[0]", "-auto-orient",
            "-background", "#161b22", "-alpha", "remove", "-alpha", "off",
            "-colorspace", "Gray", "-resize", "64x40!", "-unsharp", "0x0.9+1.3+0",
            "-contrast-stretch", "1%x1%", "-depth", "8", "gray:-",
        ],
        input=data,
        timeout=30,
    )
    # 64×40 灰度图应恰好输出 2560 个字节 / A 64×40 grayscale image occupies exactly 2560 bytes
    if len(pixels) != 2560:
        raise ValueError("Incomplete avatar")
    return tuple(pixels)


def collect_repo_metrics(user: str, token: str | None) -> GitHubMetrics:
    """汇总公开仓库与星标，并统计本人在自有源码仓库的贡献。
    Count public repositories and stars, and measure the user's work in their source repositories.
    """
    # 先收集全部仓库，保证星标和仓库总数包含 fork / Count forks in repository and star totals
    repos = []
    page = 1
    # 不满一页即为最后一批 / A partial page marks the end of the repository list
    while True:
        batch = fetch_github_json(f"users/{user}/repos?per_page=100&page={page}", token)
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    # 提交和增删行数仅来自自有源码仓库 / Limit commits and line changes to source repositories
    commits = added = deleted = sources = 0
    for repo in repos:
        # 排除 fork 和同名个人主页仓库 / Exclude forks and the profile repository
        if repo["fork"] or repo["name"].lower() == user.lower():
            continue
        # 即使本人没有提交，仍计入源码仓库总数 / Count sources even when the user has no commits
        sources += 1
        # 按贡献者读取提交总数与每周行数 / Fetch commit totals and weekly line changes by contributor
        for contributor in fetch_github_json(f'repos/{repo["full_name"]}/stats/contributors', token):
            # 忽略匿名作者及其他账号，用户名不区分大小写 / Match the account case-insensitively, skipping anonymous authors
            if (contributor.get("author") or {}).get("login", "").lower() == user.lower():
                commits += contributor["total"]
                # GitHub 每周记录以 a 和 d 表示增删行数 / Weekly a and d fields count additions and deletions
                added += sum(week["a"] for week in contributor["weeks"])
                deleted += sum(week["d"] for week in contributor["weeks"])

    # 保持缓存中仓库数、星标数、源码仓库数的顺序 / Keep the repository, star and source counts in cache order
    stars = sum(repo["stargazers_count"] for repo in repos)
    return GitHubMetrics(len(repos), stars, sources, commits, added, deleted)


class ContributionGridParser(HTMLParser):
    """提取 GitHub 贡献日历中每个日期的颜色等级。
    Extract daily color levels from the GitHub contribution calendar.
    """

    def __init__(self):
        """为单次日历解析初始化日期映射。
        Initialize the date mapping for one calendar.
        """
        super().__init__()
        # 用日期定位单元格，避免依赖 HTML 顺序 / Key cells by date independently of HTML order
        self.days: dict[str, int] = {}

    def handle_starttag(self, tag, attrs):
        """仅解析同时含有日期与等级值的表格单元格。
        Parse only table cells with both date and level values.
        """
        # 忽略表格单元格以外的同名属性 / Ignore matching attributes outside table cells
        if tag != "td":
            return
        # 属性可能缺失或只有名称 / Attributes may be missing or have no value
        attr_map = dict(attrs)
        day = attr_map.get("data-date")
        raw_level = attr_map.get("data-level")
        if not isinstance(day, str) or not isinstance(raw_level, str):
            return
        # 拒绝负索引和超过色板范围的等级 / Reject negative and out-of-bounds palette indices
        level = int(raw_level)
        if level not in range(5):
            raise ValueError(f"Invalid contribution level for {day}: {level}")
        self.days[day] = level


def load_snapshot(
    user: str,
    cache_path: Path,
    *,
    offline: bool = False,
    token: str | None = None,
) -> Snapshot:
    """加载离线快照或实时抓取 GitHub 数据并更新缓存。
    Load an offline snapshot or fetch live GitHub data and refresh the cache.

    Args:
        user: GitHub 用户名 / GitHub username.
        cache_path: 快照缓存文件路径 / Path to the snapshot JSON cache file.
        offline: 为 True 时仅读取本地缓存 / When True, read only from local cache.
        token: 可选 GitHub 访问令牌 / Optional GitHub API bearer token.

    Returns:
        当前账号的快照 / Snapshot for the requested account.
    """
    # 离线模式不访问网络，也不调用 ImageMagick / Offline mode skips both network access and ImageMagick
    if offline:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        return Snapshot.from_dict(raw, user)

    # 账号资料提供头像地址、注册日期与关注者人数 / Fetch the avatar URL, creation date and follower count
    profile = fetch_github_json(f"users/{user}", token)
    # 固定为英文，便于提取年度贡献总数 / Request English text for the annual contribution total
    req = Request(f"https://github.com/users/{user}/contributions", headers={"Accept-Language": "en-US"})
    with urlopen(req, timeout=30) as response:
        html = response.read().decode()
    # 从同一响应提取每日等级和年度总数 / Read daily levels and the annual total from the same response
    grid = ContributionGridParser()
    grid.feed(html)
    # 同时匹配单复数并保留千位分隔符 / Match either noun form and preserve digit grouping
    total = re.search(r"([0-9,]+)\s+contributions?\s+in the last year", html)
    # 拒绝用缺失或不完整的日历覆盖缓存 / Keep missing or incomplete calendars out of the cache
    if not total or len(grid.days) < 350:
        raise ValueError("GitHub calendar unavailable")

    # 所有采集步骤完成后再写入快照 / Finish all collection steps before writing the snapshot
    snapshot = Snapshot(
        user=user,
        pixels=fetch_avatar_pixels(profile["avatar_url"]),
        metrics=collect_repo_metrics(user, token),
        created=profile["created_at"][:10],
        followers=profile["followers"],
        days=grid.days,
        total=total[1],
    )
    # 各平台统一写入 UTF-8 和单个 LF 尾换行 / Use UTF-8 and one trailing LF on every platform
    cache_path.write_text(json.dumps(snapshot.to_dict()) + "\n", encoding="utf-8", newline="\n")
    return snapshot
