"""Publish local, print-friendly reading copies. Keep the original Markdown as evidence."""
from html import escape
from pathlib import Path
from urllib.parse import urlsplit


STYLE="""
*{box-sizing:border-box}
body{margin:0;background:#101414;color:#e7e8e4;font:17px/1.66 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
a{color:#a7ebd8;text-underline-offset:.2em}
header,main,footer{max-width:1120px;padding:0 clamp(16px,5vw,52px);margin:auto}
header{padding-top:2rem}header>div,footer{display:flex;justify-content:space-between;gap:15px;flex-wrap:wrap}
header>div{color:#9bc5bc;font-size:.86rem;letter-spacing:.04em}
nav{display:flex;gap:8px 24px;flex-wrap:wrap;padding:1.6rem 0 1.15rem;border-bottom:1px solid #38413f}
nav a{font-size:.92em;text-decoration:none;color:#b1bfbc}nav a:hover,nav a[aria-current]{color:#fff;text-decoration:underline;text-decoration-color:#9eead4;text-underline-offset:.4em}
h1,h2,h3{color:#f7efdf;font-weight:550;line-height:1.14;letter-spacing:-.032em;text-wrap:balance}
h1{font-size:clamp(2rem,4.7vw,3.8rem);margin:3.2rem 0 1.4rem}
h2{font-size:clamp(1.5rem,3vw,2.1rem);margin:2.9rem 0 1.3rem}
p,ul,ol{max-width:83ch;overflow-wrap:anywhere}
li+li{margin-top:.7rem}strong{color:#fff}code{font-size:.9em;color:#e6d3ac}
section{overflow:auto;max-width:100%;margin:1.5rem 0;border:1px solid #39423f;border-radius:12px}
table{width:100%;border-collapse:collapse;font-size:.9em;font-variant-numeric:tabular-nums;line-height:1.5}
th,td{text-align:left;vertical-align:top;padding:12px 15px;min-width:100px;border-bottom:1px solid #343c39}
th{color:#ace8d5;background:#1f2c2a}td:first-child{min-width:150px;font-weight:550}
tr:last-child td{border-bottom:0}tr:nth-child(even){background:#171d1d}td{overflow-wrap:break-word}
footer{margin-top:3rem;padding-top:1.5rem;padding-bottom:3rem;border-top:1px solid #36403e;font-size:.9em}
@media print{body{background:white;color:#111;font-size:10pt}a,code,h1,h2,h3,strong,th{color:#111}
header,footer{display:none}section{overflow:visible;border:none}h1,h2,h3{break-after:avoid}
td,th,td:first-child{min-width:0;padding:5px;font-size:9pt;overflow-wrap:anywhere}tr{break-inside:avoid}}
"""


def reading_copies(folder, links):
    from markdown_it import MarkdownIt
    reader=MarkdownIt("commonmark",{"html":False,"linkify":False}).enable("table")
    docs={file:label for label,file in links if file.endswith(".md")}
    rendered={file:str(Path(file).with_suffix(".html")) for file in docs}
    for file,title in docs.items():
        src=folder/file
        tokens=reader.parse(src.read_text(encoding="utf-8"))
        for token in tokens:
            for item in token.children or ():
                if item.type=="image":
                    raise ValueError("No embedded remote content")
                if item.type!="link_open":
                    continue
                addr=urlsplit(item.attrGet("href"))
                if addr.scheme=="https" and addr.hostname:
                    item.attrSet("rel","noreferrer noopener")
                    continue
                if addr.scheme or addr.netloc or addr.query or addr.path.startswith("/"):
                    raise ValueError("Unrecognized report link")
                target=(src.parent/addr.path).resolve()
                name=target.relative_to(folder.resolve()).as_posix()
                if not target.is_file() or target.is_symlink():
                    raise ValueError("Report target missing: "+name)
                if name in rendered:
                    item.attrSet("href",Path(rendered[name]).name)
        body=reader.renderer.render(tokens,reader.options,{})
        body=body.replace("<table>",'<section tabindex="0" aria-label="Comparison table"><table>').replace("</table>","</table></section>")
        nav=[]
        for key,label in docs.items():
            active=' aria-current="page"' if key==file else ""
            nav.append(f'<a href="{escape(Path(rendered[key]).name)}"{active}>{escape(label)}</a>')
        html=f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>{escape(title)} · Coresome Video Studio</title><style>{STYLE}</style>
<header><div><a href="../index.html">← Screening room</a><span>Coresome Video Studio &nbsp; / &nbsp; Private study</span></div>
<nav aria-label="Reports">{''.join(nav)}</nav></header>
<main>{body}</main>
<footer><a href="../index.html">Return to screening</a><a href="{escape(src.name)}">Source document</a></footer>
</html>"""
        with (folder/rendered[file]).open("x",encoding="utf-8") as handle:
            handle.write(html)
    return [[label,rendered.get(file,file)] for label,file in links]
