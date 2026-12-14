from datetime import date, datetime, timezone
from html import escape
import json
from pathlib import Path
from itertools import groupby
from shutil import which
from subprocess import check_output
from time import sleep
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

import os, re, tomllib, sys, unicodedata
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
root = Path(__file__).resolve().parent
cfg = tomllib.loads((root/"profile.toml").read_text(encoding="utf8"))
user = cfg["account"]["github"]
assert re.fullmatch("[A-Za-z0-9-]+",user)

def get(path):
    for delay in (0, 3, 6, 12, 20):
        sleep(delay)
        req = Request("https://api.github.com/" + path, headers={"User-Agent":"github-profile-card"})
        if token := os.getenv("GITHUB_TOKEN"):
            req.add_unredirected_header("Authorization", f"Bearer {token}")
        with urlopen(req, timeout=30) as r:
            if r.status == 204:
                return []
            if r.status == 200:
                return json.load(r)
    raise RuntimeError(f"GitHub is still computing {path}. Retry later.")


def portrait(url):
    if urlsplit(url).hostname != "avatars.githubusercontent.com" or not url.startswith("https://"):
        raise ValueError("Invalid avatar URL")
    with urlopen(Request(url, headers={"Cache-Control":"no-cache"}), timeout=30) as r:
        data = r.read(10000001)
    if len(data)>10000000 or not data.startswith((b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF")):
        raise ValueError("Invalid avatar")
    pixels = check_output([which("magick") or "convert", "-[0]", "-auto-orient",
        "-background", "#161b22", "-alpha", "remove", "-alpha", "off",
        "-colorspace", "Gray", "-resize", "64x40!", "-unsharp", "0x0.9+1.3+0",
        "-contrast-stretch", "1%x1%", "-depth", "8", "gray:-"], input=data, timeout=30)
    if len(pixels) != 2560:
        raise ValueError("Incomplete avatar")
    return pixels


def stats():
    repos = []
    page = 1
    while True:
        batch = get(f"users/{user}/repos?per_page=100&page={page}")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    commits = added = deleted = sources = 0
    for repo in repos:
        if repo["fork"] or repo["name"].lower() == user.lower():
            continue
        sources += 1
        for author in get(f'repos/{repo["full_name"]}/stats/contributors'):
            if (author.get("author") or {}).get("login","").lower() == user.lower():
                commits += author["total"]
                added += sum(w["a"] for w in author["weeks"])
                deleted += sum(w["d"] for w in author["weeks"])
    return len(repos), sum(r["stargazers_count"] for r in repos), sources, commits, added, deleted


class Grid(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-date" in a and "data-level" in a:
            self.days[a["data-date"]] = int(a["data-level"])


def snapshot():
    cache = root/".snapshot.json"
    if "--offline" in sys.argv:
        data = json.loads(cache.read_text())
        assert data["user"] == user
        return data
    profile = get("users/"+user)
    req = Request(f"https://github.com/users/{user}/contributions", headers={"Accept-Language":"en-US"})
    with urlopen(req, timeout=30) as response:
        html = response.read().decode()
    grid = Grid()
    grid.feed(html)
    total = re.search(r'([0-9,]+)\s+contributions?\s+in the last year', html)
    if not total or len(grid.days)<350:
        raise ValueError("GitHub calendar unavailable")
    data = dict(user=user, pixels=list(portrait(profile["avatar_url"])), metrics=stats(),
                created=profile["created_at"][:10], followers=profile["followers"],
                days=grid.days, total=total[1])
    cache.write_text(json.dumps(data))
    return data


def uptime(mode, created, ui):
    if not mode:
        return ""
    if mode == "private" or (mode == "age" and not os.getenv("LUNAR_BIRTHDAY")):
        return ui["private"]
    now = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    if mode == "github":
        born = date.fromisoformat(created)
    elif mode == "age":
        # Reverse the Chinese calendar using Node's ICU. No secret in command arguments.
        js = """
        const [y,m,d] = process.env.LUNAR_BIRTHDAY.split("-");
        const fmt = new Intl.DateTimeFormat("en-u-ca-chinese", {
          year:"numeric", month:"numeric", day:"numeric", timeZone:"Asia/Shanghai"});
        for(let i=1;i<=425;i++){
          const dt = new Date(Date.UTC(+y,0,i));
          const p = Object.fromEntries(fmt.formatToParts(dt).map(t=>[t.type,t.value]));
          if(+p.relatedYear===+y && p.month===String(+m) && +p.day===+d){
            console.log(dt.toISOString().slice(0,10));process.exit(0)
          }
        }
        process.exit(1)
        """
        born = date.fromisoformat(check_output(["node","-e",js],text=True).strip())
    else:
        raise ValueError("Expected private, age, github or empty")
    years = now.year-born.year-((now.month,now.day)<(born.month,born.day))
    return ui[mode].format(years, suffix="" if years == 1 else "s")


themes = {
 "dark":"0d1524 e4ecff f8be83 97dff3 536581 64e2c0 ff8d98 1b2a41 364e70 338291 45c8b5 ffd399",
 "light":"f7faff 152740 9c4818 14598e 91a2bb 007b71 bc3752 e1eaf4 b1d9e5 66b5c2 12818b b85321"
}
def width(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in str(s))


pages = {
    "en": ("English", "README.md"),
    "zh": ("简体中文", "README.zh-CN.md"),
    "zh-Hant": ("繁體中文", "README.zh-Hant.md"),
}

translations = {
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
    "Email": ("Email", "邮箱", "電郵"),
    "Website": ("Website", "个人网站", "個人網站"),
    "Social": ("Social", "社交平台", "社交平台"),
    "PROJECTS": ("PROJECTS", "开源项目", "開源項目"),
    "GITEE": ("GITEE", "Gitee", "Gitee"),
    "EMAIL": ("EMAIL", "电子邮件", "電子郵件"),
    "WEBSITE": ("WEBSITE", "个人网站", "個人網站"),
    "ACTIVITY": ("ACTIVITY", "贡献动态", "貢獻動態"),
    "private": ("Temporarily confidential", "暂时保密", "暫時保密"),
    "age": ("{} year{suffix}", "{} 岁", "{} 歲"),
    "github": ("{} year{suffix} on GitHub", "GitHub 账号 {} 年", "GitHub 帳戶 {} 年"),
    "stats": ("GitHub Stats", "GitHub 统计", "GitHub 統計"),
    "Repos": ("Repos", "公开仓库", "公開倉庫"),
    "Stars": ("Stars", "获星数", "獲星數"),
    "Commits": ("Commits", "提交次数", "提交次數"),
    "Followers": ("Followers", "关注者", "關注者"),
    "Net Lines": ("Net Lines", "净增行数", "淨增行數"),
    "summary": ("{} contributions in the last year", "过去一年共 {} 次贡献", "過去一年共 {} 次貢獻"),
    "active": ("{} active days", "活跃 {} 天", "活躍 {} 天"),
    "month": ("{0:%b}", "{0.month}月", "{0.month}月"),
    "weekdays": (("Mon","Wed","Fri"), ("周一","周三","周五"), ("週一","週三","週五")),
    "Less": ("Less", "少", "少"),
    "More": ("More", "多", "多"),
}


def render(mode, data, links, profile, lang, summary, ui):
    bg,ink,gold,blue,dim,teal,red,*levels = ["#"+c for c in themes[mode].split()]
    def text(x,y,label,color=ink,size=17,anchor="start"):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{anchor}">{escape(str(label))}</text>')

    def box(x,y,w,h,color,r=0):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')

    def save(name,w,h,title):
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="monospace" xml:space="preserve">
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
<rect width="{w}" height="{h}" rx="16" fill="{bg}"/>
'''+"\n".join(out)+"</svg>"
        (root/"assets"/lang/f"{name}-{mode}.svg").write_text(svg+"\n",encoding="utf8",newline="\n")
        out.clear()

    out = []
    def section(y,title):
        text(448,y,title,teal,18)
        start = 468+width(title)*11
        box(start,y-6,1045-start,1,dim)
        box(1048,y-9,6,6,gold)

    def field(y,k,v,x=448,end=1054):
        size = min(17, (end-x)/(.625*(width(k)+width(v)+6)))
        text(x,y,k+":",gold,size)
        text(end,y,v,blue,size,"end")
        start = x+(width(k)+2)*size*.62
        n = int((end-start-width(v)*size*.62-8)/9)
        if n>0:
            text(round(start),y,"."*n,dim,14)

    section(37,profile["account"]["prompt"])
    y = 65
    for group in ("system","Languages","Focus","Hobbies","Contact"):
        rows = 0
        for k,v in profile[group].items():
            if k=="Uptime":
                v = uptime(v,data["created"],ui)
            elif v == "private":
                v = ui["private"]
            if not v:
                continue
            if group=="Contact":
                v = v.removeprefix("https://").rstrip("/")
            label = k if group in ("system","Contact") else group+"."+k
            field(y,ui.get(label,label),v)
            y += 23
            rows += 1
        if rows:
            y += 13
    y=max(438,y+6)
    section(y,ui["stats"])
    repos,stars,_,commits,a,d = data["metrics"]
    field(y+27,ui["Repos"],repos,end=713)
    field(y+27,ui["Stars"],stars,763)
    field(y+51,ui["Commits"],f"{commits:,}",end=713)
    field(y+51,ui["Followers"],data["followers"],763)
    field(y+75,ui["Net Lines"],f"{a-d:,}",end=713)
    text(763,y+75,f"+{a:,}",teal)
    text(1054,y+75,f"-{d:,}",red,17,"end")
    text(448,y+116,">",gold,21)
    out.append('<g class="cursor">')
    box(471,y+99,10,20,teal)
    out.append('</g>')
    height = y+141
    # The avatar uses a cool-to-warm luminance ramp sampled from a night sky.
    shades = ("263754 405877 6290ab 8ec4d4 b7dae2 f1d1b2 ffdcaa fff2de"
              if mode=="dark" else "dce7f2 b4cce1 7da5c0 4283a2 176284 1c476e 502f3e 823712").split()
    ramp = "  .,:;i!+*ox%#M@"
    center = height//2
    for i in range(40):
        spans = []
        for band,group in groupby(data["pixels"][i*64:i*64+64],key=lambda p:p//32):
            chars = "".join(ramp[int((p/255)**.88*(len(ramp)-1))] for p in group)
            spans.append(f'<tspan fill="#{shades[band]}">{escape(chars)}</tspan>')
        out.append(f'<text x="222" y="{center-211+11*i}" font-size="10" text-anchor="middle" font-weight="bold">{"".join(spans)}</text>')
    for x,sy in [(24,center-226),(420,center-226),(24,center+226),(420,center+226)]:
        dx = 1 if x<200 else -1
        dy = 1 if sy<center else -1
        out.append(f'<path d="M{x+dx*17} {sy}H{x}v{dy*17}" fill="none" stroke="{dim}" stroke-width="2"/>')
    out.append(f'<g transform="translate(222 36) rotate(-20)" stroke="{teal}" fill="none"><ellipse rx="26" ry="6"/><circle r="12"/></g>')
    out.append(f'<circle class="satellite" cx="246" cy="27" r="3.5" fill="{gold}"/>')
    focus = profile["Focus"].get("AI","")
    text(222,height-25,"   /   ".join(" ".join(t.strip()) for t in focus.split(",")) if 0 < width(focus) < 17 else user,teal,14,"middle")
    save("profile",1080,height,user+" · Orbit")

    icons = {
        "PROJECTS":"M1 5h9l3 3h11v14H1Z M6 13l4 3-4 3m7 0h6",
        "GITEE":"M22 6H8Q3 6 3 11v7q0 5 5 5h10q5 0 5-5v-5H12v4h6",
        "ACTIVITY":"M1 14h5l4-10 5 19 4-12 3 3h4",
        "EMAIL":"M1 5h24v17H1Z M1 6l12 10L25 6",
        "WEBSITE":"M1 13h24M13 1a12 12 0 1 0 .1 0M13 1q-11 12 0 24q11-12 0-24"
    }
    for i,(label,url) in enumerate(links):
        c = [teal,blue,gold][i]
        box(16,60,328,3,c)
        out.append(f'<path d="{icons[label]}" transform="translate(105 18)" stroke="{c}" fill="none" stroke-linejoin="round" stroke-width="2.3"/>')
        label = ui[label]
        text(148,38,label,ink,18)
        save(f"link{i}",360,66,label)

    days = sorted((date.fromisoformat(k),v) for k,v in data["days"].items())
    text(26,36,summary,ink,18)
    active = sum(v>0 for _,v in days)
    text(1054,36,ui["active"].format(active),teal,16,"end")
    first = days[0][0].toordinal()-(days[0][0].weekday()+1)%7
    step = 980/(((days[-1][0].toordinal()-first)//7)+1)
    for dt,v in days:
        col,row = divmod(dt.toordinal()-first,7)
        x = round(74+step*col,2)
        if dt.day==1 and x<1020:
            text(x,69,ui["month"].format(dt),blue,14)
        box(x,81+row*18,15,15,levels[v],3)
    for i,label in enumerate(ui["weekdays"]):
        text(26,111+i*36,label,ink,14)
    text(26,237,"ORBIT  /  "+str(days[-1][0]),blue,14)
    text(857,237,ui["Less"],ink,14)
    for i,c in enumerate(levels):
        box(901+19*i,224,15,15,c,3)
    text(1003,237,ui["More"],ink,14)
    out.append(f'<circle class="pulse" cx="242" cy="232" r="4" fill="{teal}"/>')
    save("calendar",1080,258,summary)


def generate(lang, data, ui):
    profile = {group:{k:v[lang] if isinstance(v,dict) else v for k,v in fields.items()}
               for group,fields in cfg.items()}
    def picture(name,label,w=100):
        path = f"./assets/{lang}/{name}"
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{path}-dark.svg">'
                f'<img width="{w}%" src="{path}-light.svg" alt="{escape(label)}"></picture>')

    gh = "https://github.com/"+user
    contact = profile["Contact"]
    links = [("PROJECTS",gh+"?tab=repositories")]
    if contact.get("Gitee") and contact["Gitee"] != "private":
        links.append(("GITEE",contact["Gitee"]))
    if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",contact.get("Email","")):
        links.append(("EMAIL","mailto:"+contact["Email"]))
    elif contact.get("Website") and contact["Website"] != "private":
        links.append(("WEBSITE",contact["Website"]))
    else:
        links.append(("ACTIVITY",gh+"?tab=overview#js-contribution-activity"))
    filename = pages[lang][1]
    navigation = []
    for code,(name,page) in pages.items():
        url = gh if code == "en" else f"{gh}/{user}/blob/main/{page}"
        navigation.append(f"**{name}**" if code == lang else f"[{name}]({url})")
    md = " · ".join(navigation)
    summary = ui["summary"].format(data["total"])
    md += "\n\n"+picture("profile",user+" · Orbit")+"\n\n"
    for i,(label,url) in enumerate(links):
        if not url.startswith(("https://","mailto:")):
            raise ValueError("Only HTTPS or mailto links allowed")
        alt = ui[label]
        md += f'<a href="{escape(url)}">{picture("link"+str(i),alt,round(99.9/len(links),1))}</a>'
    md += "\n\n"+picture("calendar",summary)+"\n"
    (root/"assets"/lang).mkdir(parents=True,exist_ok=True)
    for mode in themes:
        render(mode,data,links,profile,lang,summary,ui)
    (root/filename).write_text(md,encoding="utf8",newline="\n")


if __name__ == "__main__":
    data = snapshot()
    for index,lang in enumerate(pages):
        ui = {key:values[index] for key,values in translations.items()}
        generate(lang,data,ui)
