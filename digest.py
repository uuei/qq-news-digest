#!/usr/bin/env python3
"""QQ 邮箱定时新闻推送脚本（微博热搜紧凑风 · 三大品类 TOP 30 · 全中文直读）。

特点：
- 五大专区：AI 焦点 / AI 系统课程 / GitHub 开源 / Hugging Face / 科技资讯（硬件≤20%）
- TOP 1–10 展示醒目序号 + 热度徽章 + 右侧缩略图（无图自动满宽）+ 2–4 句完整中文正文
- 11–30 展示超紧凑单行热搜标题榜（无图无正文，大幅压缩长度与 HTML 体积）
- 零 API Key 默认全中文：优先中文国际源 + 免 Key 免费翻译接口（gtx 主用 / MyMemory 备选）
- 可选 OpenAI 兼容 LLM 环境变量（LLM_API_KEY / LLM_BASE_URL / LLM_MODEL）自动升级润色翻译
- 11–30 名仅翻译标题，加速运行并降低限流风险
"""

from __future__ import annotations

import argparse
import concurrent.futures
import calendar
import datetime as dt
import hashlib
import html
import json
import os
import re
import smtplib
import sys
import time
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

import feedparser
try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

import pages_builder
import dev_sources
import ai_systems_course
import requests

# -------------------- 基础配置 --------------------

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
BASE_DIR = Path(__file__).resolve().parent
HISTORY_FILE = BASE_DIR / "sent_history.json"
HISTORY_RETENTION_DAYS = 7
REQUEST_TIMEOUT = 10
MAX_FEED_WORKERS = 8
DETAIL_LIMIT = 10  # 每个品类前 10 条为带图详情，11–30 为单行热搜榜
TECH_HW_MAX_TOP10 = 2   # 「科技与 AI」前 10 精选中硬件类上限（<=20%）
TECH_HW_MAX_TOTAL = 6   # 「科技与 AI」Top 30 中硬件类上限（<=20%）
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

DEFAULT_QQ_EMAIL = ""
PAGES_BASE_URL = os.getenv("PAGES_BASE_URL", "https://uuei.github.io/qq-news-digest").strip().rstrip("/")
PAGES_DIR = Path(os.getenv("PAGES_DIR", str(BASE_DIR / "site_dist")))
PAGES_RETENTION_DAYS = 14
ARTICLE_FETCH_WORKERS = 10

PAYWALLED_DOMAINS: set[str] = {
    "bloomberg.com",
    "wsj.com",
    "ft.com",
    "nytimes.com",
    "theinformation.com",
    "economist.com",
    "washingtonpost.com",
    "barrons.com",
    "seekingalpha.com",
    "wired.com",
    "businessinsider.com",
    "forbes.com",
    "newyorker.com",
    "theatlantic.com",
    "telegraph.co.uk",
    "thetimes.com",
    "times.co.uk",
    "scmp.com",
    "nikkei.com",
    "hbr.org",
    "medium.com",
}

_PAYWALL_SOURCE_HINTS = (
    "bloomberg", "wall street journal", "wsj", "financial times",
    "new york times", "nytimes", "the information", "economist",
    "washington post", "barron", "seeking alpha", "business insider",
    "new yorker", "the atlantic", "telegraph", "nikkei", "hbr",
)


def is_paywalled(url: str, source: str = "") -> bool:
    """判断链接或来源是否属于常见付费墙站点。"""
    src_low = (source or "").lower()
    if any(h in src_low for h in _PAYWALL_SOURCE_HINTS):
        return True
    try:
        host = (urlparse(url or "").netloc or "").lower().split(":")[0]
        if host.startswith("www."):
            host = host[4:]
        return any(host == d or host.endswith("." + d) for d in PAYWALLED_DOMAINS)
    except Exception:
        return False

# 三大新闻板块稳定 RSS 源（配合 GitHub 开源 & Hugging Face 专区，共 5 个专区）（全部 100% 海外来源，0% 国内配额，全中文翻译）
SECTIONS_CONFIG: list[dict[str, Any]] = [
    {
        "key": "ai_focus",
        "title": "AI 焦点",
        "accent": "#6366F1",
        "accent_bg": "#EEF2FF",
        "title_color": "#312E81",
        "meta_color": "#4338CA",
        "intl_target": 30,
        "domestic_target": 0,
        "intl_feeds": [
            (
                "Google News AI",
                "https://news.google.com/rss/search?q=(OpenAI+OR+Anthropic+OR+Gemini+OR+Claude+OR+LLM+OR+DeepSeek)+when:1d&hl=en-US&gl=US&ceid=US:en",
            ),
            (
                "Google News AI Agent",
                "https://news.google.com/rss/search?q=(AI+agent+OR+MCP+OR+coding+agent+OR+Cursor+OR+LangChain+OR+Windsurf)+when:1d&hl=en-US&gl=US&ceid=US:en",
            ),
            (
                "Google News 开源AI",
                "https://news.google.com/rss/search?q=(Hugging+Face+OR+Llama+OR+Qwen+OR+Mistral+OR+AI+startup+funding+OR+reasoning+model)+when:1d&hl=en-US&gl=US&ceid=US:en",
            ),
            ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/"),
            ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
            ("MIT Tech Review", "https://www.technologyreview.com/feed/"),
        ],
        "domestic_feeds": [],
    },
    {
        "key": "tech_info",
        "title": "科技资讯",
        "accent": "#2563EB",
        "accent_bg": "#EFF6FF",
        "title_color": "#1E3A8A",
        "meta_color": "#1D4ED8",
        "intl_target": 30,
        "domestic_target": 0,
        "intl_feeds": [
            ("TechCrunch", "https://techcrunch.com/feed/"),
            ("The Verge", "https://www.theverge.com/rss/index.xml"),
            ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
            ("Wired", "https://www.wired.com/feed/rss"),
            ("Engadget", "https://www.engadget.com/rss.xml"),
            ("Hacker News", "https://hnrss.org/frontpage?count=30"),
            (
                "Google News 科技",
                "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en",
            ),
        ],
        "domestic_feeds": [],
    },
]

# -------------------- 工具函数 --------------------


def now_shanghai() -> dt.datetime:
    return dt.datetime.now(SHANGHAI_TZ)


def get_edition_info(now: dt.datetime) -> dict[str, str]:
    hour = now.hour
    date_str = now.strftime("%Y年%m月%d日")
    weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]
    time_str = now.strftime("%H:%M")

    if 5 <= hour < 11:
        slot = "早间版"
        next_edition = "今日 12:17（午间版）"
    elif 11 <= hour < 17:
        slot = "午间版"
        next_edition = "今日 22:17（晚间版）"
    else:
        slot = "晚间版"
        next_edition = "明日 07:17（早间版）"

    return {
        "slot": slot,
        "date_str": f"{date_str} {weekday}",
        "time_str": time_str,
        "next_edition": next_edition,
        "subject": f"【热榜简报 · {slot}】{now.strftime('%m/%d')} AI·系统课·GitHub·HF·科技",
    }


def canonicalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        drop_prefixes = ("utm_", "spm", "fbclid", "gclid", "mc_", "ref", "at_")
        qs = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if not k.lower().startswith(drop_prefixes)
        ]
        cleaned = parsed._replace(query=urlencode(qs), fragment="")
        return urlunparse(cleaned).rstrip("/")
    except Exception:
        return url


def make_fingerprint(title: str, url: str) -> str:
    norm_title = re.sub(r"[\s\W_]+", "", (title or "").lower())
    norm_url = canonicalize_url(url).lower()
    raw = f"{norm_url}||{norm_title}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def strip_html(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_mostly_chinese(text: str) -> bool:
    if not text:
        return True
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    alpha = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if cjk == 0 and alpha > 0:
        return False
    return cjk >= max(2, alpha * 0.35)


def truncate_text(text: str, max_len: int = 240) -> str:
    text = strip_html(text)
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    cut = text[:max_len].rstrip()
    for sep in ("。", "！", "？", "；", ". ", "! ", "? ", " ", "，"):
        idx = cut.rfind(sep)
        if idx >= max_len // 2:
            cut = cut[: idx + (1 if sep in ("。", "！", "？") else 0)].rstrip(" ,，;；")
            break
    return cut + ("" if cut.endswith(("。", "！", "？")) else "…")



_JUNK_SUMMARY_RE = re.compile(
    r"(点击右侧原文链接|查看详细内容|点击查看详情|查看详情|最新报道|阅读原文了解更多|请点击.*原文|"
    r"click here to read|read the full article|view full coverage|"
    r"^\s*(?:Article URL|Comments URL|Points|#\s*Comments)\s*:)",
    flags=re.I,
)

_LEAD_BOILERPLATE_RE = re.compile(
    r"^(?:"
    r"IT之家\s*\d+\s*月\s*\d+\s*日消息[，,：:\s]*(?:(?:当地时间|据[^，,。]{1,12}消息)\s*[\d年月日\s]*[，,：:\s]*)?"
    r"|据[一-鿿A-Za-z0-9·]{2,14}(?:报道|消息|透露|称)[，,：:\s]*"
    r"|(?:独家报道|独家|剧透警告|最新消息|快讯|突发|重磅|综合报道)[：:\s]*"
    r"|(?:新浪科技|腾讯科技|快科技|观察者网|澎湃新闻|第一财经|界面新闻)\s*\d*\s*月?\s*\d*\s*日?(?:消息|讯)[，,：:\s]*"
    r")+",
    flags=re.I,
)


def clean_and_trim_summary(text: str, max_len: int = 85) -> str:
    """清洗新闻套话与占位废话，统一裁剪至 1–2 句精炼摘要（<=85字），无实质内容返回空串。"""
    s = strip_html(text)
    if not s:
        return ""
    if _JUNK_SUMMARY_RE.search(s):
        return ""
    s = re.sub(r"(?:Article URL|Comments URL)\s*:\s*\S+|Points\s*:\s*\d+|#\s*Comments\s*:\s*\d+", "", s, flags=re.I).strip(" |·-—,:：，;；")
    if not s or re.fullmatch(r"(?:Comments?|Points?|Article|URL|\s)+", s, flags=re.I):
        return ""
    # 连续剥离开头套话
    for _ in range(3):
        ns = _LEAD_BOILERPLATE_RE.sub("", s).strip(" ，,：:；;-—")
        if ns == s:
            break
        s = ns
    if not s or len(s) < 12 or _JUNK_SUMMARY_RE.search(s):
        return ""
    if len(s) <= max_len:
        return s

    # 优先取前 1–2 句，不超过 max_len
    parts = re.split(r"(?<=[。！？!?])", s)
    acc = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if not acc:
            if len(part) <= max_len:
                acc = part
            else:
                break
        elif len(acc) + len(part) <= max_len:
            acc += part
        else:
            break
    if len(acc) >= 30:
        return acc

    cut = s[:max_len].rstrip()
    for sep in ("。", "！", "？", "；", "，", ". ", "! ", "? ", " "):
        idx = cut.rfind(sep)
        if idx >= 42:
            cut = cut[: idx + (1 if sep in ("。", "！", "？") else 0)].rstrip(" ,，;；:：-—")
            break
    return cut + ("" if cut.endswith(("。", "！", "？")) else "…")


_EN_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "has", "have", "had",
    "are", "was", "were", "will", "would", "could", "should", "about", "after",
    "over", "into", "onto", "under", "says", "said", "say", "new", "now", "out",
    "how", "why", "what", "who", "when", "where", "all", "its", "his", "her",
    "their", "you", "your", "our", "can", "not", "more", "most", "just", "one",
    "two", "three", "year", "years", "day", "days", "week", "month", "first",
    "last", "get", "gets", "got", "may", "might", "also", "been", "being",
    "here", "there", "than", "then", "them", "they", "but", "off", "via",
    "back", "amid", "as", "on", "in", "at", "to", "of", "by", "is", "it", "be",
}


def _title_tokens(title: str) -> tuple[set[str], set[str], set[str]]:
    """返回 (英文实词集合, 中文二元组集合, 书名号作品名集合)。"""
    t = (title or "").lower()
    en_words = {
        w for w in re.findall(r"[a-z0-9]{3,}", t)
        if w not in _EN_STOPWORDS
    }
    cjk_chars = "".join(re.findall(r"[一-鿿]+", title or ""))
    cjk_bigrams = {cjk_chars[i : i + 2] for i in range(max(0, len(cjk_chars) - 1))}
    quotes = {
        q.strip()
        for q in re.findall(r"《([^》]{3,20})》", title or "")
        if q.strip()
    }
    return en_words, cjk_bigrams, quotes


def titles_are_similar(title_a: str, title_b: str) -> bool:
    """判断两条标题是否报道同一事件（支持英文原标题与中文译题）。"""
    en_a, zh_a, q_a = _title_tokens(title_a)
    en_b, zh_b, q_b = _title_tokens(title_b)

    # 共享书名号中的核心作品名（例如《复仇者联盟：世界末日》）
    if q_a and q_b:
        if q_a & q_b:
            return True
        for qa in q_a:
            for qb in q_b:
                if len(qa) >= 4 and len(qb) >= 4 and (qa in qb or qb in qa):
                    return True

    # 英文词重叠（Jaccard 或 >=3 个实词重叠）
    if en_a and en_b:
        inter = en_a & en_b
        union = en_a | en_b
        jac = len(inter) / len(union) if union else 0.0
        min_len = min(len(en_a), len(en_b))
        if jac >= 0.40:
            return True
        if len(inter) >= 3 and len(inter) / max(1, min_len) >= 0.50:
            return True

    # 中文二元组重叠（解决“克里米亚大桥”“杜特尔特”等跨源重复）
    if zh_a and zh_b:
        inter_z = zh_a & zh_b
        union_z = zh_a | zh_b
        jac_z = len(inter_z) / len(union_z) if union_z else 0.0
        min_z = min(len(zh_a), len(zh_b))
        if jac_z >= 0.36:
            return True
        if len(inter_z) >= 4 and len(inter_z) / max(1, min_z) >= 0.42:
            return True
        if len(inter_z) >= 6 and len(inter_z) / max(1, min_z) >= 0.35:
            return True

    return False


def _is_similar_to_any(title: str, existing_titles: list[str]) -> bool:
    for ex in existing_titles:
        if titles_are_similar(title, ex):
            return True
    return False


def extract_image_url(entry: Any, raw_summary: str) -> str:
    """尽量从 media:thumbnail / media:content / enclosure / 正文首图提取 HTTPS 缩略图。"""
    candidates: list[str] = []

    for key in ("media_thumbnail", "media_content"):
        arr = getattr(entry, key, None) or []
        if isinstance(arr, list):
            for obj in arr:
                u = obj.get("url") if isinstance(obj, dict) else None
                if u:
                    candidates.append(str(u))

    for link in getattr(entry, "links", None) or []:
        if not isinstance(link, dict):
            continue
        href = link.get("href", "")
        ltype = (link.get("type") or "").lower()
        rel = (link.get("rel") or "").lower()
        if href and ("image" in ltype or (rel == "enclosure" and re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", href, re.I))):
            candidates.append(str(href))

    # 从 HTML 正文 / content 中查找首图
    blobs = [raw_summary]
    for c in getattr(entry, "content", None) or []:
        if isinstance(c, dict) and c.get("value"):
            blobs.append(str(c["value"]))
    for blob in blobs:
        if not blob:
            continue
        for m in re.finditer(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', blob, flags=re.I):
            candidates.append(html.unescape(m.group(1)))

    for url in candidates:
        u = url.strip()
        if not u.startswith(("http://", "https://")):
            continue
        if any(bad in u.lower() for bad in ("pixel", "tracking", "spacer", "1x1", "avatar", "favicon", "sprite", "doubleclick", "google.com/images")):
            continue
        # 若为 http 但非必要，尽量跳过混合内容风险或保留可用图
        if u.startswith("http://"):
            continue
        return u
    return ""


PRIMARY_MAX_AGE_HOURS = 24
FALLBACK_MAX_AGE_HOURS = 36
MIN_FRESH_ITEMS = 10

_JUNK_SOURCE_RE = re.compile(
    r"\b(kotaku|game\s*informer|gameinformer|ign|polygon|pc\s*gamer|pcgamer|eurogamer|gamespot|shattered\.io|destructoid|rock\s*paper\s*shotgun)\b",
    flags=re.I,
)

_JUNK_CONTENT_RE = re.compile(
    r"\b("
    r"wordle|connections\s+(?:today|hints|answers)|strands\s+(?:today|hints|answers)|"
    r"mini\s+crossword|crossword\s+(?:hints|answers|clues)|quordle|spelling\s+bee|nyt\s+games|"
    r"hints\s+and\s+answers|today'?s\s+(?:wordle|answers|hints)|"
    r"promo\s+codes?|coupon\s+codes?|discount\s+codes?|free\s+trial|gift\s+guide|"
    r"(?:tech\s+)?gifts?\s+for\s+(?:the\s+)?(?:dad|mom|him|her|kids|tech|everyone|someone|father|mother|parents)|best\s+gifts?|"
    r"holiday\s+gifts?|black\s+friday|cyber\s+monday|prime\s+day|"
    r"\d+%\s+off|save\s+up\s+to|best\s+deals?|deal\s+of\s+the\s+day|shopping\s+guide|"
    r"promo\s+and\s+deals|where\s+to\s+buy|"
    r"gta\s*(?:6|vi)|grand\s+theft\s+auto|fortnite|palworld|vampire\s+survivors|"
    r"zelda|legend\s+of\s+zelda|nintendo|playstation|ps5\s+game|xbox\s+game|"
    r"007\s+first\s+light|first\s+light\s+sequel|io\s+interactive|"
    r"dune(?::|\s+part|\s+3|\s+messiah)?|star\s+wars|marvel|dc\s+comics|"
    r"box\s+office|movie\s+trailer|live[- ]action\s+(?:film|movie|clip)|film\s+clip|"
    r"tv\s+show|netflix\s+series|hbo|disney\+|comic[- ]con|esports|"
    r"dazn|live\s+boxing|mma\s+fight|nfl\s+stream|nba\s+stream|fifa\s+world"
    r")\b"
    r"|(答案和提示|今日答案|填字游戏|今日谜题|促销代码|优惠码|折扣码|免费试用|"
    r"科技礼物|礼物指南|送给.*的.*礼物|好物推荐|薅羊毛|"
    r"塞尔达|堡垒之夜|吸血鬼幸存者|沙丘[：:]?|真人电影|电影片段|预告片|票房|电视剧|电竞|"
    r"\b007\b.*续集|第一缕曙光)",
    flags=re.I,
)

_MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_DATE_EN_RE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?\b",
    flags=re.I,
)
_DATE_CN_RE = re.compile(r"(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日")
_DATE_ISO_RE = re.compile(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b")


def is_junk_article(title: str, summary: str = "", url: str = "", source: str = "") -> bool:
    if _JUNK_SOURCE_RE.search(f"{source} {url}"):
        return True
    return bool(_JUNK_CONTENT_RE.search(f"{title} {summary[:220]}"))


def has_stale_date_in_title(title: str, now_dt: dt.datetime, max_days_old: int = 2) -> bool:
    if not title:
        return False
    today = now_dt.date()
    cands: list[dt.date] = []
    for m in _DATE_ISO_RE.finditer(title):
        try:
            cands.append(dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    for m in _DATE_CN_RE.finditer(title):
        yr = int(m.group(1)) if m.group(1) else today.year
        try:
            d = dt.date(yr, int(m.group(2)), int(m.group(3)))
            if not m.group(1) and (d - today).days > 180:
                d = dt.date(yr - 1, d.month, d.day)
            cands.append(d)
        except ValueError:
            pass
    for m in _DATE_EN_RE.finditer(title):
        mo = _MONTH_MAP.get(m.group(1).lower().rstrip("."), 0)
        if not mo:
            continue
        yr = int(m.group(3)) if m.group(3) else today.year
        try:
            d = dt.date(yr, mo, int(m.group(2)))
            if not m.group(3) and (d - today).days > 180:
                d = dt.date(yr - 1, d.month, d.day)
            cands.append(d)
        except ValueError:
            pass
    return any(max_days_old < (today - d).days < 365 for d in cands)


def filter_fresh_items(
    items: list[dict[str, Any]], now_ts: float, now_dt: dt.datetime, min_keep: int = MIN_FRESH_ITEMS
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    stats = {"dropped_no_ts": 0, "dropped_future": 0, "dropped_stale_title": 0, "dropped_old": 0, "used_fallback_36h": 0}
    valid_24: list[dict[str, Any]] = []
    valid_36: list[dict[str, Any]] = []
    max_future = now_ts + 6 * 3600
    cut_24 = now_ts - PRIMARY_MAX_AGE_HOURS * 3600
    cut_36 = now_ts - FALLBACK_MAX_AGE_HOURS * 3600
    for it in items:
        ts = float(it.get("ts") or 0.0)
        if ts <= 0:
            stats["dropped_no_ts"] += 1
            continue
        if ts > max_future:
            stats["dropped_future"] += 1
            continue
        if has_stale_date_in_title(it.get("title", ""), now_dt, max_days_old=2):
            stats["dropped_stale_title"] += 1
            continue
        if ts >= cut_24:
            valid_24.append(it)
            valid_36.append(it)
        elif ts >= cut_36:
            valid_36.append(it)
        else:
            stats["dropped_old"] += 1
    if len(valid_24) >= min_keep:
        return valid_24, stats
    stats["used_fallback_36h"] = 1
    return valid_36, stats


def parse_entry_timestamp(entry: Any) -> float:
    for field in ("published_parsed", "updated_parsed"):
        parsed = getattr(entry, field, None)
        if parsed:
            try:
                return float(calendar.timegm(parsed))
            except Exception:
                pass
    for field in ("published", "updated"):
        raw = entry.get(field) if hasattr(entry, "get") else None
        if raw:
            try:
                return parsedate_to_datetime(raw).timestamp()
            except Exception:
                pass
    return 0.0


# -------------------- 历史记录与质量优先去重 --------------------


def item_quality_score(item: dict[str, Any]) -> tuple[int, int, int, int, float]:
    """统一可用性质量分：非付费墙/非受限 > 有完整公开正文 > 文本更长 > 有缩略图 > 更新时间。"""
    non_pw = 0 if (item.get("paywalled") or item.get("body_paywalled")) else 1
    paras = item.get("body_paras") or []
    body_len = sum(len(p) for p in paras) if paras else len(item.get("summary") or "")
    has_full = 1 if item.get("has_full_text") else 0
    has_img = 1 if item.get("img") else 0
    ts = float(item.get("ts") or 0.0)
    return (non_pw, has_full, body_len, has_img, ts)


def _normalize_history_entry(val: Any) -> dict[str, Any] | None:
    """兼容旧版字符串时间戳和新版带质量标记的字典记录。"""
    if isinstance(val, str):
        return {
            "ts": val,
            "is_paywalled": False,
            "has_full_text": True,
            "title": "",
            "legacy": True,
        }
    if isinstance(val, dict) and val.get("ts"):
        return {
            "ts": str(val["ts"]),
            "is_paywalled": bool(val.get("is_paywalled", False)),
            "has_full_text": bool(val.get("has_full_text", True)),
            "title": str(val.get("title") or ""),
            "legacy": bool(val.get("legacy", False)),
        }
    return None


def load_history(path: Path = HISTORY_FILE) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("entries", {})
        if isinstance(entries, dict):
            out: dict[str, dict[str, Any]] = {}
            for k, v in entries.items():
                norm = _normalize_history_entry(v)
                if norm is not None:
                    out[str(k)] = norm
            return out
    except Exception as exc:
        print(f"[WARN] 读取 {path.name} 失败，将重新初始化: {exc}", file=sys.stderr)
    return {}


def prune_history(entries: dict[str, Any], now: dt.datetime) -> dict[str, dict[str, Any]]:
    cutoff = now - dt.timedelta(days=HISTORY_RETENTION_DAYS)
    kept: dict[str, dict[str, Any]] = {}
    for fp, raw in entries.items():
        norm = _normalize_history_entry(raw)
        if norm is None:
            continue
        try:
            ts = dt.datetime.fromisoformat(norm["ts"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=SHANGHAI_TZ)
            if ts >= cutoff:
                kept[fp] = norm
        except Exception:
            continue
    return kept


def save_history(entries: dict[str, Any], path: Path = HISTORY_FILE) -> None:
    clean: dict[str, dict[str, Any]] = {}
    for fp, raw in entries.items():
        norm = _normalize_history_entry(raw)
        if norm is None:
            continue
        if norm.get("legacy"):
            clean[fp] = {"ts": norm["ts"], "is_paywalled": False, "has_full_text": True}
        else:
            clean[fp] = {
                "ts": norm["ts"],
                "is_paywalled": bool(norm.get("is_paywalled", False)),
                "has_full_text": bool(norm.get("has_full_text", False)),
                "title": str(norm.get("title") or "")[:120],
            }
    payload = {
        "version": 2,
        "retention_days": HISTORY_RETENTION_DAYS,
        "updated_at": now_shanghai().isoformat(timespec="seconds"),
        "entries": dict(sorted(clean.items(), key=lambda x: x[1]["ts"], reverse=True)),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def should_skip_by_history(item: dict[str, Any], history_entries: dict[str, Any]) -> bool:
    """跨天历史质量优先去重：若历史为付费墙/无正文且新条目免费可访问，则放行升级。"""
    cand_is_pw = bool(item.get("paywalled") or item.get("body_paywalled"))
    cand_title = (item.get("title") or "").strip()

    raw_exact = history_entries.get(item.get("fp", ""))
    if raw_exact is not None:
        rec = _normalize_history_entry(raw_exact)
        if rec is not None:
            if rec.get("legacy"):
                return True
            hist_low_quality = rec["is_paywalled"] or (not rec["has_full_text"])
            if hist_low_quality and not cand_is_pw:
                return False
            return True

    if cand_title:
        for raw_rec in history_entries.values():
            rec = _normalize_history_entry(raw_rec)
            if rec is None or not rec.get("title"):
                continue
            if titles_are_similar(cand_title, rec["title"]):
                hist_low_quality = rec["is_paywalled"] or (not rec["has_full_text"])
                if hist_low_quality and not cand_is_pw:
                    return False
                return True

    return False


# -------------------- RSS 并发抓取 --------------------


def fetch_feed(source_name: str, url: str, region: str) -> list[dict[str, Any]]:
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        parsed = feedparser.parse(resp.content)
    except Exception as exc:
        print(f"[WARN] 抓取跳过 [{source_name}]: {exc}", file=sys.stderr)
        return []

    is_gnews = "news.google.com" in url
    items: list[dict[str, Any]] = []
    for entry in parsed.entries[:30]:
        title = strip_html(entry.get("title", ""))
        link = canonicalize_url(entry.get("link", ""))
        if not title or not link:
            continue

        # 提取真实来源（Google News 通常在 title 末尾附 " - 来源名"）
        src = source_name
        if is_gnews:
            m = re.match(r"^(.*?)\s+-\s+([^-]{2,35})$", title)
            if m:
                title = m.group(1).strip()
                src = m.group(2).strip()

        raw_summary = entry.get("summary") or entry.get("description") or ""
        img_url = extract_image_url(entry, raw_summary) if not is_gnews else ""

        clean_summary = strip_html(raw_summary)
        # 去掉 Google News 重复标题的纯链接摘要
        if is_gnews and (len(clean_summary) < 18 or clean_summary.lower().startswith(title.lower()[:18])):
            clean_summary = ""
        # 去掉常见无意义前缀
        clean_summary = re.sub(r"^(Comments|Read more|View full coverage on Google News).*$", "", clean_summary, flags=re.I).strip()
        summary = truncate_text(clean_summary, max_len=240) if clean_summary else ""

        if is_junk_article(title, summary, link, src):
            continue

        items.append(
            {
                "title": title,
                "url": link,
                "summary": summary,
                "source": src,
                "region": region,  # "intl" or "domestic"
                "img": img_url,
                "ts": parse_entry_timestamp(entry),
                "fp": make_fingerprint(title, link),
                    "paywalled": is_paywalled(link, source_name),
            }
        )
    return items


# 科技板块选题倾向：AI 与软件方向优先，硬件类（芯片/手机/PC/机器人硬件/消费电子）<= 20%
_TECH_AI_SW_RE = re.compile(
    r"\b("
    r"ai|llm|llms|gpt|gpt-?\d|o[134]-?mini|chatgpt|openai|anthropic|claude|"
    r"gemini|deepmind|deepseek|llama|mistral|qwen|hugging\s*face|grok|perplexity|"
    r"agent|agents|agentic|mcp|model context protocol|rag|fine-?tun\w*|inference|"
    r"open[- ]?source|github|git|vscode|cursor|windsurf|copilot|codex|devin|"
    r"framework|sdk|api|cli|compiler|runtime|python|rust|typescript|javascript|"
    r"go|golang|kubernetes|docker|cloud|saas|serverless|database|postgres|sqlite|"
    r"langchain|llamaindex|vllm|ollama|pytorch|tensorflow|jax|transformers|"
    r"benchmark|eval|evals|alignment|prompt|reasoning|multimodal|diffusion|"
    r"software|developer|developers|devops|startup|funding|series [a-d]|acquisition|"
    r"cybersecurity|vulnerability|zero-?day|patch|encryption|linux|browser|app"
    r")\b"
    r"|(大模型|人工智能|智能体|开源|框架|模型|微调|推理|算力软件|提示词|编程|"
    r"软件|开发者|开发工具|代码|编译器|数据库|云原生|容器|网络安全|漏洞|融资|"
    r"估值|收购|创业|应用|多模态|语音模型|视频生成|图像生成|插件|工作流|"
    r"深度学习|机器学习|神经网络|千问|豆包|文心|混元|智谱|月之暗面)",
    flags=re.I,
)

_TECH_HARDWARE_RE = re.compile(
    r"\b("
    r"chip|chips|chipset|gpu|gpus|cpu|cpus|npu|tpu|asic|wafer|foundry|tsmc|asml|"
    r"lithography|semiconductor|dram|hbm|ssd|nvme|ram|memory module|"
    r"iphone|ipad|macbook|imac|pixel \d|galaxy s\d|oneplus|xiaomi|huawei mate|"
    r"smartphone|smartphones|phone|phones|handset|foldable|tablet|tablets|"
    r"laptop|laptops|desktop|pc|pcs|motherboard|rtx|radeon|geforce|ryzen|core ultra|"
    r"snapdragon|dimensity|apple silicon|m[345] (?:pro|max|ultra)|"
    r"robot|robots|humanoid|drone|drones|quadcopter|lidar|sensor|actuator|"
    r"headset|vr|ar|smart glasses|wearable|smartwatch|earbuds|airpods|headphones|"
    r"camera|lens|monitor|oled|display|tv|speaker|console|ps5|xbox|switch 2|"
    r"battery|ev|electric vehicle|charging|router|modem|antenna|motherboard"
    r")\b"
    r"|(芯片|显卡|处理器|晶圆|光刻机|半导体|内存|硬盘|固态|主板|散热|"
    r"手机|智能手机|折叠屏|平板|笔记本|电脑|台式机|主机|显示器|电视|音箱|"
    r"耳机|手表|手环|眼镜|头显|相机|镜头|电池|充电|汽车|电动车|智驾硬件|"
    r"机器人硬件|人形机器人|无人机|传感器|家电|消费电子|外设|键盘|鼠标|路由器)",
    flags=re.I,
)


def classify_tech_item(item: dict[str, Any]) -> tuple[str, int]:
    """区分 AI/软件 vs 硬件 vs 通用科技，返回 (tag, score)。"""
    title = item.get("title", "")
    summary = item.get("summary", "")
    source = item.get("source", "")
    ai_title = len(_TECH_AI_SW_RE.findall(title))
    ai_body = len(_TECH_AI_SW_RE.findall(f"{summary} {source}"))
    hw_title = len(_TECH_HARDWARE_RE.findall(title))
    hw_body = len(_TECH_HARDWARE_RE.findall(summary))

    ai_score = ai_title * 2 + ai_body
    hw_score = hw_title * 2 + hw_body

    # 明确偏向 AI/软件：同分或 AI/软件命中即归为 ai_sw
    if ai_score > 0 and ai_score >= hw_score:
        return "ai_sw", ai_score
    if hw_score > 0:
        return "hardware", hw_score
    return "general", 0


def pick_balanced(
    candidates: list[dict[str, Any]],
    target: int,
    seen_fps: set[str],
    seen_urls: set[str],
    max_per_source: int = 5,
    prefer_rich: bool = False,
    tech_mode: bool = False,
    hw_cap: int | None = None,
    hw_used_ref: list[int] | None = None,
    seen_titles: list[str] | None = None,
) -> list[dict[str, Any]]:
    if tech_mode:
        for item in candidates:
            if "tech_tag" not in item:
                tag, score = classify_tech_item(item)
                item["tech_tag"] = tag
                item["tech_score"] = score

        def _tech_priority(x: dict[str, Any]) -> tuple[int, ...]:
            tag = x.get("tech_tag", "general")
            tag_rank = 2 if tag == "ai_sw" else (1 if tag == "general" else 0)
            score = int(x.get("tech_score", 0)) if tag == "ai_sw" else 0
            free_rank = 0 if x.get("paywalled") else 1
            if prefer_rich:
                return (free_rank, tag_rank, 1 if x["img"] else 0, 1 if len(x["summary"]) >= 45 else 0, min(score, 6), x["ts"])
            return (free_rank, tag_rank, min(score, 6), x["ts"])

        sorted_items = sorted(candidates, key=_tech_priority, reverse=True)
    elif prefer_rich:
        sorted_items = sorted(
            candidates,
            key=lambda x: (0 if x.get("paywalled") else 1, 1 if x["img"] else 0, 1 if len(x["summary"]) >= 45 else 0, x["ts"]),
            reverse=True,
        )
    else:
        sorted_items = sorted(candidates, key=lambda x: (0 if x.get("paywalled") else 1, x["ts"]), reverse=True)

    selected: list[dict[str, Any]] = []
    per_source: dict[str, int] = {}

    def _can_take_hw(item: dict[str, Any]) -> bool:
        if not tech_mode or hw_cap is None or hw_used_ref is None:
            return True
        if item.get("tech_tag") != "hardware":
            return True
        return hw_used_ref[0] < hw_cap

    def _is_dup_event(item: dict[str, Any]) -> bool:
        if seen_titles is None:
            return False
        return _is_similar_to_any(item["title"], seen_titles)

    def _mark_taken(item: dict[str, Any]) -> None:
        selected.append(item)
        seen_fps.add(item["fp"])
        seen_urls.add(item["url"])
        if seen_titles is not None:
            seen_titles.append(item["title"])
        per_source[item["source"]] = per_source.get(item["source"], 0) + 1
        if tech_mode and hw_used_ref is not None and item.get("tech_tag") == "hardware":
            hw_used_ref[0] += 1

    # 第一轮：同时满足来源限额、事件去重与硬件上限
    for item in sorted_items:
        if len(selected) >= target:
            break
        if item["fp"] in seen_fps or item["url"] in seen_urls:
            continue
        if _is_dup_event(item):
            continue
        if per_source.get(item["source"], 0) >= max_per_source:
            continue
        if not _can_take_hw(item):
            continue
        _mark_taken(item)

    # 第二轮：放宽来源限额，仍严守事件去重与硬件 <= 20% 上限
    if len(selected) < target:
        for item in sorted_items:
            if len(selected) >= target:
                break
            if item["fp"] in seen_fps or item["url"] in seen_urls:
                continue
            if _is_dup_event(item):
                continue
            if not _can_take_hw(item):
                continue
            _mark_taken(item)

    # 兜底第三轮：若候选实在不足，才允许硬件补足（仍尽量跳过明显重复事件）
    if len(selected) < target:
        for item in sorted_items:
            if len(selected) >= target:
                break
            if item["fp"] in seen_fps or item["url"] in seen_urls:
                continue
            if _is_dup_event(item):
                continue
            _mark_taken(item)

    return selected


def collect_news(history_entries: dict[str, str]) -> list[dict[str, Any]]:
    # 仅将高质量历史记录（免费有正文或旧格式）加入拦截集合；付费墙/无正文记录允许免费新源替换
    seen_fps: set[str] = set()
    for _fp, _raw in history_entries.items():
        _rec = _normalize_history_entry(_raw)
        if _rec is None:
            continue
        if _rec.get("legacy") or (not _rec["is_paywalled"] and _rec["has_full_text"]):
            seen_fps.add(_fp)
    seen_urls: set[str] = set()
    sections_result: list[dict[str, Any]] = []
    cross_ai_tech_titles: list[str] = []

    # 一次性并发抓取所有 feed
    tasks: list[tuple[str, str, str, str]] = []
    for sec in SECTIONS_CONFIG:
        for name, url in sec["intl_feeds"]:
            tasks.append((sec["key"], name, url, "intl"))
        for name, url in sec["domestic_feeds"]:
            tasks.append((sec["key"], name, url, "domestic"))

    pools: dict[str, dict[str, list[dict[str, Any]]]] = {
        sec["key"]: {"intl": [], "domestic": []} for sec in SECTIONS_CONFIG
    }

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_FEED_WORKERS) as executor:
        future_map = {
            executor.submit(fetch_feed, name, url, region): (sec_key, region)
            for sec_key, name, url, region in tasks
        }
        for fut in concurrent.futures.as_completed(future_map):
            sec_key, region = future_map[fut]
            try:
                pools[sec_key][region].extend(fut.result())
            except Exception as exc:
                print(f"[WARN] 汇总异常 [{sec_key}]: {exc}", file=sys.stderr)

    now_dt = now_shanghai()
    now_ts = now_dt.timestamp()
    for sec_key in list(pools.keys()):
        for region in ("intl", "domestic"):
            before_n = len(pools[sec_key][region])
            filtered, fstats = filter_fresh_items(pools[sec_key][region], now_ts, now_dt, min_keep=MIN_FRESH_ITEMS)
            pools[sec_key][region] = filtered
            if before_n:
                print(
                    f"[INFO] 时效门禁 [{sec_key}/{region}]: {before_n} -> {len(filtered)} 条 "
                    f"(无日期 {fstats['dropped_no_ts']} / 过期>36h {fstats['dropped_old']} / 标题旧日 {fstats['dropped_stale_title']} / 放宽36h={fstats['used_fallback_36h']})"
                )

    for sec in SECTIONS_CONFIG:
        intl_pool = pools[sec["key"]]["intl"]
        dom_pool = pools[sec["key"]]["domestic"]
        total_target = sec["intl_target"] + sec["domestic_target"]

        is_ai = sec["key"] == "ai_focus"
        is_tech = sec["key"] == "tech_info"
        if is_ai:
            # 将 tech_info 池中强相关的 AI 条目也共享到 AI 焦点候选池（取用后会通过全局去重避免重复出现在科技资讯）
            tech_intl_ai = [x for x in pools["tech_info"]["intl"] if classify_tech_item(x)[0] == "ai_sw"]
            tech_dom_ai = [x for x in pools["tech_info"]["domestic"] if classify_tech_item(x)[0] == "ai_sw"]
            intl_pool = intl_pool + tech_intl_ai
            dom_pool = dom_pool + tech_dom_ai
            for x in intl_pool + dom_pool:
                tag, score = classify_tech_item(x)
                x["tech_tag"] = tag
                x["tech_score"] = score
        elif is_tech:
            # 科技资讯优先非 AI 焦点条目（软件工程/开发工具/云与安全/大厂动态），避免与 AI 焦点撞题
            for x in intl_pool + dom_pool:
                if "tech_tag" not in x:
                    tag, score = classify_tech_item(x)
                    x["tech_tag"] = tag
                    x["tech_score"] = score
            non_ai_intl = [x for x in intl_pool if x.get("tech_tag") != "ai_sw"]
            non_ai_dom = [x for x in dom_pool if x.get("tech_tag") != "ai_sw"]
            if len(non_ai_intl) >= 24:
                intl_pool = non_ai_intl
            dom_pool = []
        hw_top_ref = [0]
        hw_top_cap = TECH_HW_MAX_TOP10 if is_tech else None
        sec_seen_titles = cross_ai_tech_titles if (is_ai or is_tech) else []

        # 为 TOP 10 优先挑带图且正文充实的条目（维持 8:2 比例：8 外 + 2 内；科技板块 AI/软件优先、硬件 <= 2；同刊事件去重）
        top_intl = pick_balanced(
            intl_pool, 10, seen_fps, seen_urls,
            max_per_source=3, prefer_rich=True,
            tech_mode=is_tech, hw_cap=hw_top_cap, hw_used_ref=hw_top_ref,
            seen_titles=sec_seen_titles,
        )
        top_dom = pick_balanced(
            dom_pool, 0, seen_fps, seen_urls,
            max_per_source=2, prefer_rich=True,
            tech_mode=is_tech, hw_cap=hw_top_cap, hw_used_ref=hw_top_ref,
            seen_titles=sec_seen_titles,
        )
        top_items = top_intl + top_dom

        if len(top_items) < DETAIL_LIMIT:
            extra_top = pick_balanced(
                intl_pool + dom_pool,
                DETAIL_LIMIT - len(top_items),
                seen_fps,
                seen_urls,
                max_per_source=4,
                prefer_rich=True,
                tech_mode=is_tech,
                hw_cap=hw_top_cap,
                hw_used_ref=hw_top_ref,
                seen_titles=sec_seen_titles,
            )
            top_items.extend(extra_top)

        # 剩余 20 条（11–30）：科技板块 AI/软件优先、总硬件 <= 6（20%），且不与 Top 10 重复同一事件
        hw_total_ref = [hw_top_ref[0]]
        hw_total_cap = TECH_HW_MAX_TOTAL if is_tech else None
        rem_intl_target = max(0, sec["intl_target"] - sum(1 for x in top_items if x["region"] == "intl"))
        rem_dom_target = max(0, sec["domestic_target"] - sum(1 for x in top_items if x["region"] == "domestic"))
        rest_intl = pick_balanced(
            intl_pool, rem_intl_target, seen_fps, seen_urls,
            max_per_source=5, tech_mode=is_tech, hw_cap=hw_total_cap, hw_used_ref=hw_total_ref,
            seen_titles=sec_seen_titles,
        )
        rest_dom = pick_balanced(
            dom_pool, rem_dom_target, seen_fps, seen_urls,
            max_per_source=5, tech_mode=is_tech, hw_cap=hw_total_cap, hw_used_ref=hw_total_ref,
            seen_titles=sec_seen_titles,
        )
        rest_items = rest_intl + rest_dom

        combined = top_items + rest_items
        if len(combined) < total_target:
            shortage = total_target - len(combined)
            extra = pick_balanced(
                intl_pool + dom_pool, shortage, seen_fps, seen_urls,
                max_per_source=10, tech_mode=is_tech, hw_cap=hw_total_cap, hw_used_ref=hw_total_ref,
                seen_titles=sec_seen_titles,
            )
            combined.extend(extra)

        # TOP 10 内部按“AI/软件优先级+有图+国际+时间”微调排序，11–30 保持 AI/软件优先与新鲜度
        detail_items = combined[:DETAIL_LIMIT]
        if is_tech:
            detail_items.sort(
                key=lambda x: (
                    0 if x.get("paywalled") else 1,
                    2 if x.get("tech_tag") == "ai_sw" else (1 if x.get("tech_tag") == "general" else 0),
                    1 if x["img"] else 0,
                    1 if x["region"] == "intl" else 0,
                    x["ts"],
                ),
                reverse=True,
            )
            quick_items = combined[DETAIL_LIMIT:total_target]
            quick_items.sort(
                key=lambda x: (
                    0 if x.get("tech_tag") == "ai_sw" else (1 if x.get("tech_tag") == "general" else 2),
                    0 if x["region"] == "intl" else 1,
                    -x["ts"],
                )
            )
        else:
            detail_items.sort(key=lambda x: (0 if x.get("paywalled") else 1, 1 if x["img"] else 0, 1 if x["region"] == "intl" else 0, x["ts"]), reverse=True)
            quick_items = combined[DETAIL_LIMIT:total_target]
            quick_items.sort(key=lambda x: (0 if x["region"] == "intl" else 1, -x["ts"]))

        final_items = detail_items + quick_items
        sections_result.append(
            {
                "key": sec["key"],
                "title": sec["title"],
                "accent": sec["accent"],
                "accent_bg": sec["accent_bg"],
                "title_color": sec["title_color"],
                "meta_color": sec["meta_color"],
                "items": final_items,
            }
        )

    for sec in sections_result:
        sec["items"] = [it for it in sec["items"] if not should_skip_by_history(it, history_entries)]
    return sections_result


# -------------------- 全中文翻译（免 API Key + 可选 LLM 升级） --------------------


_TRANS_CACHE: dict[str, str] = {}
_TRANS_STATS: dict[str, int] = {"gtx": 0, "clients5": 0, "google_m": 0, "mymemory": 0, "cache": 0, "skipped_zh": 0, "failed": 0}
_TRANS_FAILS: dict[str, int] = {"gtx": 0, "clients5": 0, "google_m": 0, "mymemory": 0}
_TRANS_DEAD: dict[str, float] = {"gtx": 0.0, "clients5": 0.0, "google_m": 0.0, "mymemory": 0.0}
_GM_RE = re.compile(r'class="result-container"[^>]*>(.*?)</div', flags=re.S | re.I)

def _prov_ok(n: str) -> bool: return time.time() >= _TRANS_DEAD.get(n, 0.0)
def _mark_ok(n: str) -> None: _TRANS_FAILS[n] = 0; _TRANS_DEAD[n] = 0.0
def _mark_fail(n: str, code: int = 0) -> None:
    _TRANS_FAILS[n] = _TRANS_FAILS.get(n, 0) + 1
    if code in (429, 403):
        _TRANS_DEAD[n] = time.time() + 120.0
        print(f"[WARN] 翻译源 [{n}] 限流/封禁 HTTP {code}，熔断 120s")
    elif _TRANS_FAILS[n] >= 3:
        _TRANS_DEAD[n] = time.time() + 90.0
        print(f"[WARN] 翻译源 [{n}] 连续失败 {_TRANS_FAILS[n]} 次，熔断 90s")

def _call_gtx(text: str, s: requests.Session, timeout: int = 8) -> str:
    if not _prov_ok("gtx"): return ""
    for att in range(2):
        try:
            r = s.get("https://translate.googleapis.com/translate_a/single", params={"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text}, timeout=timeout)
            if r.status_code == 200:
                d = r.json()
                if isinstance(d, list) and d and isinstance(d[0], list):
                    v = "".join(pt[0] for pt in d[0] if pt and pt[0]).strip()
                    if v: _mark_ok("gtx"); return v
            if r.status_code in (429, 403): _mark_fail("gtx", r.status_code); return ""
            if r.status_code >= 500 and att == 0: time.sleep(0.4); continue
            _mark_fail("gtx", r.status_code); return ""
        except Exception:
            if att == 0: time.sleep(0.3); continue
            _mark_fail("gtx", 0); return ""
    return ""

def _call_clients5(text: str, s: requests.Session, timeout: int = 8) -> str:
    if not _prov_ok("clients5"): return ""
    try:
        r = s.post("https://clients5.google.com/translate_a/t", params={"client": "dict-chrome-ex", "sl": "auto", "tl": "zh-CN"}, data={"q": text}, timeout=timeout)
        if r.status_code == 200:
            d = r.json()
            if isinstance(d, list) and d:
                f = d[0]
                v = f.strip() if isinstance(f, str) else (str(f[0]).strip() if isinstance(f, list) and f else "")
                if v: _mark_ok("clients5"); return v
        _mark_fail("clients5", r.status_code)
    except Exception:
        _mark_fail("clients5", 0)
    return ""

def _call_google_m(text: str, s: requests.Session, timeout: int = 8) -> str:
    if not _prov_ok("google_m"): return ""
    try:
        r = s.get("https://translate.google.com/m", params={"sl": "auto", "tl": "zh-CN", "q": text[:1800]}, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36"}, timeout=timeout)
        if r.status_code == 200:
            m = _GM_RE.search(r.text)
            if m:
                v = html.unescape(m.group(1)).strip()
                if v: _mark_ok("google_m"); return v
        _mark_fail("google_m", r.status_code)
    except Exception:
        _mark_fail("google_m", 0)
    return ""

def _call_mymemory(text: str, s: requests.Session, timeout: int = 8) -> str:
    if not _prov_ok("mymemory"): return ""
    try:
        r = s.get("https://api.mymemory.translated.net/get", params={"q": text[:450], "langpair": "en|zh-CN"}, timeout=timeout)
        if r.status_code == 200:
            v = (r.json().get("responseData", {}).get("translatedText") or "").strip()
            if v and "MYMEMORY WARNING" not in v.upper(): _mark_ok("mymemory"); return v
            _mark_fail("mymemory", 429); return ""
        _mark_fail("mymemory", r.status_code)
    except Exception:
        _mark_fail("mymemory", 0)
    return ""

def _valid_zh(src_t: str, dst_t: str) -> bool:
    if not dst_t: return False
    return is_mostly_chinese(dst_t) or (dst_t.strip() != src_t.strip() and bool(re.search(r"[\u4e00-\u9fff]", dst_t)))

def gtx_translate_single(text: str, session: requests.Session) -> str:
    if not text or is_mostly_chinese(text):
        _TRANS_STATS["skipped_zh"] += 1; return text
    if text in _TRANS_CACHE:
        _TRANS_STATS["cache"] += 1; return _TRANS_CACHE[text]
    for name, fn in (("gtx", _call_gtx), ("clients5", _call_clients5), ("google_m", _call_google_m), ("mymemory", _call_mymemory)):
        v = fn(text, session, timeout=8)
        if _valid_zh(text, v):
            _TRANS_CACHE[text] = v; _TRANS_STATS[name] += 1; return v
    _TRANS_STATS["failed"] += 1
    return text

def gtx_translate_batch(texts: list[str], session: requests.Session) -> list[str]:
    if not texts: return []
    res = list(texts); need = []
    for i, t in enumerate(texts):
        if not t or is_mostly_chinese(t): _TRANS_STATS["skipped_zh"] += 1
        elif t in _TRANS_CACHE: res[i] = _TRANS_CACHE[t]; _TRANS_STATS["cache"] += 1
        else: need.append(i)
    if not need: return res
    sep = "\n[[[SEP]]]\n"
    for st in range(0, len(need), 8):
        idxs = need[st:st+8]
        joined = sep.join(texts[i] for i in idxs)
        ok = False
        if len(joined) <= 2800:
            for name, fn in (("gtx", _call_gtx), ("clients5", _call_clients5), ("google_m", _call_google_m)):
                if not _prov_ok(name): continue
                full = fn(joined, session, timeout=12)
                if not full: continue
                parts = re.split(r"\s*\[\[\[SEP\]\]\]\s*", full)
                if len(parts) == len(idxs) and all(x.strip() for x in parts):
                    hits = sum(1 for i, x in zip(idxs, parts) if _valid_zh(texts[i], x.strip()))
                    if hits >= max(1, len(idxs) // 2):
                        for i, z in zip(idxs, parts):
                            val = z.strip()
                            if _valid_zh(texts[i], val): res[i] = val; _TRANS_CACHE[texts[i]] = val; _TRANS_STATS[name] += 1
                            else: res[i] = gtx_translate_single(texts[i], session)
                        ok = True; break
        if not ok:
            for i in idxs: res[i] = gtx_translate_single(texts[i], session)
        time.sleep(0.12)
    return res

def log_translation_stats(sections: list[dict[str, Any]]) -> None:
    tot = sum(len(sc.get("items", [])) for sc in sections)
    zh = sum(1 for sc in sections for it in sc.get("items", []) if re.search(r"[\u4e00-\u9fff]", it.get("title", "")))
    pct = (zh / tot * 100.0) if tot else 0.0
    print(f"[INFO] 翻译源统计: gtx={_TRANS_STATS['gtx']} / clients5={_TRANS_STATS['clients5']} / google_m={_TRANS_STATS['google_m']} / mymemory={_TRANS_STATS['mymemory']} / 缓存={_TRANS_STATS['cache']} / 跳过中文={_TRANS_STATS['skipped_zh']} / 失败={_TRANS_STATS['failed']}")
    print(f"[INFO] 最终标题中文率: {zh}/{tot} ({pct:.1f}%)")

def translate_with_llm(sections: list[dict[str, Any]]) -> bool:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return False

    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()

    try:
        for sec in sections:
            items = sec["items"]
            if not items:
                continue

            # TOP 1–10：标题 + 2–4 句完整中文正文
            detail = items[:DETAIL_LIMIT]
            payload_detail = [
                {"id": i, "title": it["title"], "summary": it["summary"]}
                for i, it in enumerate(detail)
            ]
            prompt_detail = (
                "你是专业中文新闻编辑。请把以下新闻整理成自然流畅的简体中文：\n"
                "1. title_zh：简洁有热搜感的新闻中文标题（18–32字）；\n"
                "2. summary_zh：普通新闻 55–85 字精炼中文摘要；若为 GitHub 开源项目请用工程师视角提炼痛点、核心亮点、技术栈与适用场景（100–130字）；\n"
                "3. 严格返回 JSON 对象：{\"items\": [{\"id\": 0, \"title_zh\": \"...\", \"summary_zh\": \"...\"}]}。\n\n"
                f"{json.dumps(payload_detail, ensure_ascii=False)}"
            )
            r = requests.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt_detail}],
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                },
                timeout=60,
            )
            r.raise_for_status()
            parsed = json.loads(r.json()["choices"][0]["message"]["content"])
            for obj in parsed.get("items", []):
                i = int(obj["id"])
                if 0 <= i < len(detail):
                    if obj.get("title_zh"):
                        detail[i]["title"] = str(obj["title_zh"]).strip()
                    if obj.get("summary_zh"):
                        detail[i]["summary"] = clean_and_trim_summary(str(obj["summary_zh"]), max_len=85)

            # 11–30：只翻译标题
            quick = items[DETAIL_LIMIT:]
            if quick:
                payload_q = [{"id": i, "title": it["title"]} for i, it in enumerate(quick)]
                prompt_q = (
                    "将以下新闻标题翻译或精炼为自然简体中文（每条14–28字）。"
                    "严格返回 JSON 对象：{\"items\": [{\"id\": 0, \"title_zh\": \"...\"}]}。\n\n"
                    f"{json.dumps(payload_q, ensure_ascii=False)}"
                )
                rq = requests.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt_q}],
                        "temperature": 0.2,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=60,
                )
                rq.raise_for_status()
                parsed_q = json.loads(rq.json()["choices"][0]["message"]["content"])
                for obj in parsed_q.get("items", []):
                    i = int(obj["id"])
                    if 0 <= i < len(quick) and obj.get("title_zh"):
                        quick[i]["title"] = str(obj["title_zh"]).strip()

        print(f"[INFO] 已使用 LLM ({model}) 完成全中文润色翻译与摘要。")
        return True
    except Exception as exc:
        print(f"[WARN] LLM 翻译失败，自动回退至免费翻译接口: {exc}", file=sys.stderr)
        return False


def localize_to_chinese(sections: list[dict[str, Any]]) -> str:
    """确保所有标题和 TOP 1–10 正文均为中文。返回模式标识字符串。"""
    if translate_with_llm(sections):
        return "AI 精编中文"

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    # 只收集：所有条目的标题 + TOP 1–10 的正文
    title_refs: list[tuple[dict[str, Any], str]] = []
    summary_refs: list[tuple[dict[str, Any], str]] = []

    for sec in sections:
        for idx, item in enumerate(sec["items"]):
            title_refs.append((item, item["title"]))
            if idx < DETAIL_LIMIT and item["summary"]:
                summary_refs.append((item, item["summary"]))

    translated_titles = gtx_translate_batch([t for _, t in title_refs], session)
    for (item, _), zh in zip(title_refs, translated_titles):
        item["title"] = zh

    translated_summaries = gtx_translate_batch([s for _, s in summary_refs], session)
    for (item, _), zh in zip(summary_refs, translated_summaries):
        item["summary"] = clean_and_trim_summary(zh, max_len=85)

    # 兜底：若 TOP 1–10 正文为空，给简短可读中文提示
    for sec in sections:
        for item in sec["items"][:DETAIL_LIMIT]:
            if not item["summary"]:
                item["summary"] = clean_and_trim_summary(item.get("summary", ""), max_len=85)

    print(f"[INFO] 免费翻译完成：标题 {len(title_refs)} 条，详情正文 {len(summary_refs)} 条。")
    log_translation_stats(sections)
    return "全中文直读"


# -------------------- 微博热搜紧凑风 HTML 渲染 --------------------


def _heat_badge(rank: int) -> str:
    if rank == 1:
        return '<span style="display:inline-block;padding:0 4px;margin-left:4px;background-color:#E6162D;color:#FFFFFF;border-radius:3px;font-size:10px;font-weight:700;line-height:15px;vertical-align:1px;">爆</span>'
    if rank in (2, 3, 4):
        return '<span style="display:inline-block;padding:0 4px;margin-left:4px;background-color:#FF5500;color:#FFFFFF;border-radius:3px;font-size:10px;font-weight:700;line-height:15px;vertical-align:1px;">热</span>'
    if rank in (5, 6):
        return '<span style="display:inline-block;padding:0 4px;margin-left:4px;background-color:#2563EB;color:#FFFFFF;border-radius:3px;font-size:10px;font-weight:700;line-height:15px;vertical-align:1px;">新</span>'
    return ""


def _rank_color(rank: int) -> str:
    if rank == 1:
        return "#E6162D"
    if rank == 2:
        return "#FF5500"
    if rank == 3:
        return "#FF8800"
    return "#9CA3AF"


def dedup_sections_post_translation(sections: list[dict[str, Any]]) -> int:
    """质量优先同刊事件去重（支持跨栏）：同一事件命中时保留非付费墙/正文更完整/有图版本。"""
    removed = 0
    kept_refs: list[tuple[int, int, dict[str, Any]]] = []
    out_lists: list[list[dict[str, Any]]] = [[] for _ in sections]

    for s_idx, sec in enumerate(sections):
        for item in sec["items"]:
            title = (item.get("title") or "").strip()
            dup_idx = -1
            if title:
                for k_i, (_, _, existing) in enumerate(kept_refs):
                    ex_title = (existing.get("title") or "").strip()
                    if ex_title and titles_are_similar(title, ex_title):
                        dup_idx = k_i
                        break
            if dup_idx == -1:
                slot = len(out_lists[s_idx])
                out_lists[s_idx].append(item)
                kept_refs.append((s_idx, slot, item))
            else:
                ex_s, ex_slot, existing = kept_refs[dup_idx]
                if item_quality_score(item) > item_quality_score(existing):
                    out_lists[ex_s][ex_slot] = item
                    kept_refs[dup_idx] = (ex_s, ex_slot, item)
                removed += 1

    for s_idx, sec in enumerate(sections):
        sec["items"] = out_lists[s_idx]
    return removed


def _prevent_auto_link(text: str) -> str:
    """在日期/时间数字与年/月/日/分隔符间插入零宽非连接符（&#8204;），防止 QQ 邮箱自动识别为蓝色超链接。"""
    zwnj = "\u200c"
    out = text
    for sep in ("年", "月", "日", "-", "/", ":"):
        out = out.replace(sep, f"{zwnj}{sep}{zwnj}")
    return re.sub(r"(?<=\d)(?=\d)", zwnj, out)


def render_html(
    sections: list[dict[str, Any]],
    edition: dict[str, str],
    mode_label: str,
) -> str:
    all_items = [item for sec in sections for item in sec["items"]]
    total_count = len(all_items)
    intl_count = sum(1 for x in all_items if x["region"] == "intl")
    dom_count = total_count - intl_count
    intl_pct = round((intl_count / total_count) * 100) if total_count else 80
    dom_pct = 100 - intl_pct if total_count else 20

    cat_page_map = {"ai_focus": "index.html", "ai_systems_course": "course.html", "github_os": "github.html", "huggingface": "huggingface.html", "tech_info": "tech.html"}
    nav_pills = " &nbsp; ".join(
        f'<a href="{html.escape(PAGES_BASE_URL, quote=True)}/{cat_page_map.get(sec["key"], "index.html")}" target="_blank" style="text-decoration:none;color:{sec["title_color"]};"><span style="color:{sec["accent"]};">&#9679;</span> {html.escape(sec["title"])} ({len(sec["items"])})</a>'
        for sec in sections
    )

    safe_date = html.escape(_prevent_auto_link(f"{edition['date_str']} {edition['time_str']}"))
    safe_next = html.escape(_prevent_auto_link(edition["next_edition"]))

    section_blocks: list[str] = []
    for s_idx, sec in enumerate(sections):
        items = sec["items"]
        if not items:
            continue

        sec_dl = int(sec.get('detail_limit', DETAIL_LIMIT))
        detail_items = items[:sec_dl]
        quick_items = items[sec_dl:]
        top_border = "border-top:6px solid #F2F3F5;" if s_idx > 0 else ""

        rows: list[str] = []
        rows.append(
            f"""<tr><td style="padding:7px 12px;background-color:{sec['accent_bg']};border-left:4px solid {sec['accent']};{top_border}border-bottom:1px solid #E5E7EB;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;"><tr><td align="left" style="font-size:13.5px;font-weight:800;color:{sec['title_color']};">{html.escape(sec['title'])}</td><td align="right" style="font-size:10.5px;color:{sec['meta_color']};font-weight:600;white-space:nowrap;">{f"Day {items[0].get('course_day', 1):02d}/{items[0].get('course_total_days', 60)} · 含术语速查与目录" if sec["key"] == "ai_systems_course" else (f"共 {len(items)} 条 · 前{len(detail_items)}详解 · {sec_dl + 1}–{len(items)}折叠速览" if quick_items else f"共 {len(items)} 条")}</td></tr></table></td></tr>"""
        )

        # TOP 1–10 手机端上下两段排版
        for rank, item in enumerate(detail_items, start=1):
            is_intl = item["region"] == "intl"
            r_label = "外" if is_intl else "内"
            r_bg = "#EEF2FF" if is_intl else "#ECFDF5"
            r_color = "#3730A3" if is_intl else "#065F46"

            safe_title = html.escape(item["title"])
            safe_summary = html.escape(clean_and_trim_summary(item.get("summary", ""), max_len=85))
            safe_source = html.escape(item["source"])
            safe_url = html.escape(item.get("detail_url") or item["url"], quote=True)

            r_color_hex = _rank_color(rank)
            r_weight = "900" if rank <= 3 else "800"
            r_size = "15px" if rank <= 3 else "13.5px"
            heat = _heat_badge(rank)

            summary_html = (
                f'<div style="font-size:12.5px;line-height:1.5;color:#4B5563;margin:0 0 3px 0;">{safe_summary}</div>'
                if safe_summary
                else ""
            )
            meta_html = (
                f'<div style="font-size:11px;color:#9CA3AF;line-height:1.3;">'
                f'{safe_source} · <a href="{safe_url}" target="_blank" style="color:#2563EB;text-decoration:none;font-weight:600;">详情 &rarr;</a>'
                f'</div>'
            )

            extra_course_html = ""
            if sec["key"] == "ai_systems_course":
                c_recap = item.get("course_recap") or []
                if c_recap:
                    r_txt = "<br/>".join(html.escape(x) for x in c_recap)
                    extra_course_html += f'<div style="margin:5px 0;padding:6px 8px;background:#EFF6FF;border-left:3px solid #2563EB;border-radius:0 4px 4px 0;font-size:11.5px;line-height:1.45;color:#1E3A8A;"><strong>前两日要点回顾：</strong><br/>{r_txt}</div>'
                c_gloss = item.get("course_glossary") or []
                if c_gloss:
                    g_txt = " · ".join(html.escape(x) for x in c_gloss[:6])
                    extra_course_html += f'<div style="margin:4px 0 5px 0;font-size:11.5px;line-height:1.45;color:#0F766E;"><strong>前置术语速查：</strong>{g_txt}</div>'
            second_row = f'<div style="margin-top:4px;">{summary_html}{extra_course_html}{meta_html}</div>'

            rows.append(
                f"""<tr><td style="padding:9px 12px;border-bottom:1px solid #F0F2F5;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;"><div style="font-size:14px;line-height:1.4;font-weight:700;color:#111827;margin:0;"><span style="display:inline-block;min-width:18px;font-size:{r_size};font-weight:{r_weight};color:{r_color_hex};margin-right:3px;">{rank}</span><a href="{safe_url}" target="_blank" style="color:#111827;text-decoration:none;font-weight:700;">{safe_title}</a>{heat}<span style="display:inline-block;padding:0 4px;margin-left:3px;background-color:{r_bg};color:{r_color};border-radius:3px;font-size:10px;font-weight:600;line-height:15px;vertical-align:1px;">{r_label}</span>{f'<span style="display:inline-block;padding:0 5px;margin-left:3px;background-color:#F3F4F6;color:#374151;border-radius:3px;font-size:9.5px;font-weight:600;line-height:15px;vertical-align:1px;">{html.escape(item["meta_badge"])}</span>' if item.get("meta_badge") else ""}</div>{second_row}</td></tr>"""
            )

        # 11–30 默认收起的 <details> 超紧凑速览榜
        if quick_items:
            q_rows: list[str] = []
            for rank, item in enumerate(quick_items, start=sec_dl + 1):
                is_intl = item["region"] == "intl"
                r_label = "外" if is_intl else "内"
                r_color = "#3730A3" if is_intl else "#065F46"
                r_bg = "#EEF2FF" if is_intl else "#ECFDF5"
                safe_title = html.escape(item["title"])
                safe_source = html.escape(item["source"][:12])
                safe_url = html.escape(item.get("detail_url") or item["url"], quote=True)
                q_rows.append(
                    f"""<tr><td style="padding:4px 12px;border-bottom:1px solid #F3F4F6;font-size:12px;line-height:1.35;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;"><tr><td width="20" valign="middle" style="width:20px;font-size:11px;font-weight:700;color:#9CA3AF;">{rank}</td><td valign="middle" style="padding:0 6px 0 2px;font-size:12px;line-height:1.35;"><a href="{safe_url}" target="_blank" style="color:#1F2937;text-decoration:none;font-weight:600;">{safe_title}</a><span style="display:inline-block;padding:0 3px;margin-left:3px;background-color:{r_bg};color:{r_color};border-radius:2px;font-size:9.5px;font-weight:600;line-height:13px;">{r_label}</span></td><td width="72" align="right" valign="middle" style="width:72px;font-size:10px;color:#9CA3AF;white-space:nowrap;overflow:hidden;"><a href="{safe_url}" target="_blank" style="color:#6B7280;text-decoration:none;">{safe_source}</a></td></tr></table></td></tr>"""
                )
            rows.append(
                f"""<tr><td style="padding:0;background-color:#FAFAFA;border-bottom:1px solid #EEF0F3;"><details style="margin:0;padding:0;"><summary style="padding:6px 12px;font-size:11.5px;font-weight:700;color:#4B5563;background-color:#F9FAFB;cursor:pointer;list-style:none;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">&#9656; 展开速览（{sec_dl + 1}–{len(items)}）· 共 {len(quick_items)} 条</summary><table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;background-color:#FFFFFF;">{"".join(q_rows)}</table></details></td></tr>"""
            )

        section_blocks.append("".join(rows))

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"><meta name="format-detection" content="date=no,telephone=no,address=no,email=no"><title>{html.escape(edition['subject'])}</title><style>a[x-apple-data-detectors],.no-link a{{color:#52525B !important;text-decoration:none !important;pointer-events:none !important;}}</style></head>
<body style="margin:0;padding:0;background-color:#F2F3F5;-webkit-font-smoothing:antialiased;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;background-color:#F2F3F5;">
<tr><td align="center" style="padding:10px 8px 24px 8px;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;max-width:640px;border-collapse:collapse;background-color:#FFFFFF;border:1px solid #E5E7EB;border-top:4px solid #FF5500;border-radius:10px;overflow:hidden;">
<tr><td style="padding:12px 12px 10px 12px;background-color:#FFFFFF;border-bottom:1px solid #E5E7EB;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;">
<tr>
<td align="left" valign="middle"><span style="display:inline-block;padding:1px 6px;margin-right:6px;background-color:#FF5500;color:#FFFFFF;border-radius:3px;font-size:11px;font-weight:800;vertical-align:middle;">热榜</span><span style="font-size:17px;font-weight:800;color:#111827;vertical-align:middle;">每日新闻简报</span><span style="font-size:12px;color:#EA580C;font-weight:700;margin-left:5px;vertical-align:middle;">{html.escape(edition['slot'])}</span></td>
<td align="right" valign="middle" style="white-space:nowrap;"><span style="display:inline-block;padding:2px 6px;background-color:#F3F4F6;color:#374151;border-radius:4px;font-size:10px;font-weight:600;">{html.escape(mode_label)}</span><span style="display:inline-block;padding:2px 6px;margin-left:4px;background-color:#2563EB;color:#FFFFFF;border-radius:4px;font-size:10px;font-weight:700;">100%海外</span></td>
</tr>
</table>
<div style="margin:5px 0 0 0;font-size:11.5px;color:#52525B;line-height:1.4;"><span style="color:#52525B !important;text-decoration:none !important;pointer-events:none;">{safe_date}</span> 北京时间 · 共 {total_count} 条 · 100% 海外来源 · <a href="{html.escape(PAGES_BASE_URL, quote=True)}/" target="_blank" style="color:#EA580C;text-decoration:none;font-weight:600;">网页总览 &rarr;</a></div>
</td></tr>
<tr><td style="padding:7px 12px;background-color:#FFF7ED;border-bottom:1px solid #FFEDD5;font-size:11px;color:#9A3412;font-weight:600;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">{nav_pills}</td></tr>
{"".join(section_blocks)}
<tr><td style="padding:12px 12px;background-color:#FAFAFA;text-align:center;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">
<div style="font-size:12px;color:#374151;font-weight:600;margin:0 0 3px 0;">下期推送时间：{safe_next}（北京时间）</div>
<div style="font-size:10.5px;color:#9CA3AF;margin:0;">微博热搜分层直读版 · 手机端上下两段卡片 + 11–30折叠速览 · 双阶段同刊去重</div>
</td></tr>
</table>
</td></tr>
</table>
</body>
</html>"""


# -------------------- SMTP 发送 --------------------


def send_email(subject: str, html_body: str, qq_email: str, smtp_code: str, to_email: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header("每日热榜简报", "utf-8")), qq_email))
    msg["To"] = to_email

    plain_fallback = "请使用支持 HTML 的邮箱客户端查看本期每日热榜简报。"
    msg.attach(MIMEText(plain_fallback, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.qq.com", 465, timeout=25) as server:
        server.login(qq_email, smtp_code)
        server.sendmail(qq_email, [to_email], msg.as_string())


# -------------------- 主流程 --------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取五大专区（AI焦点/AI系统课程/GitHub开源/Hugging Face/科技资讯）并通过 QQ 邮箱发送微博热搜风 HTML 简报")
    parser.add_argument(
        "--include-daily-boards",
        action="store_true",
        help="强制包含 GitHub 开源与 Hugging Face 专区（默认仅早间版 07:00 包含）",
    )
    parser.add_argument("--skip-email", action="store_true", help="仅抓取并生成 GitHub Pages，跳过发送邮件")
    parser.add_argument("--defer-course", action="store_true", help="顺延 AI 系统课程当前天数，不推进 next_day")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅抓取、翻译并生成 preview.html，不发送邮件、不更新 sent_history.json",
    )
    args = parser.parse_args()

    now = now_shanghai()
    edition = get_edition_info(now)

    history_entries = prune_history(load_history(), now)
    print(f"[INFO] 当前北京时间: {now.strftime('%Y-%m-%d %H:%M:%S')} ({edition['slot']})")
    print(f"[INFO] 有效去重指纹数（近 {HISTORY_RETENTION_DAYS} 天）: {len(history_entries)}")

    sections = collect_news(history_entries)
    skip_email_flag = args.skip_email or os.getenv("SKIP_EMAIL", "").strip().lower() in ("1", "true", "yes")
    defer_course_flag = args.defer_course or os.getenv("DEFER_COURSE", "").strip().lower() in ("1", "true", "yes")
    course_sec, course_lesson = ai_systems_course.build_course_section(now, advance=(not skip_email_flag), defer=defer_course_flag)
    defer_tag = " [已顺延]" if defer_course_flag else ""
    print(f"[INFO] AI 系统课程: Day {course_lesson['day']:02d}/{ai_systems_course.TOTAL_DAYS} (Stage {course_lesson['stage']} · {course_lesson['stage_name']}) - {course_lesson['topic']}{defer_tag}")
    if sections and sections[0]["key"] == "ai_focus":
        sections = [sections[0], course_sec] + sections[1:]
    else:
        sections = [course_sec] + sections
    force_daily = args.include_daily_boards or os.getenv("FORCE_DAILY_BOARDS", "").strip().lower() in ("1", "true", "yes")
    include_daily = (edition["slot"] == "早间版") or force_daily
    if include_daily:
        gh_sec, gh_stats = dev_sources.fetch_github_section(history_entries, make_fingerprint, now, target=14, detail_limit=8)
        hf_sec, hf_stats = dev_sources.fetch_huggingface_section(history_entries, make_fingerprint, now, target=14, detail_limit=8)
        print(f"[INFO] GitHub 开源抓取: Trending {gh_stats['trending']} / SearchAPI {gh_stats['search_api']} / README {gh_stats['readme_ok']}，入刊 {len(gh_sec['items'])} 条")
        print(f"[INFO] Hugging Face 抓取: 论文 {hf_stats['papers']} / 模型 {hf_stats['models']} / Space {hf_stats['spaces']}，入刊 {len(hf_sec['items'])} 条")
        if len(sections) >= 2 and sections[0]["key"] == "ai_focus" and sections[1]["key"] == "ai_systems_course":
            sections = [sections[0], sections[1], gh_sec, hf_sec] + sections[2:]
        elif sections and sections[0]["key"] == "ai_focus":
            sections = [sections[0], gh_sec, hf_sec] + sections[1:]
        else:
            sections = [gh_sec, hf_sec] + sections
    else:
        edition["subject"] = f"【热榜简报 · {edition['slot']}】{now.strftime('%m/%d')} AI·系统课·科技"
        print(f"[INFO] 当前为{edition['slot']}（非早间版），跳过 GitHub 开源与 Hugging Face 专区。")
    all_items = [item for sec in sections for item in sec["items"]]
    pre_dedup_total = len(all_items)

    for sec in sections:
        it_cnt = len(sec["items"])
        in_cnt = sum(1 for x in sec["items"] if x["region"] == "intl")
        dm_cnt = it_cnt - in_cnt
        img_cnt = sum(1 for x in sec["items"][:DETAIL_LIMIT] if x["img"])
        extra_info = ""
        if sec["key"] in ("ai_focus", "tech_info"):
            ai_cnt = sum(1 for x in sec["items"] if x.get("tech_tag") == "ai_sw")
            hw_cnt = sum(1 for x in sec["items"] if x.get("tech_tag") == "hardware")
            gen_cnt = it_cnt - ai_cnt - hw_cnt
            hw_top_cnt = sum(1 for x in sec["items"][:DETAIL_LIMIT] if x.get("tech_tag") == "hardware")
            extra_info = f"，AI {ai_cnt} / 通用软件 {gen_cnt} / 硬件 {hw_cnt}（Top10 硬件 {hw_top_cnt}）"
        print(f"[INFO] 板块 [{sec['title']}]: {it_cnt} 条（外 {in_cnt} / 内 {dm_cnt}，Top10 有图 {img_cnt} 条{extra_info}）")

    if not all_items:
        print("[WARN] 本期未抓取到新条目（可能网络异常或全部已去重），跳过发送。", file=sys.stderr)
        return 0

    mode_label = localize_to_chinese(sections)
    post_removed = dedup_sections_post_translation(sections)
    print(f"[INFO] 翻译后第二阶段同刊去重移除: {post_removed} 条")
    all_items = [item for sec in sections for item in sec["items"]]
    print(f"[INFO] 最终入刊合计: {len(all_items)} 条（翻译前 {pre_dedup_total} 条，译后去重 {post_removed} 条）")
    for sec in sections:
        pw_top = sum(1 for x in sec["items"][:DETAIL_LIMIT] if x.get("paywalled"))
        pw_rest = sum(1 for x in sec["items"][DETAIL_LIMIT:] if x.get("paywalled"))
        print(f"[INFO] 付费墙统计 [{sec['title']}]: Top10 付费墙 {pw_top} 条 / 11-30 付费墙 {pw_rest} 条")

    body_stats = pages_builder.fetch_all_article_bodies(
        sections, detail_limit=DETAIL_LIMIT, max_workers=ARTICLE_FETCH_WORKERS
    )
    print(f"[INFO] 正文抓取统计: 完整抓取 {body_stats['fetched_full']} 条 / RSS兜底 {body_stats['fallback_rss']} 条 / 付费墙或受限 {body_stats['paywalled_or_blocked']} 条")
    post_body_removed = dedup_sections_post_translation(sections)
    if post_body_removed:
        print(f"[INFO] 正文抓取后质量优先去重替换/移除: {post_body_removed} 条")
    trans_paras = pages_builder.translate_article_bodies(
        sections, gtx_translate_batch, is_mostly_chinese, detail_limit=DETAIL_LIMIT
    )
    print(f"[INFO] 中文详情页正文翻译段落数: {trans_paras}")
    written_pages, pruned_dirs = pages_builder.build_pages_site(
        sections, edition, now, PAGES_DIR, PAGES_BASE_URL,
        PAGES_RETENTION_DAYS, _prevent_auto_link, clean_and_trim_summary,
    )
    print(f"[INFO] 已生成 GitHub Pages 中文详情页: {written_pages} 篇（清理超期目录 {pruned_dirs} 个）")
    html_body = render_html(sections, edition, mode_label)
    print(f"[INFO] 渲染完成，HTML 大小: {len(html_body.encode('utf-8')) / 1024:.1f} KB")

    if args.skip_email or os.getenv("SKIP_EMAIL", "").strip().lower() in ("1", "true", "yes"):
        print("[INFO] SKIP_EMAIL 已开启，仅完成抓取与 GitHub Pages 生成，跳过发送邮件。")
        return 0

    if args.dry_run:
        preview_path = BASE_DIR / "preview.html"
        preview_path.write_text(html_body, encoding="utf-8")
        print(f"[INFO] dry-run 完成，已生成预览文件: {preview_path}")
        return 0

    qq_email = os.getenv("QQ_EMAIL", "").strip()
    smtp_code = os.getenv("QQ_SMTP_CODE", "").strip()
    to_email = os.getenv("TO_EMAIL", qq_email).strip() or qq_email

    if not qq_email or not smtp_code:
        print("[ERROR] 缺少环境变量 QQ_EMAIL 或 QQ_SMTP_CODE。", file=sys.stderr)
        return 1

    send_email(edition["subject"], html_body, qq_email, smtp_code, to_email)
    print(f"[INFO] 邮件已成功发送至 {to_email}: {edition['subject']}")

    stamp = now.isoformat(timespec="seconds")
    for item in all_items:
        history_entries[item["fp"]] = {
            "ts": stamp,
            "is_paywalled": bool(item.get("paywalled") or item.get("body_paywalled")),
            "has_full_text": bool(item.get("has_full_text", False)),
            "title": str(item.get("title") or "")[:120],
        }
    save_history(history_entries)
    print(f"[INFO] 已更新 {HISTORY_FILE.name}，当前记录数: {len(history_entries)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
