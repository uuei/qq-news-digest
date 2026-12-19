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
    stats = {"fetched_full": 0, "fallback_rss": 0, "paywalled_or_blocked": 0}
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
            if sec.get("key") == "ai_systems_course":
                continue
            paras = item.get("body_paras") or []
            limit = 16 if sec.get("key") == "github_os" else (12 if sec.get("key") == "huggingface" or idx < detail_limit else 5)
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


CAT_PAGES = [
    ("ai_focus", "index.html", "AI 焦点", "#6366F1"),
    ("ai_systems_course", "course.html", "AI 系统课程", "#0D9488"),
    ("github_os", "github.html", "GitHub 开源", "#0F766E"),
    ("huggingface", "huggingface.html", "Hugging Face", "#CA8A04"),
    ("tech_info", "tech.html", "科技资讯", "#2563EB"),
]
CAT_FILE_MAP = {k: fn for k, fn, _, _ in CAT_PAGES}


def _safe_aid(fp: str) -> str:
    raw = (fp or "").strip()
    if raw.startswith("course-day-"):
        return re.sub(r"[^a-zA-Z0-9_-]+", "-", raw)
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", raw[:12]).strip("-") or "item"


def _shared_css() -> str:
    return """
.cs-course-body{font-size:14.5px;line-height:1.72;color:#1F2937}
.cs-h2{margin:18px 0 8px;font-size:16px;font-weight:800;color:#115E59;padding-bottom:4px;border-bottom:1.5px solid #CCFBF1}
.cs-p{margin:0 0 11px;font-size:14.5px;line-height:1.72;color:#1F2937}
.cs-card{margin:14px 0;padding:12px 14px;border-radius:10px;border:1px solid #E5E7EB;background:#F9FAFB}
.cs-card-title{font-size:13.5px;font-weight:800;margin-bottom:8px;color:#111827}
.cs-recap{background:#EFF6FF;border-color:#BFDBFE}
.cs-recap .cs-card-title{color:#1E40AF}
.cs-recap-day{margin-bottom:6px;font-size:13px}
.cs-recap-day:last-child{margin-bottom:0}
.cs-recap ul,.cs-pitfalls ul,.cs-refs ul,.cs-questions ol,.cs-steps{margin:4px 0 0;padding-left:20px}
.cs-recap li,.cs-pitfalls li,.cs-refs li,.cs-questions li,.cs-steps li{margin:4px 0;font-size:13.5px;line-height:1.6}
.cs-glossary{background:#F0FDFA;border-color:#99F6E4}
.cs-glossary .cs-card-title{color:#0F766E}
.cs-pitfalls{background:#FFFBEB;border-color:#FDE68A}
.cs-pitfalls .cs-card-title{color:#92400E}
.cs-questions{background:#F5F3FF;border-color:#DDD6FE}
.cs-questions .cs-card-title{color:#5B21B6}
.cs-refs{background:#F8FAFC;border-color:#CBD5E1}
.cs-refs a{color:#0F766E;text-decoration:none;font-weight:600}
.cs-refs a:hover{text-decoration:underline}
.cs-callout{margin:12px 0;padding:11px 14px;border-left:4px solid #0D9488;background:#F0FDFA;border-radius:0 8px 8px 0;font-size:13.5px;line-height:1.68;color:#134E4A}
.cs-callout-info{border-left-color:#2563EB;background:#EFF6FF;color:#1E3A8A}
.cs-callout-warn{border-left-color:#D97706;background:#FFFBEB;color:#78350F}
.cs-table-wrap{overflow-x:auto;margin:8px 0}
.cs-table{width:100%;border-collapse:collapse;font-size:12.8px;background:#FFFFFF;border-radius:8px;overflow:hidden}
.cs-table th{background:#F3F4F6;color:#374151;font-weight:700;text-align:left;padding:7px 9px;border-bottom:1px solid #E5E7EB;white-space:nowrap}
.cs-table td{padding:7px 9px;border-bottom:1px solid #F3F4F6;vertical-align:top;line-height:1.5}
.cs-table tr:last-child td{border-bottom:none}
.cs-td-term{font-weight:700;color:#115E59;white-space:nowrap}
.cs-td-unit{color:#4B5563;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;white-space:nowrap}
.cs-code{margin:12px 0;padding:12px 14px;background:#0F172A;color:#E2E8F0;border-radius:9px;overflow-x:auto;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.3px;line-height:1.55}
.cs-code code{background:none;padding:0;color:inherit;font-size:inherit}
.cs-course-body code{background:#F1F5F9;padding:1px 5px;border-radius:4px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px;color:#0F172A}
.cs-schedule-note{margin-top:16px;padding:9px 12px;background:#F3F4F6;border-radius:8px;font-size:12px;color:#4B5563}
* { box-sizing: border-box; }
body { margin: 0; padding: 0; background: #F4F4F5; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', Arial, sans-serif; color: #18181B; }
.wrap { max-width: 720px; margin: 0 auto; background: #FFFFFF; min-height: 100vh; }
.masthead { padding: 14px 16px 10px; border-bottom: 1px solid #F1F5F9; background: #FFFFFF; }
.tabs-bar { position: sticky; top: 0; z-index: 30; display: flex; gap: 6px; overflow-x: auto; padding: 8px 12px; background: rgba(255,255,255,0.97); backdrop-filter: blur(8px); border-bottom: 1px solid #E5E7EB; -webkit-overflow-scrolling: touch; scrollbar-width: none; }
.tabs-bar::-webkit-scrollbar { display: none; }
.tab-btn { flex: 0 0 auto; display: inline-flex; align-items: center; gap: 4px; padding: 6px 12px; border-radius: 999px; border: 1px solid #E5E7EB; background: #F9FAFB; color: #374151; font-size: 12.5px; font-weight: 600; text-decoration: none; white-space: nowrap; }
.tab-btn.active { background: #111827; color: #FFFFFF; border-color: #111827; }
.tab-cnt { font-size: 10.5px; opacity: 0.78; }
.sec-hdr { padding: 10px 16px; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #F3F4F6; }
.card { display: block; padding: 13px 16px; border-bottom: 1px solid #F3F4F6; text-decoration: none; color: inherit; scroll-margin-top: 72px; transition: background-color 0.25s ease; }
.card:active { background: #F8FAFC; }
.card-flash { background: #FEF3C7 !important; }
.card-title { font-size: 15px; font-weight: 700; color: #111827; line-height: 1.42; }
.card-sum { font-size: 13px; color: #4B5563; line-height: 1.55; margin-top: 5px; }
.card-meta { font-size: 11.5px; color: #6B7280; margin-top: 6px; display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.stage-box { margin: 12px; border: 1px solid #E5E7EB; border-radius: 10px; overflow: hidden; background: #FFFFFF; }
.stage-hdr { padding: 9px 14px; background: #F0FDFA; color: #115E59; font-size: 13.5px; font-weight: 800; border-bottom: 1px solid #CCFBF1; display: flex; justify-content: space-between; }
.day-row { display: flex; justify-content: space-between; align-items: center; padding: 9px 14px; border-bottom: 1px solid #F3F4F6; font-size: 13px; color: #374151; text-decoration: none; scroll-margin-top: 72px; }
.day-row:last-child { border-bottom: none; }
.day-row.upcoming { color: #9CA3AF; }
.day-row.today { background: #F0FDFA; font-weight: 700; color: #0F766E; }
.badge { font-size: 10.5px; padding: 1px 6px; border-radius: 4px; font-weight: 700; white-space: nowrap; }
.empty-note { padding: 36px 20px; text-align: center; color: #6B7280; font-size: 13.5px; line-height: 1.7; }"""


def _tabs_html(active_key: str, counts: dict[str, int]) -> str:
    parts = []
    for key, fname, label, _ in CAT_PAGES:
        cls = "tab-btn active" if key == active_key else "tab-btn"
        cnt = counts.get(key, 0)
        parts.append(f'<a class="{cls}" href="{fname}">{html.escape(label)} <span class="tab-cnt">{cnt}</span></a>')
    return "".join(parts)


def _restore_js(page_name: str) -> str:
    return f"""<script>
(function(){{
  if ('scrollRestoration' in history) {{ history.scrollRestoration = 'manual'; }}
  var KEY = 'qq_digest_pos_{page_name}';
  var lastId = '';
  function savePos(cardId) {{
    var cid = cardId || lastId || '';
    var y = window.scrollY || window.pageYOffset || 0;
    try {{ sessionStorage.setItem(KEY, JSON.stringify({{ page: '{page_name}', cardId: cid, scrollY: y, ts: Date.now() }})); }} catch (e) {{}}
  }}
  function flashCard(el) {{
    if (!el) return;
    el.classList.add('card-flash');
    setTimeout(function() {{ el.classList.remove('card-flash'); }}, 1200);
  }}
  function restorePos() {{
    var targetId = (location.hash || '').replace(/^#/, '');
    var saved = null;
    try {{ saved = JSON.parse(sessionStorage.getItem(KEY) || 'null'); }} catch (e) {{}}
    if (!targetId && saved && saved.cardId) {{ targetId = saved.cardId; }}
    var run = function() {{
      if (targetId) {{
        var el = document.getElementById(targetId);
        if (el) {{
          el.scrollIntoView({{ behavior: 'instant', block: 'center' }});
          flashCard(el);
          return;
        }}
      }}
      if (saved && typeof saved.scrollY === 'number' && saved.scrollY > 0) {{
        window.scrollTo(0, saved.scrollY);
      }}
    }};
    run();
    requestAnimationFrame(function() {{ run(); setTimeout(run, 80); setTimeout(run, 220); }});
  }}
  document.addEventListener('click', function(ev) {{
    var a = ev.target && ev.target.closest ? ev.target.closest('a[data-card-id]') : null;
    if (!a) return;
    var cid = a.getAttribute('data-card-id');
    lastId = cid;
    try {{ history.replaceState(null, '', location.pathname + '#' + cid); }} catch (e) {{}}
    savePos(cid);
  }}, true);
  window.addEventListener('pagehide', function() {{ savePos(); }});
  document.addEventListener('DOMContentLoaded', restorePos);
  window.addEventListener('load', restorePos);
  window.addEventListener('pageshow', function() {{ restorePos(); }});
}})();
</script>"""



def _render_article_page(
    item: dict[str, Any], sec: dict[str, Any], edition: dict[str, str],
    prevent_auto_link_fn: Callable[[str], str], card_id: str = "",
) -> str:
    cat_key = sec.get("key", "ai_focus")
    back_file = CAT_FILE_MAP.get(cat_key, "index.html")
    back_href = f"../../{back_file}" + (f"#{card_id}" if card_id else "")
    title = html.escape(item.get("title") or "")
    source = html.escape(item.get("source") or "")
    orig_url = html.escape(item.get("url") or "", quote=True)
    accent = sec.get("accent", "#2563EB")
    date_disp = prevent_auto_link_fn(edition.get("date_str", ""))
    time_disp = prevent_auto_link_fn(edition.get("time_str", ""))
    meta_html = ""
    tech_meta = item.get("tech_meta") or []
    if tech_meta:
        rows = "".join(
            f'<div style="display:flex;gap:8px;padding:6px 0;border-bottom:1px solid #F3F4F6;font-size:12.5px;">'
            f'<span style="color:#6B7280;min-width:74px;flex-shrink:0;">{html.escape(str(k))}</span>'
            f'<span style="color:#111827;font-weight:600;word-break:break-word;">{html.escape(str(v))}</span></div>'
            for k, v in tech_meta
        )
        meta_html = f'<div style="margin:12px 0;padding:8px 12px;background:#F9FAFB;border:1px solid #E5E7EB;border-radius:8px;">{rows}</div>'
    if item.get("body_html_rich"):
        body_html = str(item["body_html_rich"])
    else:
        paras = item.get("body_paras") or ([item["summary"]] if item.get("summary") else [])
        body_html = "".join(
            f'<p style="margin:0 0 13px 0;font-size:15px;line-height:1.75;color:#1F2937;">{html.escape(p)}</p>'
            for p in paras if (p or "").strip()
        )
    hero_html = f'<div style="margin:12px 0;"><img src="{html.escape(item["img"], quote=True)}" alt="" style="width:100%;max-height:360px;object-fit:cover;border-radius:8px;display:block;" /></div>' if item.get("img") else ""
    extra_html = "".join(
        f'<a href="{html.escape(u, quote=True)}" target="_blank" rel="noopener" style="display:inline-block;margin:6px 8px 0 0;padding:7px 12px;border:1px solid #D1D5DB;border-radius:6px;font-size:12.5px;color:#374151;text-decoration:none;font-weight:600;">{html.escape(lbl)} &rarr;</a>'
        for lbl, u in (item.get("extra_links") or [])
    )
    orig_btn = f'<a href="{orig_url}" target="_blank" rel="noopener" style="display:inline-block;margin:6px 8px 0 0;padding:7px 14px;background:{accent};color:#FFFFFF;border-radius:6px;font-size:12.5px;text-decoration:none;font-weight:700;">查看原文 &rarr;</a>' if (cat_key != "ai_systems_course" and orig_url) else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8" /><meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{title} - 每日热榜简报</title><style>{_shared_css()}</style></head>
<body><div class="wrap">
  <div style="position:sticky;top:0;z-index:20;padding:10px 14px;background:rgba(255,255,255,0.97);border-bottom:1px solid #E5E7EB;display:flex;justify-content:space-between;align-items:center;">
    <a href="{back_href}" onclick="if (history.length > 1 && document.referrer && document.referrer.indexOf(location.host) !== -1) {{ history.back(); return false; }}" style="font-size:13.5px;color:#111827;text-decoration:none;font-weight:700;">&larr; {'返回课程目录' if cat_key == 'ai_systems_course' else '返回' + html.escape(sec.get('title', '列表'))}</a>
    <span style="font-size:11.5px;color:#6B7280;">{source}</span>
  </div>
  <article style="padding:18px 16px 32px;">
    <div style="display:inline-block;padding:2px 8px;border-radius:4px;background:{sec.get('accent_bg', '#EEF2FF')};color:{accent};font-size:11.5px;font-weight:700;">{html.escape(sec.get('title', ''))}</div>
    <h1 style="margin:10px 0 8px;font-size:20px;line-height:1.4;color:#111827;">{title}</h1>
    <div style="font-size:12px;color:#6B7280;margin-bottom:12px;">{date_disp} {time_disp} 北京时间 · {source}</div>
    {meta_html}{hero_html}<div class="article-body" style="margin-top:14px;">{body_html}</div>
    <div style="margin-top:18px;padding-top:14px;border-top:1px solid #F3F4F6;">{orig_btn}{extra_html}</div>
  </article>
</div></body></html>"""


def _render_category_page(
    cat_key: str, page_name: str, label: str, accent: str,
    sec: dict[str, Any] | None, counts: dict[str, int],
    edition: dict[str, str], date_slug: str,
    prevent_auto_link_fn: Callable[[str], str],
    clean_summary_fn: Callable[[str, int], str],
) -> str:
    date_disp = prevent_auto_link_fn(edition.get("date_str", date_slug))
    time_disp = prevent_auto_link_fn(edition.get("time_str", ""))
    items = (sec or {}).get("items", [])
    sl = 125 if cat_key in ("github_os", "huggingface") else 95
    if not items:
        body = (
            f'<div class="empty-note">本期（{html.escape(edition.get("slot", ""))}）未更新「{html.escape(label)}」榜单。<br/>'
            '该专区每日北京时间 <strong>07:17 早间版</strong> 自动刷新。<br/><br/>'
            '<a href="index.html" style="color:#2563EB;font-weight:700;text-decoration:none;">查看 AI 焦点 &rarr;</a></div>'
        )
    else:
        cards = []
        for idx, it in enumerate(items, 1):
            aid = _safe_aid(it.get("fp", f"{cat_key}-{idx}"))
            cid = f"item-{aid}"
            sm = html.escape(clean_summary_fn(it.get("summary", ""), sl))
            sum_html = f'<div class="card-sum">{sm}</div>' if sm else ""
            pw = '<span class="badge" style="background:#FEE2E2;color:#991B1B;">付费墙</span>' if it.get("paywalled") else ""
            cards.append(
                f'<a class="card" id="{cid}" data-card-id="{cid}" href="articles/{date_slug}/{aid}.html">'
                f'<div class="card-title"><span style="color:{accent};margin-right:6px;">{idx}</span>{html.escape(it.get("title", ""))}</div>'
                f'{sum_html}<div class="card-meta"><span>{html.escape(it.get("source", ""))}</span>{pw}'
                f'<span style="margin-left:auto;color:{accent};font-weight:600;">详情 &rarr;</span></div></a>'
            )
        body = (
            f'<div class="sec-hdr" style="background:{(sec or {}).get("accent_bg", "#F9FAFB")};">'
            f'<span style="font-size:14.5px;font-weight:800;color:{(sec or {}).get("title_color", "#111827")};">{html.escape(label)}</span>'
            f'<span style="font-size:11.5px;color:{accent};font-weight:600;">共 {len(items)} 条 · {html.escape(edition.get("slot", ""))}</span></div>'
            + "".join(cards)
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{html.escape(label)} - 每日热榜简报</title><style>{_shared_css()}</style></head>
<body><div class="wrap">
  <header class="masthead">
    <div style="font-size:17px;font-weight:800;color:#111827;">每日热榜简报 · 中文阅读版</div>
    <div style="font-size:11.5px;color:#52525B;margin-top:3px;">{date_disp} {time_disp} 北京时间 · {html.escape(edition.get("slot", ""))} · 100%海外</div>
  </header>
  <nav class="tabs-bar">{_tabs_html(cat_key, counts)}</nav>
  <main>{body}</main>
</div>{_restore_js(page_name)}</body></html>"""


def _render_course_page(
    course_sec: dict[str, Any] | None, catalog: list[dict[str, Any]],
    current_day: int, counts: dict[str, int], edition: dict[str, str],
    date_slug: str, prevent_auto_link_fn: Callable[[str], str],
) -> str:
    date_disp = prevent_auto_link_fn(edition.get("date_str", date_slug))
    time_disp = prevent_auto_link_fn(edition.get("time_str", ""))
    today_it = (course_sec or {}).get("items", [None])[0]
    today_html = ""
    if today_it:
        aid = _safe_aid(today_it.get("fp", f"course-day-{current_day:02d}"))
        cid = f"item-{aid}"
        today_html = (
            f'<a class="card" id="{cid}" data-card-id="{cid}" href="articles/{date_slug}/{aid}.html" style="background:#F0FDFA;border-bottom:2px solid #99F6E4;">'
            f'<div style="font-size:11px;font-weight:800;color:#0F766E;margin-bottom:4px;">今日精讲 · {html.escape(today_it.get("source", ""))}</div>'
            f'<div class="card-title" style="color:#115E59;">{html.escape(today_it.get("title", ""))}</div>'
            f'<div class="card-sum" style="color:#134E4A;">{html.escape(today_it.get("summary", ""))}</div>'
            f'<div class="card-meta"><span style="color:#0D9488;font-weight:700;">点击展开术语速查 / 图解 / 实操代码 / 自检题 &rarr;</span></div></a>'
        )
    stages_html = []
    for st in catalog:
        rows = []
        for d in st["days"]:
            did = f"item-{d['slug']}"
            if d["status"] in ("today", "done"):
                bg, fg, lbl = ("#0D9488", "#FFFFFF", "今日") if d["status"] == "today" else ("#CCFBF1", "#0F766E", "已解锁")
                rows.append(
                    f'<a class="day-row {d["status"]}" id="{did}" data-card-id="{did}" href="articles/{date_slug}/{d["slug"]}.html">'
                    f'<span>Day {d["day"]:02d} · {html.escape(d["topic"])}</span>'
                    f'<span class="badge" style="background:{bg};color:{fg};">{lbl}</span></a>'
                )
            else:
                rows.append(
                    f'<div class="day-row upcoming" id="{did}"><span>Day {d["day"]:02d} · {html.escape(d["topic"])}</span>'
                    f'<span class="badge" style="background:#F3F4F6;color:#9CA3AF;">待解锁</span></div>'
                )
        stages_html.append(
            f'<div class="stage-box"><div class="stage-hdr"><span>阶段 {st["stage"]} · {html.escape(st["name"])}</span><span>{html.escape(st["range"])}</span></div>{"".join(rows)}</div>'
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width,initial-scale=1" />
<title>AI 系统课程 - 每日热榜简报</title><style>{_shared_css()}</style></head>
<body><div class="wrap">
  <header class="masthead">
    <div style="font-size:17px;font-weight:800;color:#111827;">AI 系统与底座 · 60 天课程目录</div>
    <div style="font-size:11.5px;color:#52525B;margin-top:3px;">{date_disp} {time_disp} 北京时间 · 当前进度 Day {current_day:02d}/{sum(len(s['days']) for s in catalog)}</div>
  </header>
  <nav class="tabs-bar">{_tabs_html("ai_systems_course", counts)}</nav>
  <main>{today_html}{"".join(stages_html)}</main>
</div>{_restore_js("course.html")}</body></html>"""


def build_pages_site(
    sections: list[dict[str, Any]], edition: dict[str, str], now: dt.datetime,
    pages_dir: Path, pages_base_url: str, retention_days: int,
    prevent_auto_link_fn: Callable[[str], str], clean_summary_fn: Callable[[str, int], str],
) -> tuple[int, int]:
    import ai_systems_course
    date_slug = now.strftime("%Y-%m-%d")
    articles_root = pages_dir / "articles"
    day_dir = articles_root / date_slug
    day_dir.mkdir(parents=True, exist_ok=True)
    (pages_dir / ".nojekyll").write_text("", encoding="utf-8")
    pruned = _prune_old_articles(articles_root, now, retention_days)
    sec_map = {s["key"]: s for s in sections}
    counts = {k: len(sec_map.get(k, {}).get("items", [])) for k, _, _, _ in CAT_PAGES}
    counts["ai_systems_course"] = ai_systems_course.TOTAL_DAYS
    written = 0
    for sec in sections:
        for idx, item in enumerate(sec["items"], 1):
            aid = _safe_aid(item.get("fp", f"{sec['key']}-{idx}"))
            rel_path = f"articles/{date_slug}/{aid}.html"
            (pages_dir / rel_path).write_text(
                _render_article_page(item, sec, edition, prevent_auto_link_fn, card_id=f"item-{aid}"),
                encoding="utf-8",
            )
            item["detail_url"] = f"{pages_base_url.rstrip('/')}/{rel_path}"
            written += 1
    course_sec = sec_map.get("ai_systems_course")
    cur_item = (course_sec or {}).get("items", [{}])[0]
    current_day = int(cur_item.get("course_day", 1) or 1)
    current_cycle = int(cur_item.get("course_cycle", 1) or 1)
    if course_sec:
        for d in range(1, current_day):
            cit = ai_systems_course.build_course_item(d, current_cycle, now)
            aid = _safe_aid(cit["fp"])
            (day_dir / f"{aid}.html").write_text(
                _render_article_page(cit, course_sec, edition, prevent_auto_link_fn, card_id=f"item-{aid}"),
                encoding="utf-8",
            )
            written += 1
    catalog = ai_systems_course.get_course_catalog(current_day)
    for key, fname, label, accent in CAT_PAGES:
        if key == "ai_systems_course":
            doc = _render_course_page(course_sec, catalog, current_day, counts, edition, date_slug, prevent_auto_link_fn)
        else:
            doc = _render_category_page(key, fname, label, accent, sec_map.get(key), counts, edition, date_slug, prevent_auto_link_fn, clean_summary_fn)
        (pages_dir / fname).write_text(doc, encoding="utf-8")
    return written, pruned