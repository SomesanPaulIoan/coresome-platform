"""Portable, script-free reading copy. Build dependency: markdown-it-py 3.0."""
from base64 import b64encode
from html import escape
import json
from pathlib import Path
import re

from markdown_it import MarkdownIt


def portable(text, *, sections=()):
    """Keep local evidence links. Label references that require the private checkout."""
    def reference(match):
        title, path = match.groups()
        if path.startswith(("https://","Evidence/")) or path in ("MODELS.md","GATES.md","REPORT.md",*sections):
            return match.group()
        relative = path[3:] if path.startswith("../") else "docs/"+path
        return f"{title} (repository file `{relative}`)"
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)",reference,text)


def write(room, entries, *, titles=("Soleil","Azul","Néroli"), phase="29.8", extra=(), lead=None):
    review = room/"Review"
    md = MarkdownIt("commonmark", {"html":False}).enable("table")
    guide = Path(__file__).with_name("guide.html").read_text().replace("29.8",phase)
    if lead is not None:
        guide = re.sub(r"<p>[^<]+</p>",lambda _: "<p>"+escape(lead)+"</p>",guide,count=1)
    contents = []
    sections = []
    def block(key, heading, body):
        contents.append(f'<a href="#{key}">{escape(heading)}</a>')
        sections.append(f'<section id="{key}"><h2>{escape(heading)}</h2>{body}</section>')
    report = (review/"REPORT.md").read_text()
    parts = re.split(r"^## (.+)$",report,flags=re.M)
    for i, (heading, body) in enumerate(zip(parts[1::2],parts[2::2]),1):
        block("s"+str(i),heading,md.render(body))
    for title,key in (("Frozen acceptance criteria","GATES"), ("Models and hosting","MODELS"), *extra):
        block(key,title,md.render((review/(key+".md")).read_text().split("\n",1)[1]))
    revisions=(review/"Revision.txt").read_text()
    block("git","Revisions",'<pre>'+escape(revisions)+'</pre>')
    links=[]
    for path in sorted((review/"Evidence").rglob("*.json")):
        raw = path.read_text()
        json.loads(raw)
        label = path.relative_to(review/"Evidence").with_suffix("").as_posix()
        key="proof-"+label.replace("/","--")
        links.append(f'<a href="#{key}">{escape(label)}</a>')
        sections.append(f'<section class="proof" id="{key}"><h2>{escape(path.name)}</h2><pre>{escape(raw)}</pre></section>')
    block("evidence","Engineering evidence",'<div class="files">'+"".join(links)+'</div>')
    html="".join(sections)
    html=re.sub(r'href="Evidence/([\w/-]+)\.json"',lambda m:'href="#proof-'+m[1].replace("/","--")+'"',html)
    html=re.sub(r'href="([A-Z_]+)\.md"',r'href="#\1"',html.replace('href="REPORT.md"','href="#s1"'))
    assert all(link[1:] in re.findall(r'id="([^"]+)"',html) for link in re.findall(r'href="(#[^"]+)"',html))
    if len(titles)==3 and phase=="29.9":
        guide=guide.replace("1.75fr 1.75fr 1fr","1fr 1fr 1fr")
    images=[]
    for name in titles:
        film=next(f for f in entries if f["title"]==name)
        img=b64encode((room/film["poster"]).read_bytes()).decode()
        images.append(f'<figure><img alt="" src="data:image/jpeg;base64,{img}"><figcaption>{name}</figcaption></figure>')
    dest=review/"Guide.html"
    dest.write_text(guide.replace("__CONTENTS__","".join(contents)).replace("__PHOTOS__","".join(images)).replace("__BODY__",html))
    return dest
