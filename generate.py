"""从 GitHub 数据或本地快照生成个人资料卡片、README 和主页。
Generate profile cards, READMEs, and a homepage from GitHub data or a local snapshot.
"""

# 标准库导入 / Standard library imports
import argparse
from collections.abc import Sequence
import os
from pathlib import Path

# 本地模块导入 / Local package imports
from selfemo.cards import build_readme_assets
from selfemo.pages import build_pages
from selfemo.profile import build_site_context, load_profile
from selfemo.snapshot import load_snapshot


def build_parser() -> argparse.ArgumentParser:
    """定义生成器的命令行选项。
    Define the generator's command-line options.
    """
    # 禁止将拼写不完整的选项识别为有效参数 / Reject incomplete option names
    parser = argparse.ArgumentParser(
        description="Generate profile cards, READMEs, and a GitHub Pages site.",
        allow_abbrev=False,
    )
    # 默认在线更新，显式指定离线模式才复用缓存 / Refresh by default and reuse the cache only when requested
    parser.add_argument(
        "--offline", action="store_true", help="Use .snapshot.json without contacting GitHub."
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数并使用同一份个人资料生成所有产物。
    Parse arguments and generate all outputs from one profile.

    Args:
        argv: 不含程序名的参数，默认读取命令行 / Arguments without the program name, defaulting to the command line.

    Returns:
        全部产物写入成功时返回 0 / Zero after all outputs are written successfully.
    """
    # 帮助和参数错误应在读取配置或环境变量前退出 / Exit on help or invalid arguments before reading inputs
    args = build_parser().parse_args(argv)
    # 从脚本位置确定项目根目录，不依赖当前工作目录 / Resolve the project root independently of the working directory
    root = Path(__file__).resolve().parent
    # 先校验配置中的 GitHub 用户名 / Validate the configured GitHub username first
    config = load_profile(root / "profile.toml")
    # 使用同一账号采集数据或读取离线快照 / Fetch or load the cached snapshot for the configured account
    snapshot = load_snapshot(
        config.github_user,
        root / ".snapshot.json",
        offline=args.offline,
        token=os.getenv("GITHUB_TOKEN"),
    )
    # 两种输出共享本地化资料和运行时长 / Share localized profile data and uptime across both outputs
    context = build_site_context(config, snapshot, lunar_birthday=os.getenv("LUNAR_BIRTHDAY"))
    # 在仓库根目录生成 README 和配套卡片 / Generate READMEs and their cards under the repository root
    build_readme_assets(context, root)
    # 将独立主页写入 GitHub Pages 发布目录 / Write the standalone site to the GitHub Pages directory
    build_pages(context, root / "docs")
    return 0


# 仅在直接执行脚本时启动生成流程 / Run the generator only when invoked as a script
if __name__ == "__main__":
    raise SystemExit(main())
