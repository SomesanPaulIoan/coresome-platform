"""Portable, script-free reading copy. Build dependency: markdown-it-py 3.0."""
from base64 import b64encode
from html import escape
import json
from pathlib import Path
import re

from markdown_it import MarkdownIt


def portable(text):
    """Keep local evidence links. Label references that require the private checkout."""
    def reference(match):
        title, path = match.groups()
        if path.startswith(("https://","Evidence/")) or path in ("MODELS.md","GATES.md","REPORT.md"):
            return match.group()
        relative = path[3:] if path.startswith("../") else "docs/"+path
        return f"{title} (repository file `{relative}`)"
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)",reference,text)


def write(room, entries):
    review = room/"Review"
    md = MarkdownIt("commonmark", {"html":False}).enable("table")
    guide = Path(__file__).with_name("guide.html").read_text()
    contents = []
    sections = []
    def block(key, heading, body):
        contents.append(f'<a href="#{key}">{escape(heading)}</a>')
        sections.append(f'<section id="{key}"><h2>{escape(heading)}</h2>{body}</section>')
    report = (review/"REPORT.md").read_text()
    parts = re.split(r"^## (.+)$",report,flags=re.M)
    for i, (heading, body) in enumerate(zip(parts[1::2],parts[2::2]),1):
        block("s"+str(i),heading,md.render(body))
    for title,key in (("Frozen acceptance criteria","GATES"), ("Models and hosting","MODELS")):
        block(key,title,md.render((review/(key+".md")).read_text().split("\n",1)[1]))
    revisions=(review/"Revision.txt").read_text()
    block("git","Revisions",'<pre>'+escape(revisions)+'</pre>')
    links=[]
    for path in sorted((review/"Evidence").glob("*.json")):
        raw = path.read_text()
        json.loads(raw)
        key="proof-"+path.stem
        links.append(f'<a href="#{key}">{escape(path.stem)}</a>')
        sections.append(f'<section class="proof" id="{key}"><h2>{escape(path.name)}</h2><pre>{escape(raw)}</pre></section>')
    block("evidence","Engineering evidence",'<div class="files">'+"".join(links)+'</div>')
    html="".join(sections)
    html=re.sub(r'href="Evidence/([\w-]+)\.json"',r'href="#proof-\1"',html)
    html=re.sub(r'href="(GATES|MODELS)\.md"',r'href="#\1"',html)
    assert all(link[1:] in re.findall(r'id="([^"]+)"',html) for link in re.findall(r'href="(#[^"]+)"',html))
    images=[]
    for name in ("Soleil","Azul","Néroli"):
        film=next(f for f in entries if f["title"]==name)
        img=b64encode((room/film["poster"]).read_bytes()).decode()
        images.append(f'<figure><img alt="" src="data:image/jpeg;base64,{img}"><figcaption>{name}</figcaption></figure>')
    dest=review/"Guide.html"
    dest.write_text(guide.replace("__CONTENTS__","".join(contents)).replace("__PHOTOS__","".join(images)).replace("__BODY__",html))
    return dest
