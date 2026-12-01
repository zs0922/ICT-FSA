#!/usr/bin/env python3
"""Render the teaching handbook as self-contained, offline HTML.

Requires markdown-it-py. Figures are generated separately by render_figures.py.
No network, model execution, device access, or build output is touched.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import mimetypes
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt


CSS = """
:root{color-scheme:light;--ink:#1a2b42;--muted:#53657a;--accent:#175b9c;
--line:#d9e3ed;--paper:#fff;--wash:#f1f5f9}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:24px}
body{margin:0;background:var(--wash);color:var(--ink);font:17px/1.85 system-ui,
-apple-system,'Noto Sans CJK SC','Microsoft YaHei',sans-serif}
.layout{display:grid;grid-template-columns:270px minmax(0,1fr);max-width:1540px;margin:auto}
nav{position:sticky;top:0;height:100vh;overflow:auto;padding:26px 20px;border-right:1px solid var(--line)}
nav strong{display:block;font-size:21px;margin-bottom:10px}nav p{font-size:13px;color:var(--muted)}
nav ol{padding:0;list-style:none}nav li{margin:7px 0;font-size:14px;line-height:1.6}
nav a{display:block;padding:5px 9px;border-radius:5px}nav a:hover{background:#e2ecf7}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
main{min-width:0;background:var(--paper);padding:40px 58px 80px}
.eyebrow{color:var(--accent);letter-spacing:.08em;font-size:13px;font-weight:700}
.reader-note{font-size:14px;color:var(--muted);border-left:4px solid #65a3c9;background:#f0f7fc;padding:12px 16px}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}
button,.toolbar a{border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--accent);
padding:8px 12px;font:inherit;font-size:14px;cursor:pointer}
h1{font-size:34px;line-height:1.45;margin:12px 0 24px}h2{font-size:26px;line-height:1.5;
border-top:2px solid var(--line);padding-top:24px;margin:54px 0 20px}
h3{font-size:21px;line-height:1.6;margin:30px 0 12px}p{margin:15px 0}
strong{font-weight:700;color:#102b46}li{margin:5px 0}img{display:block;max-width:100%;height:auto;margin:24px auto;
border:1px solid var(--line);border-radius:8px;background:#fff}
.table-scroll{overflow-x:auto;margin:22px 0}table{border-collapse:collapse;width:100%;font-size:15px;line-height:1.65}
th,td{border:1px solid var(--line);padding:10px 12px;vertical-align:top}th{background:#eaf2fa;text-align:left}
tr:nth-child(even) td{background:#f8fafc}code{font-family:ui-monospace,'DejaVu Sans Mono',monospace;
font-size:.9em;background:#edf2f7;padding:2px 4px;border-radius:3px;overflow-wrap:anywhere}
pre{overflow:auto;padding:18px;background:#14283e;color:#e3edf6;border-radius:8px;line-height:1.7;font-size:14px}
pre code{padding:0;background:none;color:inherit;overflow-wrap:normal}
blockquote{border-left:4px solid #d49832;margin:20px 0;padding:4px 18px;background:#fff8e9}
.footer{font-size:13px;color:var(--muted);border-top:1px solid var(--line);padding-top:18px;margin-top:40px}
@media(max-width:1000px){.layout{display:block}nav{position:relative;height:auto;border:0;border-bottom:1px solid var(--line)}
nav ol{columns:2}main{padding:26px 24px}h1{font-size:28px}}
@media(max-width:600px){nav ol{columns:1}main{padding:22px 16px}body{font-size:16px}h2{font-size:23px}h3{font-size:19px}}
@media print{body{background:white;font-size:10.5pt;line-height:1.6}.layout{display:block}nav,.toolbar,.reader-note{display:none}
main{padding:0}h1{font-size:22pt}h2{font-size:17pt;break-before:page;border-top:0}h3{font-size:13pt;break-after:avoid}
img{max-height:23cm;object-fit:contain;break-inside:avoid}pre{white-space:pre-wrap;background:#f3f5f7;color:#14283e}
table{font-size:9pt}.table-scroll{overflow:visible}tr{break-inside:avoid}a{color:inherit}}
"""


def local_target(source: Path, url: str) -> Path | None:
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or not parts.path:
        return None
    return (source.parent / unquote(parts.path)).resolve()


def render(source: Path, output: Path) -> dict:
    text = source.read_text(encoding="utf-8")
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = md.parse(text)
    toc = []
    images = []
    checked = set()
    errors = []
    for i, token in enumerate(tokens):
        if token.type == "heading_open":
            anchor = f"section-{i}"
            token.attrSet("id", anchor)
            if token.tag == "h2":
                toc.append((anchor, tokens[i + 1].content))
        for child in token.children or []:
            attr = "src" if child.type == "image" else "href" if child.type == "link_open" else None
            if attr is None:
                continue
            url = child.attrGet(attr)
            target = local_target(source, url)
            if target is None:
                continue
            if not target.is_file():
                errors.append(f"Missing {child.type}: {url}")
                continue
            checked.add(str(target))
            if child.type == "image":
                payload = target.read_bytes()
                mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                child.attrSet("src", f"data:{mime};base64,{base64.b64encode(payload).decode('ascii')}")
                child.attrSet("loading", "lazy")
                images.append({"path": url, "sha256": hashlib.sha256(payload).hexdigest()})
    if errors:
        raise SystemExit("\n".join(errors))
    body = md.renderer.render(tokens, md.options, {})
    body = body.replace("<table>", '<div class="table-scroll"><table>').replace("</table>", "</table></div>")
    nav = "\n".join(f'<li><a href="#{a}">{html.escape(title)}</a></li>' for a, title in toc)
    source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="从基础概念到实际硬件与模型运行，理解原FSA、提频优化及FSA+标准attention后端。">
<title>从零理解 FSA 与 FSA+</title><style>{CSS}</style></head>
<body><div class="layout"><nav aria-label="章节目录"><strong>FSA / FSA+ 阅读手册</strong>
<p>从基础概念到硬件运行与优化证据<br>2026-12-01 · 离线阅读版</p><ol>{nav}</ol>
<p>浏览器 Ctrl+F 可搜索全文。初读建议分三次：计算原理、执行过程、优化与结果。</p></nav>
<main><div class="eyebrow">ICT-FSA · 工程理解与学习指南</div>
<div class="toolbar"><button type="button" onclick="window.print()">打印 / 保存为 PDF</button>
<a href="{html.escape(source.name)}">Markdown 源文档</a></div>
<div class="reader-note">正文和全部图已内嵌，单独复制此 HTML 也能离线阅读。源码与报告链接需要对应仓库目录；
本文解释既有实现与证据，不会访问板卡。图中的示意关系、RTL推导与实测结果分别标明。</div>
{body}
<div class="footer">生成来源：{html.escape(source.name)}<br>Markdown SHA256：{source_sha}<br>
修改正文后运行 build_handbook.py 重新生成；图由 render_figures.py 生成。</div>
</main></div></body></html>
"""
    output.write_text(page, encoding="utf-8")
    return {
        "markdown": source.name,
        "markdown_sha256": source_sha,
        "html": output.name,
        "html_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "characters": len(text),
        "chapter_entries": len(toc),
        "checked_local_targets": len(checked),
        "embedded_images": images,
        "scope": "Document validation only; no new RTL, timing, or board measurement.",
    }


def main() -> None:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=here / "FSA-and-FSA-plus.zh-CN.md")
    parser.add_argument("--out", type=Path, default=here / "FSA-and-FSA-plus.html")
    args = parser.parse_args()
    result = render(args.source.resolve(), args.out.resolve())
    args.out.with_suffix(".validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
