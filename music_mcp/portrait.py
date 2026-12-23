"""Music journal 2.0: separate library and playlist evidence, self-contained artwork."""
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html import escape as e
import re
from urllib.request import build_opener, HTTPRedirectHandler

from .insights import stats


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args, **kw):
        return None


def cover(url):
    if not re.fullmatch(r"https://is[0-9]+-ssl\.mzstatic\.com/image/thumb/[A-Za-z0-9_.%/{}/-]+",url or ""):
        return ""
    url = url.replace("{w}","360").replace("{h}","360").replace("{f}","jpg")
    try:
        with build_opener(Direct).open(url, timeout=7) as stream:
            data = stream.read(512001)
        if len(data)<=512000 and data.startswith(b"\xff\xd8\xff"):
            return "data:image/jpeg;base64,"+base64.b64encode(data).decode()
    except (OSError,ValueError):
        pass
    return ""


def evidence(rows):
    albums = Counter(t["album"] for t in rows if t.get("album"))
    covers, examples = {}, {}
    for t in rows:
        name=t.get("album")
        if name and t.get("artwork"):
            covers.setdefault(name,t["artwork"])
        if name:
            examples.setdefault(name,[]).append(t["name"])
    top = albums.most_common(18)
    result = dict(album_count=len(albums),albums=[
        dict(name=name,count=n,art=covers.get(name),tracks=examples[name][:4]) for name,n in top])
    if top and top[0][1] >= max(3,len(rows)*.25) and top[0][1]<len(rows):
        result["outside"] = stats([t for t in rows if t.get("album")!=top[0][0]])
    return result


def mosaic(info, enabled):
    albums = [a for a in info["albums"] if a.get("art")][:12]
    if not enabled or not albums:
        return "",0
    with ThreadPoolExecutor(max_workers=6) as pool:
        images = list(pool.map(cover,[a["art"] for a in albums]))
    cells = [f'<figure><img src="{url}" alt="{e(a["name"])}"><figcaption>{e(a["name"])}</figcaption></figure>'
             for a,url in zip(albums,images) if url]
    count = min(len(cells),9)
    return "".join(cells[:count]),count


def poster(info, personality, date, sleeve):
    label = personality or "我的音乐收藏"
    size = min(86, int(900/max(len(label),1)))
    art = sleeve(info).replace('<svg ', '<svg x="80" y="285" width="920" height="920" ')
    columns = "".join(
        f'<text x="{x}" y="1310" font-family="Georgia" font-size="64">{value}</text>'
        f'<text x="{x}" y="1376" font-size="29">{name}</text>'
        for x,value,name in [(80,info["count"],"收藏曲目"),(440,info["artists_total"],"艺人署名"),
                             (780,info["album_count"],"专辑名")])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440">
<rect width="1080" height="1440" fill="#faf4e7"/><g fill="#272042" font-family="PingFang SC, sans-serif">
<text x="80" y="94" font-size="30" letter-spacing="4">MELOPILOT　/　音乐手记　　{date}</text>
<text x="76" y="225" font-weight="700" font-size="{size}">{e(label)}</text>{art}
{columns}</g></svg>"""


def mood_cards(moods, groups):
    if len(moods)>6:
        raise ValueError("TOO_MANY_MOODS")
    result = []
    for i,m in enumerate(moods):
        title, text = m.get("label",""), m.get("description","")
        if not title.strip() or not text.strip() or len(title)>32 or len(text)>600:
            raise ValueError("INVALID_MOOD")
        links = []
        for part in m.get("groups","").split(","):
            if not part.strip():
                continue
            if not re.fullmatch("[1-9][0-9]{0,5}",part.strip()) or int(part)>len(groups):
                raise ValueError("INVALID_MOOD_GROUP")
            n=int(part)
            links.append(f'<a href="#g{n}">{e(groups[n-1]["name"])} ↓</a>')
        result.append(f'<div class="mood"><b>0{i+1}　✳</b><h3>{e(title)}</h3><p>{e(text)}</p>{" ".join(links)}</div>')
    return "".join(result)


def movement(info):
    history = info.get("history",[])
    if not history:
        return ""
    items = []
    for row in history:
        delta = f'新增 {row["added"]}　移出 {row["removed"]}' if "added" in row else "首份基线"
        items.append(f'<div class="month"><b>{e(row["month"])}</b><strong>{row["count"]} 首</strong><span>{delta}</span></div>')
    note = ("目前只有一个月的记录。下个月再次同步，就能看到两次快照之间的增减。"
            if len(history)==1 else "每月保留最后一次同步，与上一个有记录的月份比较。未同步的月份不补算。")
    return f'<section><em>LOG　 /　收藏日历</em><h2>留下时间的刻度</h2>{"".join(items)}<p>{note}</p></section>'


def charts(data, bars):
    def panel(d):
        return f"""<div class="graphs"><div><h3>艺人署名</h3>{bars(d['artists'][:6])}</div>
        <div><h3>曲风标签</h3>{bars(d['genres'][:6])}</div>
        <div><h3>发行年代</h3>{bars(sorted(d['decades']),'s')}</div></div>"""
    if "outside" not in data:
        return panel(data)
    album = data["albums"][0]
    return f"""<p>《{e(album['name'])}》占 {album['count']} 首，约 {album['count']/data['count']:.0%}。切换下方视角，看看它对三组排名的影响。</p>
    <div class="switch"><input type="radio" name="lens" id="full" checked><label for="full">全部 {data['count']} 首</label>
    <input type="radio" name="lens" id="rest"><label for="rest">移开这张专辑 · {data['outside']['count']} 首</label>
    <div class="a">{panel(data)}</div><div class="b">{panel(data['outside'])}</div></div>"""


def layout(data,title,letter,date,personality,moods,artwork,metrics,sections,shared,recs,bars,sleeve):
    if len(personality)>32 or any(not c.isprintable() and c!="　" for c in personality):
        raise ValueError("INVALID_PERSONALITY")
    main = data.get("library",data)
    count = len(data["groups"])
    combined = data["scope"]=="portrait"
    scope = "歌曲资料库" if combined or data["scope"]=="library" else "歌单选集"
    cards = mood_cards(moods or [],data["groups"])
    images,n = mosaic(main,artwork)
    if metrics is not None:
        metrics.update(covers=n,groups=count)
    visual = f'<div class="covers c{n}">{images}</div>' if n else sleeve(main)
    albums = "".join(f'<li>{e(a["name"])} <small>× {a["count"]}</small></li>' for a in main["albums"][:9])
    albumlist = f'<details><summary>按收录数展开专辑清单 · 前 {min(9,len(main["albums"]))} 张</summary><ol>{albums}</ol></details>' if albums else ""
    note = f' · 未计入 {data["excluded"]} 张指定歌单' if data["excluded"] else ""
    stamp = f' · 资料库快照 {e(main["cached_at"])}' if main.get("cached_at") else ""
    overlaps = f'<h3>在不同歌单相遇</h3><ul>{shared}</ul>' if shared else ""
    playlists = ""
    if sections:
        name = "沿途选曲" if data["scope"]=="library" else f"{count} 张歌单的侧写"
        playlist_stats = "" if data["scope"]=="library" else f'<p>{data["positions"]} 个曲目位置 · 合并后 {data["count"]} 首{note}。点开歌单看选曲。</p>'
        if combined:
            playlist_stats += f'<div class="graphs"><div><h3>歌单里的艺人</h3>{bars(data["artists"][:5])}</div><div><h3>歌单曲风</h3>{bars(data["genres"][:5])}</div><div><h3>发行年代</h3>{bars(sorted(data["decades"]),"s")}</div></div>'
        playlists = f'<section id="lists"><em>SIDE B　 /　选曲</em><h2>{name}</h2>{playlist_stats}{overlaps}{sections}</section>'
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>{e(title)} · MeloPilot</title><style>{STYLE}</style>
<body><input id="night" type="checkbox"><main>
<header><b>◉　MELOPILOT</b> <span>私人音乐手记　/　VOL. 02</span><label for="night">◐　切换明暗</label></header>
<article><div><em>{date}　/　{scope}</em>
<h1>{e(title)}</h1><div class="type">✳　{e(personality or '我的私人歌架')}</div>
<div class="numbers"><div><strong>{main['count']}</strong>首收藏</div><div><strong>{main['artists_total']}</strong>组艺人署名</div>
<div><strong>{main['album_count']}</strong>个专辑名</div></div></div>
<div class="record">{visual}</div></article>
<section id="letter" class="letter"><em>DEAR YOU　/　写给你</em><p>{e(letter)}</p></section>
{'<section><em>MOODS　 /　情绪地图</em><h2>你会从哪里按下播放？</h2><div class="cards">'+cards+'</div></section>' if cards else ''}
<section id="stats"><em>SIDE A　 /　{scope}</em><h2>让数字换个角度</h2>{charts(main,bars)}{albumlist}</section>
{movement(main)}{playlists}
{'<section><em>ENCORE　/　再听一首</em><ul>'+recs+'</ul></section>' if recs else ''}
<footer><b>MELOPILOT　 /　 {date}</b>{stamp}<p>按录音编号、曲库或资料库 ID 合并，异版可能分开统计。专辑按名称归组，艺人按署名统计，曲风标签可能重叠。{main['dated']} 首有发行日期。每组至多展示 8 首样本。资料库和歌单分别统计，不能相加。情绪和文字为 AI 对选曲的解读，未读取播放历史。</p></footer>
</main></body></html>"""


STYLE = """
*{box-sizing:border-box}body{margin:0;overflow-wrap:anywhere;font:16px/1.85 system-ui}
main{--ink:#22233e;--bg:#f8f4e9;--soft:#e9e3d5;--accent:#a83823;--line:#c2bfaf;--dim:#5b5c6a;color:var(--ink);background:var(--bg);padding:2vw max(5vw,(100vw - 1180px)/2)}
#night:checked+main{--ink:#f8f2ea;--bg:#19182a;--soft:#312f46;--line:#504a61;--accent:#ffa18b;--dim:#c3bdcd}
input{position:absolute;opacity:0;width:1px;height:1px}input:focus-visible+label,#night:focus-visible+main header label{outline:3px solid var(--accent)}
header,.numbers,.month,li,.bar{display:flex;justify-content:space-between;align-items:center;gap:14px}
header{border-bottom:2px solid;padding:14px 0;font-size:13px;letter-spacing:.12em}
header b{font:900 18px system-ui;letter-spacing:.1em}label,summary{cursor:pointer}label:hover,summary:hover,a:hover{color:var(--accent)}
article,.letter{display:grid;grid-template-columns:1.17fr 1fr;align-items:center;gap:6%;padding:6% 0}
em,footer b{font:700 13px/1.7 system-ui;letter-spacing:.16em;color:var(--accent)}
h1,h2,.letter p,strong,summary{font-family:Georgia,'Songti SC',serif}
h1{font-size:clamp(40px,5vw,74px);line-height:1.23;letter-spacing:-.03em;text-wrap:balance;margin:.4em 0}
.type{background:var(--ink);color:var(--bg);padding:7px 17px;border-radius:30px;font-weight:600;display:inline-block}
.numbers{justify-content:start;gap:10%;font-size:13px;margin-top:8%}strong{font-size:clamp(30px,4vw,54px);display:block;line-height:1.2}
.record{padding:3%;background:#202038;box-shadow:9px 10px 0 #ee7456;transform:rotate(2deg);min-width:0}
.covers{display:grid;grid-template-columns:repeat(3,1fr);gap:4px}.c1{grid-template-columns:1fr}.c2,.c3,.c4{grid-template-columns:repeat(2,1fr)}
figure{margin:0;position:relative;min-width:0}img,svg{display:block;width:100%;aspect-ratio:1;object-fit:cover}
figcaption{position:absolute;inset:auto 0 0;color:white;background:#16132be8;font:12px/1.5 system-ui;opacity:0;padding:7px;max-height:100%;overflow:hidden}figure:hover figcaption{opacity:1}
section,footer{border-top:1px solid var(--line);padding:4.5% 0}
.letter{grid-template-columns:1fr 3.3fr;align-items:start}.letter p{font-size:clamp(18px,1.7vw,24px);white-space:pre-line;line-height:1.95;margin:0}
h2{font-size:clamp(28px,3vw,42px);line-height:1.3;margin:.4em 0 .9em}h3{font-size:21px;margin:.5em 0}
.cards,.graphs{display:grid;grid-template-columns:repeat(2,1fr);gap:15px}
.mood{padding:28px;background:var(--soft);border-radius:5px}.mood b{font:700 14px monospace}
.mood:nth-child(4n+1){background:#303257;color:#fff5e4}.mood:nth-child(4n+4){background:#f4a07a;color:#292038}
.mood a{font-size:14px;text-decoration:none;display:inline-block;color:inherit;border-bottom:1px solid;margin-right:10px}
.graphs{grid-template-columns:repeat(3,minmax(0,1fr));gap:4%;padding:18px 0}.bar{font-size:14px;gap:6px;padding:6px 0}
.bar span{width:48%;line-height:1.4}.bar b{width:10%;text-align:right}meter{width:38%;accent-color:var(--accent)}meter::-webkit-meter-optimum-value{background:var(--accent)}
.switch label{display:inline-block;padding:8px 14px;font-size:14px;background:var(--soft);border-radius:4px;margin:3px}
.switch input:checked+label{background:var(--ink);color:var(--bg)}#rest:checked~.a,#full:checked~.b{display:none}
.month{background:var(--soft);padding:20px 3%;margin:4px 0}.month strong{font-size:26px}
details{padding:18px 0;border-top:1px solid var(--line);scroll-margin-top:15px}details:target{border-top:3px solid var(--accent)}
summary{font-size:23px;font-weight:600}summary em{padding-right:8px}ul,ol{list-style:none;margin:12px 0;padding:0}
li{padding:9px 0;border-bottom:1px dotted var(--line)}small,footer{color:var(--dim);font:14px/1.7 system-ui}a{color:var(--accent);text-underline-offset:4px}
@media(max-width:760px){main{padding:12px 6vw}header span{display:none}header b{font-size:15px}article,.letter,.cards,.graphs{grid-template-columns:1fr;gap:18px}
article{padding:32px 0 42px}.record{width:92%;margin:10px auto}section,footer{padding:30px 0}.mood{padding:20px}.month{font-size:13px}.month strong{font-size:19px}li{display:block}li small{display:block}}
@media print{main{padding:0;background:white;color:#202038}header label,.switch label{display:none}.mood,article,details,.graphs,.month{break-inside:avoid}section{padding:22px 0}*{print-color-adjust:exact}}
"""
