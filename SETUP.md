# SELFEMO · Orbit

只编辑 [profile.toml](profile.toml) 即可改资料。请保留分组和键名，使用英文双引号，留空的行自动隐藏。所有配置、生成文件和 Git 历史都公开。Host 当前用作地区。按钮优先显示项目、Gitee、公开邮箱。没有邮箱时，最后一个按钮依次选择网站、GitHub 活动。一个邮箱只要写进配置就会公开。

## 语言切换

主页默认显示英文。三语 README 的中文导航链接假定仓库默认分支为 `main`。点击“简体中文”打开 `README.zh-CN.md`，点击“繁體中文”打开 `README.zh-Hant.md`，点击 English 返回 GitHub 个人主页。三种语言都按系统主题选择深色或浅色 SVG。

普通字符串由三种语言共用。需要翻译的展示字段在同一行写明三种语言，例如 `Real = { en = "Chinese, Cantonese, English", zh = "中文、粤语、英语", zh-Hant = "中文、粵語、英語" }`。语言键为 `en`、`zh` 和 `zh-Hant`，三项都需填写，可用空字符串单独隐藏某种语言的行。联系方式填 `"private"` 时显示对应语言的保密提示，不生成该联系方式的链接。账号、网址和 Uptime 模式通常共用。

## 部署

解压后把内容放到公开仓库 SELFEMO/SELFEMO 的根目录。务必包含隐藏文件夹 .github 及其中的 workflows/avatar.yml。默认分支需要允许 Actions 推送。工作流在配置、脚本或工作流更新后运行，也可在 Actions → Sync profile card → Run workflow 手动执行。每 6 小时检查头像、统计与日历，只在变化时提交。定时可能延迟，公开仓库 60 天无活动可能暂停定时任务。

## 生日和隐私

默认 private 不需要提供生日。github 使用账号年限。若选择 age，在 Settings → Secrets and variables → Actions 创建仓库密钥 LUNAR_BIRTHDAY，按 YYYY-MM-DD 填普通农历年月日（不支持闰月）。只在私密变量中填写，禁止写入公开配置。生成器用 Node.js 的 ICU 中国历换算出生公历日，按东八区公历生日更新周岁。未设置密钥时显示保密。公开周岁的变化时间及提交历史仍可能暴露生日，介意请保持 private。

## 本地渲染

使用 Python 3.11+、ImageMagick。Windows 下仅调用 ImageMagick 的 `magick` 命令，避免与系统的 `convert.exe` 冲突。东八区时间固定使用 UTC+8，无需额外安装 `tzdata`。仅 age 模式另需含完整 ICU 的 Node.js 18+。

在项目目录运行 python3 generate.py。成功后可用 python3 generate.py --offline 复用本地缓存调整排版。每次生成共用一份数据，输出 README.md、README.zh-CN.md、README.zh-Hant.md 及 assets/en、assets/zh、assets/zh-Hant 下的 SVG，同时自动生成 `docs/index.html` 和 `docs/.nojekyll`。请勿直接修改这些文件。

GitHub 头像、公开统计和过去一年日历来自 GitHub。贡献等级使用 GitHub 公开日历，日历与提交统计口径不同。Repos 与 Stars 包含公开仓库，Commits 和增删行使用本人在自有公开非 fork 项目默认分支上的贡献，排除同名主页仓库。Net Lines 为新增减删除。若 GitHub 限流、暂未算完贡献或改变日历结构，工作流可能失败，已发布的卡片会保留。

排版参考 [Andrew6rant](https://github.com/Andrew6rant/Andrew6rant) 与 [ignaciochiappero](https://github.com/ignaciochiappero/ignaciochiappero)。动画使用 SVG 内嵌 CSS，开启减少动态效果或不支持动画时静态显示。

## GitHub Pages 个人主页

在仓库中打开 Settings → Pages → Build and deployment，将 Source 设为 Deploy from a branch，在 Branch 下选择 `main` 分支和 `/docs` 目录，点击 Save。部署完成后访问 <https://selfemo.github.io/SELFEMO/>。

如需在卡片上链接到个人主页，可将上述地址填入 `profile.toml` 的 `[Contact]` 分组下的 `Website`（默认为 `""`）。如果已填写公开邮箱，最后一个按钮优先显示邮箱。
