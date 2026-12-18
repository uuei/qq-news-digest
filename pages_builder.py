"""GitHub Pages 中文全文详情页抓取、翻译与静态站点生成模块。"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import html
import re
import shutil
from pathlib import Path
from typing import Any, Callable

import requests

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_NOISE_PATTERNS = re.compile(
    r"(subscribe to continue|sign in to read|create a free account|"
    r"already a subscriber|unlock this article|accept all cookies|"
    r"we use cookies|privacy policy|terms of service|all rights reserved|"
    r"newsletter signup|follow us on|advertisement|sponsored content|"
    r"copyright \d{4}|点击查看详情|扫码关注|版权所有|未经授权)",
    flags=re.I,
)

_PAYWALL_BODY_HINTS = re.compile(
    r"(subscribe to continue reading|to continue reading,? subscribe|"
    r"this article is for subscribers only|you'?ve reached your limit|"
    r"unlock unlimited access|log in to continue reading)",
    flags=re.I,
)


def _clean_para(text: str) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    if len(text) < 25:
        return ""
    if _NOISE_PATTERNS.search(text) and len(text) < 120:
        return ""
    return text


def fetch_article_paragraphs(
    url: str,
    paywalled: bool = False,
    timeout: int = 7,
    max_paras: int = 12,
    max_chars: int = 4000,
) -> tuple[list[str], bool]:
    """抓取公开网页正文段落，返回 (paragraphs, hit_paywall_or_blocked)。"""
    if paywalled or not url or not BeautifulSoup:
        return [], paywalled
    if "news.google.com/rss/articles/" in url:
        return [], False

    try:
        r = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"},
            timeout=timeout,
            allow_redirects=True,
        )
        if r.status_code != 200:
            return [], r.status_code in (401, 402, 403)
        ctype = (r.headers.get("content-type") or "").lower()
        if "text/html" not in ctype and "application/xhtml" not in ctype:
            return [], False
        r.encoding = r.apparent_encoding or r.encoding or "utf-8"
        raw_html = r.text
    except Exception:
        return [], False

    try:
        soup = BeautifulSoup(raw_html, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "iframe", "svg"]):
            tag.decompose()

        container = (
            soup.find("article")
            or soup.find("main")
            or soup.find(attrs={"class": re.compile(r"(article[-_]?body|entry[-_]?content|post[-_]?content|story[-_]?body|content[-_]?body)", re.I)})
            or soup.body
        )
        if not container:
            return [], False

        paras: list[str] = []
        seen: set[str] = set()
        total_len = 0
        hit_pw = False

        for p in container.find_all("p"):
            txt = _clean_para(p.get_text(" ", strip=True))
            if not txt:
                continue
            if _PAYWALL_BODY_HINTS.search(txt):
                hit_pw = True
                break
            key = txt[:60].lower()
            if key in seen:
                continue
            seen.add(key)
            paras.append(txt)
            total_len += len(txt)
            if len(paras) >= max_paras or total_len >= max_chars:
                break

        return paras, hit_pw
    except Exception:
        return [], False


def fetch_all_article_bodies(
    sections: list[dict[str, Any]],
    detail_limit: int = 10,
    max_workers: int = 10,
) -> dict[str, int]:
    """并发抓取所有入刊条目的公开正文（Top 10 抓取更充分，11-30 快速抓前 5 段）。"""
    tasks: list[tuple[dict[str, Any], int, int, int]] = []
    for sec in sections:
        sec_dl = int(sec.get("detail_limit", detail_limit))
        for idx, item in enumerate(sec["items"]):
            if item.get("skip_web_fetch"):
                if item.get("body_paras"):
                    stats["fetched_full"] += 1
                else:
                    stats["fallback_rss"] += 1
                continue
            if idx < sec_dl:
                tasks.append((item, 8, 12, 3800))
            else:
                tasks.append((item, 4, 5, 1400))

    stats = {"fetched_full": 0, "fallback_rss": 0, "paywalled_or_blocked": 0}

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        fut_map = {
            ex.submit(
                fetch_article_paragraphs,
                it.get("url", ""),
                bool(it.get("paywalled")),
                to,
                mp,
                mc,
            ): it
            for it, to, mp, mc in tasks
        }
        for fut in concurrent.futures.as_completed(fut_map):
            it = fut_map[fut]
            try:
                paras, hit_pw = fut.result()
            except Exception:
                paras, hit_pw = [], False
            if hit_pw or it.get("paywalled"):
                stats["paywalled_or_blocked"] += 1
                it["body_paywalled"] = True
            if paras:
                it["body_paras"] = paras
                body_len = sum(len(p) for p in paras)
                it["has_full_text"] = (not it.get("body_paywalled")) and (len(paras) >= 2 or body_len >= 180)
                stats["fetched_full"] += 1
            else:
                summary = (it.get("summary") or "").strip()
                it["body_paras"] = [summary] if summary else []
                it["has_full_text"] = False
                stats["fallback_rss"] += 1

    return stats

def translate_article_bodies(
    sections: list[dict[str, Any]],
    translate_batch_fn: Callable[[list[str], requests.Session], list[str]],
    is_mostly_chinese_fn: Callable[[str], bool],
    detail_limit: int = 10,
) -> int:
    """将英文正文段落批量翻译为简体中文。返回翻译段落数。"""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    refs: list[tuple[dict[str, Any], int, str]] = []
    for sec in sections:
        for idx, item in enumerate(sec["items"]):
            paras = item.get("body_paras") or []
            limit = 12 if idx < detail_limit else 5
            for p_idx, p_txt in enumerate(paras[:limit]):
                if p_txt and not is_mostly_chinese_fn(p_txt):
                    refs.append((item, p_idx, p_txt))

    if not refs:
        return 0

    translated = translate_batch_fn([t for _, _, t in refs], session)
    for (item, p_idx, _), zh in zip(refs, translated):
        if zh and p_idx < len(item["body_paras"]):
            item["body_paras"][p_idx] = zh.strip()
    return len(refs)


def _prune_old_articles(articles_root: Path, now: dt.datetime, retention_days: int) -> int:
    if not articles_root.exists():
        return 0
    cutoff = now.date() - dt.timedelta(days=retention_days)
    removed = 0
    for child in articles_root.iterdir():
        if not child.is_dir():
            continue
        try:
            d = dt.date.fromisoformat(child.name)
            if d < cutoff:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        except ValueError:
            continue
    return removed


def _render_article_page(
    item: dict[str, Any],
    sec: dict[str, Any],
    edition: dict[str, str],
    prevent_auto_link_fn: Callable[[str], str],
) -> str:
    title = html.escape(item.get("title", ""))
    source = html.escape(item.get("source", ""))
    orig_url = html.escape(item.get("url", ""), quote=True)
    orig_url_text = html.escape(item.get("url", ""))
    img_url = item.get("img", "")
    is_intl = item.get("region") == "intl"
    r_label = "外媒" if is_intl else "国内"
    r_bg = "#EEF2FF" if is_intl else "#ECFDF5"
    r_color = "#3730A3" if is_intl else "#065F46"
    date_disp = html.escape(prevent_auto_link_fn(f"{edition['date_str']} {edition['time_str']}"))

    hero_html = ""
    if img_url:
        hero_html = (
            f'<div style="margin:14px 0 18px 0;">'
            f'<img src="{html.escape(img_url, quote=True)}" alt="" '
            f'style="width:100%;max-height:380px;object-fit:cover;border-radius:10px;display:block;border:1px solid #E5E7EB;">'
            f'</div>'
        )

    paras = [p.strip() for p in (item.get("body_paras") or []) if p and p.strip()]
    if paras:
        body_html = "".join(
            f'<p style="margin:0 0 14px 0;font-size:16px;line-height:1.85;color:#1F2937;">{html.escape(p)}</p>'
            for p in paras
        )
    else:
        body_html = '<p style="margin:0 0 14px 0;font-size:15.5px;line-height:1.75;color:#4B5563;">原网页正文未能公开抓取，请点击下方按钮查看原文。</p>'

    pw_note = ""
    if item.get("body_paywalled"):
        pw_note = (
            '<div style="margin:12px 0 16px 0;padding:10px 12px;background:#FFFBEB;'
            'border:1px solid #FDE68A;border-radius:8px;font-size:13px;color:#92400E;line-height:1.6;">'
            '提示：该来源可能存在付费墙或访问限制，上方仅展示公开摘要内容。'
            '</div>'
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta name="format-detection" content="date=no,telephone=no,address=no,email=no">
<title>{title} - 每日热榜简报</title>
</head>
<body style="margin:0;padding:0;background:#F3F4F6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">
<div style="max-width:680px;margin:0 auto;padding:12px 12px 36px 12px;">
  <div style="margin-bottom:10px;">
    <a href="../../index.html" style="font-size:13px;color:#4B5563;text-decoration:none;font-weight:600;">&larr; 返回本期简报总览</a>
  </div>
  <article style="background:#FFFFFF;border:1px solid #E5E7EB;border-top:4px solid #FF5500;border-radius:12px;padding:20px 18px;box-shadow:0 1px 3px rgba(0,0,0,0.04);">
    <div style="margin-bottom:10px;">
      <span style="display:inline-block;padding:2px 8px;background:{sec['accent_bg']};color:{sec['title_color']};border-radius:4px;font-size:11.5px;font-weight:700;margin-right:6px;">{html.escape(sec['title'])}</span>
      <span style="display:inline-block;padding:2px 7px;background:{r_bg};color:{r_color};border-radius:4px;font-size:11.5px;font-weight:600;margin-right:6px;">{r_label}</span>
      <span style="font-size:12px;color:#6B7280;">{source}</span>
    </div>
    <h1 style="margin:0 0 8px 0;font-size:21px;line-height:1.4;font-weight:800;color:#111827;">{title}</h1>
    <div style="font-size:12px;color:#9CA3AF;margin-bottom:12px;">{date_disp} 北京时间 · {html.escape(edition['slot'])}</div>
    {hero_html}
    {pw_note}
    <div style="margin-top:8px;">{body_html}</div>
    <div style="margin-top:24px;padding-top:16px;border-top:1px solid #E5E7EB;">
      <a href="{orig_url}" target="_blank" rel="noopener noreferrer" style="display:inline-block;padding:10px 18px;background:#111827;color:#FFFFFF;text-decoration:none;border-radius:8px;font-size:14px;font-weight:700;">查看原始新闻链接 &rarr;</a>
      <div style="margin-top:8px;font-size:11.5px;color:#6B7280;word-break:break-all;">原文地址：<a href="{orig_url}" target="_blank" rel="noopener noreferrer" style="color:#2563EB;text-decoration:none;">{orig_url_text}</a></div>
    </div>
  </article>
  <div style="text-align:center;margin-top:14px;font-size:11.5px;color:#9CA3AF;">每日热榜简报 · 中文速读页（由公开源自动翻译生成，版权归原作者所有）</div>
</div>
</body>
</html>"""

def _render_index_page(
    sections: list[dict[str, Any]],
    edition: dict[str, str],
    date_slug: str,
    prevent_auto_link_fn: Callable[[str], str],
    clean_summary_fn: Callable[[str, int], str],
) -> str:
    total = sum(len(s["items"]) for s in sections)
    date_disp = html.escape(prevent_auto_link_fn(f"{edition['date_str']} {edition['time_str']}"))
    blocks: list[str] = []
    for sec in sections:
        rows = []
        for idx, it in enumerate(sec["items"], start=1):
            rel = f"articles/{date_slug}/{it['fp'][:12]}.html"
            t = html.escape(it["title"])
            src = html.escape(it["source"])
            r_label = "外" if it["region"] == "intl" else "内"
            pw_tag = '<span style="font-size:10px;color:#92400E;background:#FEF3C7;padding:0 4px;border-radius:3px;margin-left:4px;">付费墙</span>' if it.get("paywalled") else ""
            sub = ""
            if idx <= 10:
                sm = html.escape(clean_summary_fn(it.get("summary", ""), 85))
                if sm:
                    sub = f'<div style="font-size:12.5px;color:#4B5563;line-height:1.5;margin-top:3px;">{sm}</div>'
            rows.append(
                f'<li style="padding:10px 14px;border-bottom:1px solid #F3F4F6;list-style:none;">'
                f'<a href="{rel}" style="color:#111827;text-decoration:none;font-weight:700;font-size:14.5px;line-height:1.4;">{idx}. {t}</a>'
                f'<span style="font-size:10px;color:#3730A3;background:#EEF2FF;padding:0 4px;border-radius:3px;margin-left:5px;">{r_label}</span>'
                f'{pw_tag}{sub}'
                f'<div style="font-size:11px;color:#9CA3AF;margin-top:3px;">{src}</div></li>'
            )
        blocks.append(
            f'<section style="background:#FFFFFF;border:1px solid #E5E7EB;border-radius:10px;overflow:hidden;margin-bottom:14px;">'
            f'<div style="padding:9px 14px;background:{sec["accent_bg"]};border-left:4px solid {sec["accent"]};font-weight:800;font-size:14px;color:{sec["title_color"]};">{html.escape(sec["title"])} ({len(sec["items"])})</div>'
            f'<ul style="margin:0;padding:0;">{"".join(rows)}</ul></section>'
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"><title>{html.escape(edition['subject'])}</title></head>
<body style="margin:0;padding:0;background:#F3F4F6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">
<div style="max-width:680px;margin:0 auto;padding:14px 12px 36px 12px;">
  <header style="background:#FFFFFF;border:1px solid #E5E7EB;border-top:4px solid #FF5500;border-radius:10px;padding:14px 16px;margin-bottom:14px;">
    <div style="font-size:18px;font-weight:800;color:#111827;">每日热榜简报 · 中文阅读版</div>
    <div style="font-size:12px;color:#6B7280;margin-top:4px;">{date_disp} 北京时间 · {html.escape(edition['slot'])} · 共 {total} 条</div>
  </header>
  {"".join(blocks)}
</div>
</body>
</html>"""


def build_pages_site(
    sections: list[dict[str, Any]],
    edition: dict[str, str],
    now: dt.datetime,
    pages_dir: Path,
    pages_base_url: str,
    retention_days: int,
    prevent_auto_link_fn: Callable[[str], str],
    clean_summary_fn: Callable[[str, int], str],
) -> tuple[int, int]:
    """生成 GitHub Pages 中文详情页与汇总页，并写入 item['detail_url']。返回 (pages_written, pruned_dirs)。"""
    date_slug = now.strftime("%Y-%m-%d")
    articles_root = pages_dir / "articles"
    day_dir = articles_root / date_slug
    day_dir.mkdir(parents=True, exist_ok=True)
    (pages_dir / ".nojekyll").write_text("", encoding="utf-8")

    pruned = _prune_old_articles(articles_root, now, retention_days)
    written = 0
    for sec in sections:
        for item in sec["items"]:
            aid = item["fp"][:12]
            rel_path = f"articles/{date_slug}/{aid}.html"
            out_file = pages_dir / rel_path
            out_file.write_text(
                _render_article_page(item, sec, edition, prevent_auto_link_fn),
                encoding="utf-8",
            )
            item["detail_url"] = f"{pages_base_url.rstrip('/')}/{rel_path}"
            written += 1

    index_html = _render_index_page(sections, edition, date_slug, prevent_auto_link_fn, clean_summary_fn)
    (pages_dir / "index.html").write_text(index_html, encoding="utf-8")
    return written, pruned
