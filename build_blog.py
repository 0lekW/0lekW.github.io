#!/usr/bin/env python3
"""
Static blog generator for olek.co.nz (zero external dependencies).

Usage:
    python build_blog.py

How to write a post:
    1. Create a Markdown file in posts/, e.g. posts/2026-12-23-my-post.md
       (Files starting with '_' or with 'draft: true' are ignored.)
    2. Add frontmatter at the top:
           ---
           title: My Post Title
           date: 2026-12-23
           tag: c++
           summary: Optional one-line summary.
           ---
    3. Run `python build_blog.py`. It will:
       - Generate en/blog/<slug>/index.html for every published post
       - Rebuild en/blog/index.html
       - Update the Latest Writing card on en/index.html and pl/index.html
"""

from __future__ import annotations

import html
import math
import pathlib
import re
import shutil
from dataclasses import dataclass
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"
BLOG_OUT_DIR = ROOT / "en" / "blog"
EN_HOME = ROOT / "en" / "index.html"
PL_HOME = ROOT / "pl" / "index.html"


@dataclass
class Post:
    slug: str
    title: str
    date: str
    date_display: str
    tag: str
    summary: str
    read_time: str
    body_html: str


def slugify(text: str) -> str:
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-") or "post"


def format_date(date_str: str) -> str:
    try:
        dt = datetime.strptime(date_str.strip(), "%Y-%m-%d")
        return dt.strftime("%B %d, %Y").replace(" 0", " ")
    except ValueError:
        return date_str.strip()


def parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", raw, re.S)
    if not m:
        return {}, raw
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip('"').strip("'")
    return meta, m.group(2)


def render_inline(text: str) -> str:
    # Extract inline code spans first so their contents are not formatted
    code_spans: list[str] = []

    def stash_code(m: re.Match[str]) -> str:
        code_spans.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00CODE{len(code_spans) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash_code, text)
    text = html.escape(text, quote=False)

    # Images: ![alt](src)
    text = re.sub(
        r"!\[([^\]]*)\]\(([^)]+)\)",
        lambda m: f'<img src="{html.escape(m.group(2), quote=True)}" alt="{html.escape(m.group(1), quote=True)}" loading="lazy" decoding="async">',
        text,
    )
    # Links: [label](url)
    def render_link(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        ext = ' target="_blank" rel="noopener"' if url.startswith(("http://", "https://")) else ""
        return f'<a href="{html.escape(url, quote=True)}"{ext}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", render_link, text)
    # Bold and italic
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)

    for idx, snippet in enumerate(code_spans):
        text = text.replace(f"\x00CODE{idx}\x00", snippet)
    return text


def markdown_to_html(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # consume closing fence
            cls = f' class="language-{html.escape(lang, quote=True)}"' if lang else ""
            code_escaped = html.escape("\n".join(code_lines))
            out.append(f"<pre><code{cls}>{code_escaped}</code></pre>")
            continue

        # Horizontal rule
        if re.match(r"^([-*_])\1{2,}$", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Headings (## or ###)
        hm = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if hm:
            level = min(max(len(hm.group(1)), 2), 3)
            out.append(f"<h{level}>{render_inline(hm.group(2))}</h{level}>")
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            bq_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                bq_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            out.append(f"<blockquote><p>{render_inline(' '.join(bq_lines))}</p></blockquote>")
            continue

        # Unordered list
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                item_text = re.sub(r"^[-*]\s+", "", lines[i].strip())
                items.append(f"  <li>{render_inline(item_text)}</li>")
                i += 1
            out.append("<ul>\n" + "\n".join(items) + "\n</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"  <li>{render_inline(item_text)}</li>")
                i += 1
            out.append("<ol>\n" + "\n".join(items) + "\n</ol>")
            continue

        # Standalone image wrapped in <figure>
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            alt, src = html.escape(img_m.group(1), quote=True), html.escape(img_m.group(2), quote=True)
            out.append(f'<figure><img src="{src}" alt="{alt}" loading="lazy" decoding="async"></figure>')
            i += 1
            continue

        # Paragraph
        para_lines: list[str] = []
        while i < n:
            cur = lines[i].strip()
            if (
                not cur
                or cur.startswith("```")
                or cur.startswith("#")
                or cur.startswith(">")
                or re.match(r"^[-*]\s+", cur)
                or re.match(r"^\d+\.\s+", cur)
                or re.match(r"^([-*_])\1{2,}$", cur)
            ):
                break
            para_lines.append(cur)
            i += 1
        out.append(f"<p>{render_inline(' '.join(para_lines))}</p>")

    return "\n".join(out)


def load_posts() -> list[Post]:
    if not POSTS_DIR.exists():
        return []

    posts: list[Post] = []
    for md_path in sorted(POSTS_DIR.glob("*.md")):
        if md_path.name.startswith("_") or md_path.name.lower() == "readme.md":
            continue
        raw = md_path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        if meta.get("draft", "").lower() in ("true", "yes", "1"):
            continue

        title = meta.get("title") or md_path.stem.replace("-", " ").title()
        date_str = meta.get("date", "")
        if not date_str:
            dm = re.match(r"^(\d{4}-\d{2}-\d{2})-", md_path.stem)
            date_str = dm.group(1) if dm else "1970-01-01"

        stem_no_date = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", md_path.stem)
        slug = slugify(meta.get("slug") or stem_no_date)
        tag = meta.get("tag", "")
        summary = meta.get("summary", "")

        word_count = len(re.findall(r"\b\w+\b", body))
        mins = max(1, math.ceil(word_count / 200))
        read_time = f"{mins} min read"

        posts.append(
            Post(
                slug=slug,
                title=title,
                date=date_str,
                date_display=format_date(date_str),
                tag=tag,
                summary=summary,
                read_time=read_time,
                body_html=markdown_to_html(body),
            )
        )

    posts.sort(key=lambda p: (p.date, p.slug), reverse=True)
    return posts


def render_post_page(post: Post) -> str:
    esc_title = html.escape(post.title)
    esc_desc = html.escape(post.summary or post.title, quote=True)
    tag_html = f'\n        <span class="tag">{html.escape(post.tag)}</span>' if post.tag else ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc_title} | Alex Wardega</title>
  <meta name="description" content="{esc_desc}">
  <meta name="author" content="Alex Wardega">
  <link rel="icon" href="/images/assets/favicon.ico" type="image/x-icon">
  <link rel="canonical" href="https://olek.co.nz/en/blog/{post.slug}/">
  <link rel="stylesheet" href="/assets/style.css">
</head>
<body>
  <div id="particles-js" aria-hidden="true"></div>

  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="/en/">Alex Wardega</a>
      <nav class="topnav" aria-label="Site">
        <a href="/en/">home</a>
        <a href="/en/projects">projects</a>
        <a href="/en/blog" aria-current="page">blog</a>
        <a href="/en/about">about</a>
        <a class="dl" href="/assets/AlexW_Resume.pdf" download>resume</a>
        <span class="lang"><span class="on">EN</span> / <a href="/pl/" hreflang="pl">PL</a></span>
      </nav>
    </div>
  </header>

  <main class="page is-narrow">
    <a class="back-link" href="/en/blog">&larr; all posts</a>

    <article class="bento-card">
      <div class="post-meta">
        <span>{html.escape(post.date_display)}</span>
        <span>&middot;</span>
        <span>{html.escape(post.read_time)}</span>{tag_html}
      </div>
      <h1 class="post-title">{esc_title}</h1>
      <div class="prose">
{post.body_html}
      </div>
    </article>
  </main>

  <div class="foot-wrap is-narrow">
    <footer class="foot">
      <span>Alex Wardega &middot; built in New Zealand</span>
      <span><a href="https://github.com/0lekW" target="_blank" rel="noopener">source on GitHub</a></span>
    </footer>
  </div>

  <script src="https://cdn.jsdelivr.net/npm/particles.js@2.0.0/particles.min.js" defer></script>
  <script src="/assets/particles-init.js" defer></script>
</body>
</html>
"""


def render_post_rows(posts: list[Post], show_summary: bool) -> str:
    rows: list[str] = []
    for p in posts:
        tag_html = f' <span class="tag">{html.escape(p.tag)}</span>' if p.tag else ""
        sub_html = f'\n            <div class="post-row-sub">{html.escape(p.summary)}</div>' if (show_summary and p.summary) else ""
        rows.append(
            f"""          <a class="post-row" href="/en/blog/{p.slug}/">
            <div>
              <div class="post-row-title">{html.escape(p.title)}</div>{sub_html}
            </div>
            <span class="post-row-meta">{html.escape(p.date)}{tag_html}</span>
          </a>"""
        )
    return '        <div class="post-list">\n' + "\n".join(rows) + "\n        </div>"


def render_blog_index(posts: list[Post]) -> str:
    if posts:
        count_label = f"{len(posts)} post" if len(posts) == 1 else f"{len(posts)} posts"
        count_html = f'\n        <span class="page-count">{count_label}</span>'
        body = render_post_rows(posts, show_summary=True)
    else:
        count_html = ""
        body = '      <p class="empty-note">Nothing published yet. Posts on C++, graphics, systems, and side projects will live here.</p>'

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Blog | Alex Wardega</title>
  <meta name="description" content="Blog | Alex Wardega">
  <meta name="author" content="Alex Wardega">
  <link rel="icon" href="/images/assets/favicon.ico" type="image/x-icon">
  <link rel="canonical" href="https://olek.co.nz/en/blog">
  <link rel="stylesheet" href="/assets/style.css">
</head>
<body>
  <div id="particles-js" aria-hidden="true"></div>

  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="/en/">Alex Wardega</a>
      <nav class="topnav" aria-label="Site">
        <a href="/en/">home</a>
        <a href="/en/projects">projects</a>
        <a href="/en/blog" aria-current="page">blog</a>
        <a href="/en/about">about</a>
        <a class="dl" href="/assets/AlexW_Resume.pdf" download>resume</a>
        <span class="lang"><span class="on">EN</span> / <a href="/pl/" hreflang="pl">PL</a></span>
      </nav>
    </div>
  </header>

  <main class="page is-narrow">
    <section class="bento-card">
      <div class="bento-head">
        <h1 class="page-title">Blog</h1>{count_html}
      </div>
{body}
    </section>
  </main>

  <div class="foot-wrap is-narrow">
    <footer class="foot">
      <span>Alex Wardega &middot; built in New Zealand</span>
      <span><a href="https://github.com/0lekW" target="_blank" rel="noopener">source on GitHub</a></span>
    </footer>
  </div>

  <script src="https://cdn.jsdelivr.net/npm/particles.js@2.0.0/particles.min.js" defer></script>
  <script src="/assets/particles-init.js" defer></script>
</body>
</html>
"""


def update_home_latest(home_path: pathlib.Path, posts: list[Post], empty_text: str) -> None:
    content = home_path.read_text(encoding="utf-8")
    if posts:
        inner = render_post_rows(posts[:3], show_summary=False)
    else:
        inner = f'        <p class="empty-note">{empty_text}</p>'

    replacement = f"<!-- BLOG_LATEST_START -->\n{inner}\n        <!-- BLOG_LATEST_END -->"
    new_content, n = re.subn(
        r"<!-- BLOG_LATEST_START -->.*?<!-- BLOG_LATEST_END -->",
        replacement,
        content,
        count=1,
        flags=re.S,
    )
    if n != 1:
        raise RuntimeError(f"Could not find BLOG_LATEST markers in {home_path}")
    home_path.write_text(new_content, encoding="utf-8")


def main() -> None:
    posts = load_posts()
    BLOG_OUT_DIR.mkdir(parents=True, exist_ok=True)

    active_slugs = {post.slug for post in posts}
    for existing in BLOG_OUT_DIR.iterdir():
        if existing.is_dir() and existing.name not in active_slugs:
            shutil.rmtree(existing)

    for post in posts:
        out_dir = BLOG_OUT_DIR / post.slug
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "index.html").write_text(render_post_page(post), encoding="utf-8")

    (BLOG_OUT_DIR / "index.html").write_text(render_blog_index(posts), encoding="utf-8")
    update_home_latest(
        EN_HOME,
        posts,
        "Notes on C++, graphics, systems, and side projects. First posts coming soon.",
    )
    update_home_latest(
        PL_HOME,
        posts,
        "Notatki o C++, grafice, systemach i projektach pobocznych. Pierwsze wpisy wkrótce.",
    )

    print(f"Built {len(posts)} blog post(s).")


if __name__ == "__main__":
    main()
