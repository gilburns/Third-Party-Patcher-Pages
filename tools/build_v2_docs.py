#!/usr/bin/env python3
"""Build the version 2 documentation pages from the project wiki.

Reads the Markdown pages of the Third-Party-Patcher wiki checkout and writes
static, self-contained HTML pages to v2/docs/. Screenshots the wiki refers to
are copied to v2/assets/img/screenshots/ unless a file of that name is already
there: a screenshot placed there directly is never overwritten or deleted. An
image found in neither place is drawn as a labelled placeholder, so it can be
captured and dropped in later.

Usage (from the repository root):

    python3 -m venv .venv
    .venv/bin/pip install markdown-it-py mdit-py-plugins linkify-it-py
    .venv/bin/python tools/build_v2_docs.py [path/to/Third-Party-Patcher.wiki]

The wiki path defaults to ../Third-Party-Patcher.wiki next to this repository.
The generated files are committed; GitHub Pages serves them as-is.
"""

from __future__ import annotations

import html
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from markdown_it import MarkdownIt

REPO = Path(__file__).resolve().parent.parent
V2 = REPO / "v2"
DOCS_OUT = V2 / "docs"
SHOTS_OUT = V2 / "assets" / "img" / "screenshots"

GITHUB_WIKI = "https://github.com/gilburns/Third-Party-Patcher/wiki"
V1_SITE = "https://thirdpartypatcher.org/"
REPO_URL = "https://github.com/gilburns/Third-Party-Patcher"

CALLOUTS = {
    "NOTE": "Note",
    "TIP": "Tip",
    "IMPORTANT": "Important",
    "WARNING": "Warning",
    "CAUTION": "Caution",
}


# ---------------------------------------------------------------- helpers

def page_file(name: str) -> str:
    """Output file name for a wiki page name such as Preference-Keys."""
    return "index.html" if name.lower() == "home" else f"{name.lower()}.html"


def slugify(text: str) -> str:
    """GitHub's heading anchor: lowercase, punctuation dropped, spaces to -."""
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def esc(text: str) -> str:
    return html.escape(text, quote=True)


@dataclass
class Page:
    name: str                      # wiki page name, e.g. Preference-Keys
    source: Path
    title: str = ""
    body: str = ""
    headings: list[tuple[int, str, str]] = field(default_factory=list)  # level, id, text
    anchors: set[str] = field(default_factory=set)
    links: list[tuple[str, str]] = field(default_factory=list)  # (target page, anchor)


# ---------------------------------------------------------------- sidebar

def parse_sidebar(wiki: Path, names: list[str]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Groups from _Sidebar.md as [(group title, [(page name, label)])]."""
    groups: list[tuple[str, list[tuple[str, str]]]] = []
    path = wiki / "_Sidebar.md"
    lookup = {n.lower(): n for n in names}
    if path.exists():
        current: list[tuple[str, str]] | None = None
        for line in path.read_text().splitlines():
            line = line.strip()
            group = re.fullmatch(r"\*\*(.+?)\*\*", line)
            item = re.fullmatch(r"-\s*\[(.+?)\]\((.+?)\)", line)
            if group:
                title = group.group(1)
                link = re.fullmatch(r"\[(.+?)\]\((.+?)\)", title)
                if link:  # **[Home](Home)** is the overview, not a group
                    continue
                current = []
                groups.append((title, current))
            elif item and current is not None:
                target = lookup.get(item.group(2).split("#")[0].lower())
                if target:
                    current.append((target, item.group(1)))
    listed = {n for _, items in groups for n, _ in items}
    extra = [(n, n.replace("-", " ")) for n in names if n not in listed and n != "Home"]
    if extra:
        groups.append(("More", extra))
    return groups


# ---------------------------------------------------------------- markdown

def make_renderer() -> MarkdownIt:
    md = MarkdownIt("gfm-like", {"html": True, "linkify": True, "typographer": False})

    def render_image(self, tokens, idx, options, env):
        token = tokens[idx]
        alt = self.renderInlineAsText(token.children, options, env)
        width = None
        m = re.fullmatch(r"(.*?)\|(\d+)", alt)
        if m:  # Obsidian's ![alt|74](src) width syntax
            alt, width = m.group(1).strip(), m.group(2)
        src = token.attrGet("src") or ""
        if src.startswith("screenshots/"):
            name = src.split("/", 1)[1]
            env["images"].add(name)
            if not (env["wiki"] / "screenshots" / name).exists() and not (SHOTS_OUT / name).exists():
                env["missing"].append((env["page"], name))
                return (
                    '<span class="img-placeholder" role="img" aria-label="'
                    + esc(alt) + '"><span class="img-placeholder-label">Screenshot to capture</span>'
                    + '<span class="img-placeholder-alt">' + esc(alt or name) + "</span>"
                    + '<code>screenshots/' + esc(name) + "</code></span>"
                )
            src = "../assets/img/screenshots/" + name
        attrs = f'src="{esc(src)}" alt="{esc(alt)}" loading="lazy" class="zoomable"'
        if width:
            attrs += f' width="{width}"'
        return f"<img {attrs}>"

    md.add_render_rule("image", render_image)
    return md


def heading_text(inline) -> str:
    parts = []
    for child in inline.children or []:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
    return "".join(parts)


def rewrite_href(href: str, names: dict[str, str]) -> tuple[str, tuple[str, str] | None]:
    """Map wiki links to the local pages. Returns (href, (page, anchor) or None)."""
    if href.startswith(GITHUB_WIKI):
        rest = href[len(GITHUB_WIKI):].lstrip("/")
        page, _, anchor = rest.partition("#")
        target = names.get((page or "Home").lower())
        if target:
            return page_file(target) + (f"#{anchor}" if anchor else ""), (target, anchor)
        return href, None
    if href.startswith("../../"):  # wiki-relative link into the repo, e.g. ../../issues
        return f"{REPO_URL}/{href[6:]}", None
    if re.match(r"^[a-z][a-z0-9+.-]*:", href, re.I) or href.startswith(("/", "#", ".")):
        return href, None
    page, _, anchor = href.partition("#")
    target = names.get(page.lower())
    if target:
        return page_file(target) + (f"#{anchor}" if anchor else ""), (target, anchor)
    return href, None


def convert_callouts(body: str) -> str:
    """GitHub alert blockquotes (> [!TIP]) become styled callouts."""
    def repl(m):
        kind = m.group(1).upper()
        label = CALLOUTS.get(kind, kind.title())
        return (f'<blockquote class="callout callout-{kind.lower()}">\n'
                f'<p class="callout-title">{label}</p>\n<p>')
    return re.sub(r"<blockquote>\s*<p>\[!(\w+)\]\s*", repl, body)


def render_page(md: MarkdownIt, page: Page, names: dict[str, str], env: dict) -> None:
    text = page.source.read_text()
    env["page"] = page.name
    tokens = md.parse(text, env)

    seen: dict[str, int] = {}
    title = page.name.replace("-", " ")
    drop_title = None
    for i, tok in enumerate(tokens):
        if tok.type == "heading_open":
            level = int(tok.tag[1])
            text_ = heading_text(tokens[i + 1])
            slug = slugify(text_)
            if not slug:  # e.g. an image followed by --- reads as a heading
                continue
            if slug in seen:
                seen[slug] += 1
                slug = f"{slug}-{seen[slug]}"
            else:
                seen[slug] = 0
            tok.attrSet("id", slug)
            page.anchors.add(slug)
            if level == 1 and drop_title is None:
                title = text_
                drop_title = i
            elif level in (2, 3):
                page.headings.append((level, slug, text_))
        elif tok.type == "inline":
            children = tok.children or []
            for j, child in enumerate(children):
                if child.type == "link_open":
                    href = child.attrGet("href") or ""
                    new, target = rewrite_href(href, names)
                    child.attrSet("href", new)
                    if target:
                        page.links.append(target)
                        # A bare wiki URL as link text reads as the page name instead.
                        nxt = children[j + 1] if j + 1 < len(children) else None
                        if nxt is not None and nxt.type == "text" and nxt.content == href:
                            label = target[0].replace("-", " ")
                            if target[1]:
                                label += " — " + target[1].replace("-", " ")
                            nxt.content = label
                    elif href.startswith("#"):
                        page.links.append((page.name, href[1:]))
                    elif re.match(r"^https?://", href):
                        child.attrSet("rel", "noopener")

    if drop_title is not None:  # the H1 is drawn by the page template
        del tokens[drop_title:drop_title + 3]
    page.title = title
    body = md.renderer.render(tokens, md.options, env)
    body = convert_callouts(body)
    # Wide tables scroll inside the article instead of widening the page.
    body = body.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    # Anchor links on headings.
    body = re.sub(
        r'<(h[2-4]) id="([^"]+)">(.*?)</\1>',
        lambda m: f'<{m.group(1)} id="{m.group(2)}">{m.group(3)}'
                  f'<a class="heading-anchor" href="#{m.group(2)}" aria-label="Link to this section">#</a></{m.group(1)}>',
        body,
    )
    page.body = body


# ---------------------------------------------------------------- template

ICON_ARROW = ('<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">'
              '<path d="M7 17 17 7M9 7h8v8" stroke="currentColor" stroke-width="1.7" '
              'stroke-linecap="round" stroke-linejoin="round"/></svg>')

BRAND_MARK = ('<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">'
              '<path d="M12 3v11.5" stroke="#fff" stroke-width="2" stroke-linecap="round"/>'
              '<path d="M7.5 10.5 12 15l4.5-4.5" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
              '<path d="M5 18.5h14" stroke="#fff" stroke-width="2" stroke-linecap="round"/></svg>')

GITHUB_MARK = ('<svg viewBox="0 0 16 16" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z"/></svg>')


def sidebar_html(groups, current: str) -> str:
    out = ['<nav class="docs-nav" aria-label="Documentation">']
    cls = ' class="active" aria-current="page"' if current == "Home" else ""
    out.append(f'<a href="index.html"{cls}>Overview</a>')
    for title, items in groups:
        out.append(f'<p class="docs-nav-group">{esc(title)}</p><ul>')
        for name, label in items:
            cls = ' class="active" aria-current="page"' if name == current else ""
            out.append(f'<li><a href="{page_file(name)}"{cls}>{esc(label)}</a></li>')
        out.append("</ul>")
    out.append("</nav>")
    return "\n".join(out)


def toc_html(page: Page) -> str:
    if len(page.headings) < 2:
        return ""
    items = "\n".join(
        f'<li class="toc-l{level}"><a href="#{slug}">{esc(text)}</a></li>'
        for level, slug, text in page.headings
    )
    return (f'<aside class="docs-toc" aria-label="On this page"><p class="docs-toc-title">On this page</p>'
            f'<ul>\n{items}\n</ul></aside>')


def pager_html(order: list[tuple[str, str]], current: str) -> str:
    names = [n for n, _ in order]
    if current not in names:
        return ""
    i = names.index(current)
    parts = ['<nav class="docs-pager" aria-label="Previous and next page">']
    if i > 0:
        n, label = order[i - 1]
        parts.append(f'<a class="docs-pager-prev" href="{page_file(n)}"><span>Previous</span>{esc(label)}</a>')
    else:
        parts.append("<span></span>")
    if i + 1 < len(order):
        n, label = order[i + 1]
        parts.append(f'<a class="docs-pager-next" href="{page_file(n)}"><span>Next</span>{esc(label)}</a>')
    parts.append("</nav>")
    return "".join(parts)


def page_html(page: Page, groups, order) -> str:
    title = page.title if page.name != "Home" else "Documentation"
    h1 = page.title if page.name != "Home" else "Third Party Patcher 2 documentation"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)} — Third Party Patcher 2 (preview)</title>
<meta name="description" content="Third Party Patcher version 2 documentation: {esc(title)}.">
<meta name="robots" content="noindex">
<link rel="icon" href="../assets/img/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="../assets/css/style.css">
</head>
<body class="docs-page">

<!-- Generated by tools/build_v2_docs.py from the project wiki ({page.source.name}). Do not edit by hand. -->

<header class="site-header">
  <div class="container wide">
    <a href="../index.html" class="brand">
      <span class="brand-mark">{BRAND_MARK}</span>
      Third Party Patcher <span class="version-pill">v2 preview</span>
    </a>
    <button class="nav-toggle" aria-label="Toggle navigation" aria-expanded="false">
      <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M4 6h16M4 12h16M4 18h16" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
    </button>
    <nav class="nav-links">
      <a href="../index.html">Overview</a>
      <a href="index.html">Docs</a>
      <a href="https://installomatortracker.org">Tracker</a>
      <a href="{V1_SITE}">Version 1</a>
      <div class="nav-cta">
        <a class="button primary small" href="{REPO_URL}">{GITHUB_MARK} GitHub</a>
      </div>
    </nav>
  </div>
</header>

<div class="preview-strip" role="note">
  <div class="container wide">
    <strong>Version 2 preview.</strong> Features and documentation are still being worked on and are subject to change.
    For the current release, see the <a href="{V1_SITE}">version 1 site</a>.
  </div>
</div>

<div class="container wide docs-layout">
  <details class="docs-nav-mobile">
    <summary>Documentation menu</summary>
    {sidebar_html(groups, page.name)}
  </details>
  <aside class="docs-sidebar">
    {sidebar_html(groups, page.name)}
  </aside>

  <main class="docs-article" id="content">
    <h1>{esc(h1)}</h1>
{page.body}
    {pager_html(order, page.name)}
  </main>

  {toc_html(page)}
</div>

<div class="lightbox" id="lightbox" role="dialog" aria-modal="true" aria-label="Enlarged screenshot" hidden>
  <button class="lightbox-close" type="button" aria-label="Close">
    <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
  </button>
  <img class="lightbox-img" id="lightbox-img" src="" alt="">
</div>

<footer class="site-footer">
  <div class="container wide footer-inner">
    <div class="footer-brand">
      <span class="brand-mark" style="width:24px;height:24px;">{BRAND_MARK}</span>
      <span>© <span id="year"></span> Gil Burns · Third Party Patcher is released under the <a href="{REPO_URL}/blob/main/LICENSE">MIT License</a></span>
    </div>
    <div class="footer-links">
      <a href="{REPO_URL}">GitHub</a>
      <a href="{REPO_URL}/releases">Releases</a>
      <a href="https://installomatortracker.org">Update Tracker</a>
      <a href="{REPO_URL}/issues">Issues</a>
      <a href="contributing.html">Contributing</a>
    </div>
  </div>
</footer>

<script src="../assets/js/main.js"></script>
</body>
</html>
"""


# ---------------------------------------------------------------- main

def main() -> int:
    wiki = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else (REPO.parent / "Third-Party-Patcher.wiki")
    if not (wiki / "Home.md").exists():
        print(f"error: no wiki checkout at {wiki}", file=sys.stderr)
        return 1

    sources = sorted(p for p in wiki.glob("*.md") if not p.name.startswith("_"))
    names = {p.stem.lower(): p.stem for p in sources}
    pages = [Page(p.stem, p) for p in sources]
    groups = parse_sidebar(wiki, list(names.values()))
    order = [("Home", "Overview")] + [item for _, items in groups for item in items]

    md = make_renderer()
    env = {"wiki": wiki, "images": set(), "missing": [], "page": ""}
    for page in pages:
        render_page(md, page, names, env)

    # Fresh output so pages removed from the wiki don't linger.
    if DOCS_OUT.exists():
        shutil.rmtree(DOCS_OUT)
    DOCS_OUT.mkdir(parents=True)
    for page in pages:
        (DOCS_OUT / page_file(page.name)).write_text(page_html(page, groups, order))

    # Screenshots already in v2/ win: they may be newer version 2 captures
    # than the wiki's, so only ones not there yet are copied from the wiki,
    # and nothing is ever deleted.
    SHOTS_OUT.mkdir(parents=True, exist_ok=True)
    copied = 0
    for name in sorted(env["images"]):
        src, dest = wiki / "screenshots" / name, SHOTS_OUT / name
        if src.exists() and not dest.exists():
            shutil.copy2(src, dest)
            copied += 1

    # Report links whose page or anchor doesn't exist.
    by_name = {p.name: p for p in pages}
    broken = []
    for page in pages:
        for target, anchor in page.links:
            dest = by_name.get(target)
            if dest is None or (anchor and anchor not in dest.anchors):
                broken.append((page.name, f"{target}#{anchor}" if anchor else target))

    print(f"Wrote {len(pages)} pages to {DOCS_OUT.relative_to(REPO)}/ "
          f"and copied {copied} new screenshots.")
    for page_name, name in env["missing"]:
        print(f"  placeholder: {page_name} -> screenshots/{name}")
    for page_name, link in broken:
        print(f"  broken link: {page_name} -> {link}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
