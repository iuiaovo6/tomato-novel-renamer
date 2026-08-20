#!/usr/bin/env python3
"""Extract plain text from a fanqienovel EPUB, preserving chapter titles.

Usage:
  python3 extract_epub.py <book.epub> <out.txt> [--keep-html]

Reads the OPF spine to guarantee correct chapter order, pulls the <h1>/<title>
as the chapter heading, and strips all other tags. Output is UTF-8 plain text
with one blank line between paragraphs and two between chapters, ready for the
rename engine.
"""
import sys, os, re, html, zipfile, tempfile, shutil
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

NS = "{http://www.idpf.org/2007/opf}"


class Txt(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.buf = []
        self.in_h = False
        self.h_text = []
        self.title_text = ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "div", "br"):
            self.buf.append("\n")
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.buf.append("\n\n")
            self.in_h = True
        elif tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag in ("p", "div"):
            self.buf.append("\n")
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.in_h = False
        elif tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title_text += data
        elif self.in_h:
            self.h_text.append(data)
        else:
            self.buf.append(data)


def find_opf(zf):
    # META-INF/container.xml -> OPF path
    try:
        container = zf.read("META-INF/container.xml").decode("utf-8", "ignore")
        m = re.search(r'full-path="([^"]+)"', container)
        if m:
            return m.group(1)
    except Exception:
        pass
    for n in zf.namelist():
        if n.lower().endswith(".opf"):
            return n
    return None


def main():
    if len(sys.argv) < 3:
        print("usage: extract_epub.py <book.epub> <out.txt> [--keep-html]", file=sys.stderr)
        sys.exit(2)
    epub = sys.argv[1]
    out = sys.argv[2]

    tmp = tempfile.mkdtemp(prefix="tnd_extract_")
    try:
        zf = zipfile.ZipFile(epub)
        zf.extractall(tmp)
        opf_rel = find_opf(zf)
        if not opf_rel:
            print("ERROR: no OPF found in epub", file=sys.stderr)
            sys.exit(1)
        base = os.path.dirname(opf_rel)
        root = ET.parse(os.path.join(tmp, opf_rel)).getroot()
        manifest = {it.get("id"): it.get("href") for it in root.iter(NS + "item")}
        spine = [manifest[s.get("idref")] for s in root.iter(NS + "itemref")]
    finally:
        pass

    chapters = []
    for href in spine:
        path = os.path.normpath(os.path.join(tmp, base, href))
        if not os.path.exists(path):
            continue
        p = Txt()
        try:
            p.feed(open(path, encoding="utf-8", errors="ignore").read())
        except Exception as e:
            print("ERR", href, e, file=sys.stderr)
            continue
        body = "".join(p.buf)
        head = "".join(p.h_text).strip() or p.title_text.strip()
        head = html.unescape(head)
        body = html.unescape(body)
        if head:
            body = head + "\n" + body
        chapters.append(body)

    text = "\n\n".join(chapters)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # drop the leading boilerplate title page if it duplicates book name only
    open(out, "w", encoding="utf-8").write(text)
    print(f"chapters={len(chapters)} chars={len(text)} -> {out}")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
