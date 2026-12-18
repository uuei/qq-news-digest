#!/usr/bin/env python3
"""QQ 邮箱定时新闻推送脚本（零 API Key 开箱即用，支持可选 LLM 中文翻译与摘要）。"""

from __future__ import annotations

import argparse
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
import requests

# -------------------- 基础配置 --------------------

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
BASE_DIR = Path(__file__).resolve().parent
HISTORY_FILE = BASE_DIR / "sent_history.json"
HISTORY_RETENTION_DAYS = 7
REQUEST_TIMEOUT = 12
USER_AGENT = (
    "Mozilla/5.0 (compatible; QQNewsDigest/1.0; +https://github.com/)"
)

DEFAULT_QQ_EMAIL = "762195407@qq.com"

# 三大板块目标配比（总计 22 条：国外 18 条 + 国内 4 条 ≈ 8 : 2）
SECTIONS_CONFIG: list[dict[str, Any]] = [
    {
        "key": "tech_ai",
        "title": "科技与 AI",
        "subtitle": "前沿产品、模型发布、硅谷与国内动态",
        "accent": "#2563EB",
        "accent_bg": "#EFF6FF",
        "badge_text": "#1D4ED8",
        "intl_target": 7,
        "domestic_target": 2,
        "intl_feeds": [
            ("TechCrunch", "https://techcrunch.com/feed/"),
            ("The Verge", "https://www.theverge.com/rss/index.xml"),
            ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
            ("Hacker News", "https://hnrss.org/frontpage?count=20"),
        ],
        "domestic_feeds": [
            ("36氪", "https://36kr.com/feed"),
            ("IT之家", "https://www.ithome.com/rss/"),
            ("少数派", "https://sspai.com/feed"),
            (
                "Google News 科技",
                "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
            ),
        ],
    },
    {
        "key": "world_politics",
        "title": "国际与时事政治",
        "subtitle": "全球格局、外交政策与重要时事",
        "accent": "#B45309",
        "accent_bg": "#FFFBEB",
        "badge_text": "#92400E",
        "intl_target": 6,
        "domestic_target": 1,
        "intl_feeds": [
            ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
            ("The Guardian", "https://www.theguardian.com/world/rss"),
            ("NPR World", "https://feeds.npr.org/1004/rss.xml"),
            (
                "Reuters / AP",
                "https://news.google.com/rss/search?q=(site:reuters.com+OR+site:apnews.com)+world+politics&hl=en-US&gl=US&ceid=US:en",
            ),
        ],
        "domestic_feeds": [
            (
                "Google News 中国",
                "https://news.google.com/rss/headlines/section/topic/NATION?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
            ),
            (
                "澎湃时事",
                "https://news.google.com/rss/search?q=site:thepaper.cn+时事+OR+政策&hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
            ),
        ],
    },
    {
        "key": "entertainment",
        "title": "娱乐与八卦",
        "subtitle": "影视综艺、明星动态与流行文化",
        "accent": "#BE185D",
        "accent_bg": "#FDF2F8",
        "badge_text": "#9D174D",
        "intl_target": 5,
        "domestic_target": 1,
        "intl_feeds": [
            ("Variety", "https://variety.com/feed/"),
            ("BBC Entertainment", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
            ("People", "https://people.com/feed/"),
            ("TMZ", "https://www.tmz.com/rss.xml"),
        ],
        "domestic_feeds": [
            (
                "Google News 娱乐",
                "https://news.google.com/rss/headlines/section/topic/ENTERTAINMENT?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
            ),
        ],
    },
]

# -------------------- 工具函数 --------------------


def now_shanghai() -> dt.datetime:
    return dt.datetime.now(SHANGHAI_TZ)


def get_edition_info(now: dt.datetime) -> dict[str, str]:
    hour = now.hour
    date_str = now.strftime("%Y年%m月%d日")
    weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]
    issue_no = now.strftime("%Y.%m.%d")

    if hour < 10:
        slot = "早间版"
        greeting = "早上好，用几分钟掌握昨夜今晨的全球焦点"
        next_edition = "今日 12:00（午间版）"
        issue_tag = f"{issue_no} · AM"
    elif hour < 17:
        slot = "午间版"
        greeting = "中午好，为你梳理上午最值得关注的新动态"
        next_edition = "今日 22:00（晚间版）"
        issue_tag = f"{issue_no} · NOON"
    else:
        slot = "晚间版"
        greeting = "晚上好，睡前一览今天的科技、时事与娱乐精选"
        next_edition = "明日 07:00（早间版）"
        issue_tag = f"{issue_no} · PM"

    return {
        "slot": slot,
        "date_str": f"{date_str} {weekday}",
        "greeting": greeting,
        "next_edition": next_edition,
        "issue_tag": issue_tag,
        "subject": f"【每日新闻 · {slot}】{now.strftime('%m/%d')} 全球精选",
    }


def canonicalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        drop_prefixes = ("utm_", "spm", "fbclid", "gclid", "mc_", "ref")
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


def truncate_summary(text: str, max_len: int = 120) -> str:
    text = strip_html(text)
    if not text:
        return "点击阅读原文查看完整报道。"
    if len(text) <= max_len:
        return text
    cut = text[:max_len].rstrip()
    # 尽量在句号、逗号或空格处截断
    for sep in ("。", "；", ". ", " ", "，"):
        idx = cut.rfind(sep)
        if idx >= max_len // 2:
            cut = cut[:idx].rstrip(" ,，;；")
            break
    return cut + "…"


def parse_entry_timestamp(entry: Any) -> float:
    for field in ("published_parsed", "updated_parsed"):
        parsed = getattr(entry, field, None)
        if parsed:
            try:
                return time.mktime(parsed)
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


# -------------------- 历史记录去重 --------------------


def load_history(path: Path = HISTORY_FILE) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = data.get("entries", {})
        if isinstance(entries, dict):
            return {str(k): str(v) for k, v in entries.items()}
    except Exception as exc:
        print(f"[WARN] 读取 {path.name} 失败，将重新初始化: {exc}", file=sys.stderr)
    return {}


def prune_history(entries: dict[str, str], now: dt.datetime) -> dict[str, str]:
    cutoff = now - dt.timedelta(days=HISTORY_RETENTION_DAYS)
    kept: dict[str, str] = {}
    for fp, ts_str in entries.items():
        try:
            ts = dt.datetime.fromisoformat(ts_str)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=SHANGHAI_TZ)
            if ts >= cutoff:
                kept[fp] = ts_str
        except Exception:
            continue
    return kept


def save_history(entries: dict[str, str], path: Path = HISTORY_FILE) -> None:
    payload = {
        "version": 1,
        "retention_days": HISTORY_RETENTION_DAYS,
        "updated_at": now_shanghai().isoformat(timespec="seconds"),
        "entries": dict(sorted(entries.items(), key=lambda x: x[1], reverse=True)),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# -------------------- RSS 抓取 --------------------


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
        print(f"[WARN] 抓取失败 [{source_name}] {url}: {exc}", file=sys.stderr)
        return []

    items: list[dict[str, Any]] = []
    for entry in parsed.entries[:25]:
        title = strip_html(entry.get("title", ""))
        link = canonicalize_url(entry.get("link", ""))
        if not title or not link:
            continue
        # 移除 Google News 标题末尾重复的来源名
        title = re.sub(r"\s+-\s+[^-]{2,40}$", "", title).strip() if "news.google.com" in url else title
        raw_summary = entry.get("summary") or entry.get("description") or ""
        summary = truncate_summary(raw_summary, max_len=130)
        # 避免摘要和标题几乎完全一样
        if strip_html(summary).lower().startswith(title.lower()[:20]) and len(summary) < len(title) + 25:
            summary = "点击阅读原文查看完整报道。"

        items.append(
            {
                "title": title,
                "url": link,
                "summary": summary,
                "source": source_name,
                "region": region,  # "intl" or "domestic"
                "ts": parse_entry_timestamp(entry),
                "fp": make_fingerprint(title, link),
            }
        )
    return items


def pick_balanced(
    candidates: list[dict[str, Any]],
    target: int,
    seen_fps: set[str],
    seen_urls: set[str],
) -> list[dict[str, Any]]:
    """按时间优先且尽量分散不同媒体来源选取条目。"""
    sorted_items = sorted(candidates, key=lambda x: x["ts"], reverse=True)
    selected: list[dict[str, Any]] = []
    per_source_count: dict[str, int] = {}

    # 第一轮：每个媒体最多取 2 条，保证来源丰富
    for item in sorted_items:
        if len(selected) >= target:
            break
        if item["fp"] in seen_fps or item["url"] in seen_urls:
            continue
        if per_source_count.get(item["source"], 0) >= 2:
            continue
        selected.append(item)
        seen_fps.add(item["fp"])
        seen_urls.add(item["url"])
        per_source_count[item["source"]] = per_source_count.get(item["source"], 0) + 1

    # 第二轮：不足配额时放宽来源限制补齐
    if len(selected) < target:
        for item in sorted_items:
            if len(selected) >= target:
                break
            if item["fp"] in seen_fps or item["url"] in seen_urls:
                continue
            selected.append(item)
            seen_fps.add(item["fp"])
            seen_urls.add(item["url"])

    return selected


def collect_news(history_entries: dict[str, str]) -> list[dict[str, Any]]:
    seen_fps = set(history_entries.keys())
    seen_urls: set[str] = set()
    sections_result: list[dict[str, Any]] = []

    for sec in SECTIONS_CONFIG:
        intl_pool: list[dict[str, Any]] = []
        dom_pool: list[dict[str, Any]] = []

        for src_name, feed_url in sec["intl_feeds"]:
            intl_pool.extend(fetch_feed(src_name, feed_url, "intl"))

        for src_name, feed_url in sec["domestic_feeds"]:
            dom_pool.extend(fetch_feed(src_name, feed_url, "domestic"))

        intl_picked = pick_balanced(intl_pool, sec["intl_target"], seen_fps, seen_urls)
        dom_picked = pick_balanced(dom_pool, sec["domestic_target"], seen_fps, seen_urls)

        # 若某一方抓取不足，允许同板块内补足总条数
        total_target = sec["intl_target"] + sec["domestic_target"]
        combined = intl_picked + dom_picked
        if len(combined) < total_target:
            shortage = total_target - len(combined)
            extra = pick_balanced(intl_pool + dom_pool, shortage, seen_fps, seen_urls)
            combined.extend(extra)

        # 板块内保持国外在前、国内在后的清晰排版
        combined.sort(key=lambda x: (0 if x["region"] == "intl" else 1, -x["ts"]))

        sections_result.append(
            {
                "key": sec["key"],
                "title": sec["title"],
                "subtitle": sec["subtitle"],
                "accent": sec["accent"],
                "accent_bg": sec["accent_bg"],
                "badge_text": sec["badge_text"],
                "items": combined,
            }
        )

    return sections_result


# -------------------- 可选 LLM 中文翻译与摘要 --------------------


def maybe_summarize_with_llm(sections: list[dict[str, Any]]) -> bool:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        return False

    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()

    all_items = [item for sec in sections for item in sec["items"]]
    if not all_items:
        return False

    payload_items = [
        {
            "id": idx,
            "region": item["region"],
            "title": item["title"],
            "summary": item["summary"],
        }
        for idx, item in enumerate(all_items)
    ]

    prompt = (
        "你是专业中文新闻编辑。请将以下新闻列表整理为简洁、准确的简体中文。"
        "要求：\n"
        "1. 英文标题翻译成自然的新闻中文标题，中文标题保持精炼；\n"
        "2. 摘要控制在 1–2 句（40–85 字），客观直接，不夸大；\n"
        "3. 严格返回 JSON 对象，格式为 {\"items\": [{\"id\": 0, \"title_zh\": \"...\", \"summary_zh\": \"...\"}]}，不要输出其他内容。\n\n"
        f"新闻列表：\n{json.dumps(payload_items, ensure_ascii=False)}"
    )

    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            },
            timeout=60,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        mapping = {int(x["id"]): x for x in parsed.get("items", []) if "id" in x}

        for idx, item in enumerate(all_items):
            zh = mapping.get(idx)
            if not zh:
                continue
            if zh.get("title_zh"):
                item["title"] = str(zh["title_zh"]).strip()
            if zh.get("summary_zh"):
                item["summary"] = str(zh["summary_zh"]).strip()
        print(f"[INFO] 已使用 LLM ({model}) 完成 {len(mapping)} 条中文翻译与摘要。")
        return True
    except Exception as exc:
        print(f"[WARN] LLM 摘要失败，回退至原始 RSS 内容: {exc}", file=sys.stderr)
        return False


# -------------------- HTML 邮件渲染（兼容 QQ 邮箱网页版与移动端） --------------------


def render_html(
    sections: list[dict[str, Any]],
    edition: dict[str, str],
    llm_enabled: bool,
) -> str:
    all_items = [item for sec in sections for item in sec["items"]]
    total_count = len(all_items)
    intl_count = sum(1 for x in all_items if x["region"] == "intl")
    dom_count = total_count - intl_count
    intl_pct = round((intl_count / total_count) * 100) if total_count else 80
    dom_pct = 100 - intl_pct if total_count else 20

    section_blocks: list[str] = []
    for sec in sections:
        items = sec["items"]
        if not items:
            continue

        sec_intl = sum(1 for x in items if x["region"] == "intl")
        sec_dom = len(items) - sec_intl
        accent = sec["accent"]
        accent_bg = sec["accent_bg"]
        badge_text = sec["badge_text"]

        cards_html: list[str] = []
        for idx, item in enumerate(items, start=1):
            is_intl = item["region"] == "intl"
            region_label = "国外" if is_intl else "国内"
            region_bg = "#EEF2FF" if is_intl else "#ECFDF5"
            region_color = "#3730A3" if is_intl else "#065F46"
            region_border = "#C7D2FE" if is_intl else "#A7F3D0"

            safe_title = html.escape(item["title"])
            safe_summary = html.escape(item["summary"])
            safe_source = html.escape(item["source"])
            safe_url = html.escape(item["url"], quote=True)

            cards_html.append(
                f"""
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;margin:0 0 12px 0;background-color:#FFFFFF;border:1px solid #E5E7EB;border-radius:10px;">
                  <tr>
                    <td style="padding:14px 16px 14px 16px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB','Microsoft YaHei',Arial,sans-serif;">
                      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;margin:0 0 8px 0;">
                        <tr>
                          <td align="left" valign="middle" style="font-size:11px;line-height:1.2;">
                            <span style="display:inline-block;padding:2px 7px;margin-right:6px;background-color:{region_bg};color:{region_color};border:1px solid {region_border};border-radius:4px;font-weight:700;font-size:11px;vertical-align:middle;">{region_label}</span>
                            <span style="display:inline-block;padding:2px 7px;background-color:#F3F4F6;color:#4B5563;border-radius:4px;font-weight:600;font-size:11px;vertical-align:middle;">{safe_source}</span>
                          </td>
                          <td align="right" valign="middle" style="font-size:11px;color:#9CA3AF;font-weight:600;">#{idx:02d}</td>
                        </tr>
                      </table>
                      <div style="margin:0 0 6px 0;font-size:16px;line-height:1.45;font-weight:700;color:#111827;">
                        <a href="{safe_url}" target="_blank" style="color:#111827;text-decoration:none;">{safe_title}</a>
                      </div>
                      <div style="margin:0 0 11px 0;font-size:13.5px;line-height:1.6;color:#4B5563;">
                        {safe_summary}
                      </div>
                      <div>
                        <a href="{safe_url}" target="_blank" style="display:inline-block;padding:6px 12px;background-color:{accent_bg};color:{badge_text};border:1px solid #DBEAFE;border-radius:6px;font-size:12px;font-weight:700;text-decoration:none;">阅读原文 &rarr;</a>
                      </div>
                    </td>
                  </tr>
                </table>
                """
            )

        section_blocks.append(
            f"""
            <tr>
              <td style="padding:20px 20px 6px 20px;">
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;margin:0 0 14px 0;border-left:4px solid {accent};background-color:{accent_bg};border-radius:0 8px 8px 0;">
                  <tr>
                    <td style="padding:10px 14px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB','Microsoft YaHei',Arial,sans-serif;">
                      <div style="font-size:17px;font-weight:800;color:#111827;line-height:1.3;margin:0;">{html.escape(sec['title'])}</div>
                      <div style="font-size:12px;color:#6B7280;margin:3px 0 0 0;">{html.escape(sec['subtitle'])}</div>
                    </td>
                    <td align="right" valign="middle" style="padding:10px 14px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;white-space:nowrap;">
                      <span style="display:inline-block;padding:3px 8px;background-color:#FFFFFF;color:{badge_text};border-radius:999px;font-size:11px;font-weight:700;border:1px solid #E5E7EB;">{len(items)} 条（外{sec_intl}·内{sec_dom}）</span>
                    </td>
                  </tr>
                </table>
                {''.join(cards_html)}
              </td>
            </tr>
            """
        )

    mode_label = "AI 中文精编" if llm_enabled else "RSS 直采版"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1.0">
  <title>{html.escape(edition['subject'])}</title>
</head>
<body style="margin:0;padding:0;background-color:#F3F4F6;-webkit-font-smoothing:antialiased;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;background-color:#F3F4F6;">
    <tr>
      <td align="center" style="padding:20px 10px 32px 10px;">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;max-width:640px;border-collapse:collapse;background-color:#F9FAFB;border-radius:14px;overflow:hidden;border:1px solid #E5E7EB;">
          <!-- 报头 -->
          <tr>
            <td style="padding:26px 24px 22px 24px;background-color:#0F172A;background-image:linear-gradient(135deg,#0F172A 0%,#1E293B 55%,#1D4ED8 100%);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB','Microsoft YaHei',Arial,sans-serif;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;margin:0 0 12px 0;">
                <tr>
                  <td align="left" valign="middle">
                    <span style="display:inline-block;padding:3px 9px;background-color:rgba(255,255,255,0.14);color:#E2E8F0;border:1px solid rgba(255,255,255,0.22);border-radius:999px;font-size:11px;font-weight:700;letter-spacing:0.6px;">{html.escape(edition['issue_tag'])}</span>
                  </td>
                  <td align="right" valign="middle">
                    <span style="display:inline-block;padding:3px 9px;background-color:#2563EB;color:#FFFFFF;border-radius:999px;font-size:11px;font-weight:700;">{mode_label}</span>
                  </td>
                </tr>
              </table>
              <div style="font-size:26px;font-weight:800;color:#FFFFFF;letter-spacing:0.4px;line-height:1.25;margin:0 0 6px 0;">
                每日新闻精选 · {html.escape(edition['slot'])}
              </div>
              <div style="font-size:13.5px;color:#CBD5E1;line-height:1.5;margin:0 0 16px 0;">
                {html.escape(edition['date_str'])} ｜ {html.escape(edition['greeting'])}
              </div>
              <!-- 数据概览条 -->
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;background-color:rgba(15,23,42,0.52);border:1px solid rgba(255,255,255,0.12);border-radius:8px;">
                <tr>
                  <td style="padding:10px 14px;font-size:12px;color:#E2E8F0;line-height:1.4;">
                    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;margin:0 0 7px 0;">
                      <tr>
                        <td align="left" style="font-size:12px;color:#F8FAFC;font-weight:700;">本期共 {total_count} 条</td>
                        <td align="right" style="font-size:12px;color:#BFDBFE;font-weight:600;">国外 {intl_count} 条 ({intl_pct}%) &nbsp;|&nbsp; 国内 {dom_count} 条 ({dom_pct}%)</td>
                      </tr>
                    </table>
                    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;border-collapse:collapse;height:7px;background-color:#334155;border-radius:4px;overflow:hidden;">
                      <tr>
                        <td width="{intl_pct}%" style="width:{intl_pct}%;height:7px;background-color:#60A5FA;font-size:0;line-height:0;">&nbsp;</td>
                        <td width="{dom_pct}%" style="width:{dom_pct}%;height:7px;background-color:#34D399;font-size:0;line-height:0;">&nbsp;</td>
                      </tr>
                    </table>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- 三大新闻板块 -->
          {''.join(section_blocks)}

          <!-- 页脚 -->
          <tr>
            <td style="padding:18px 24px 24px 24px;border-top:1px solid #E5E7EB;background-color:#FFFFFF;text-align:center;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',Arial,sans-serif;">
              <div style="font-size:12.5px;color:#374151;font-weight:600;margin:0 0 5px 0;">
                下期推送时间：{html.escape(edition['next_edition'])}（北京时间）
              </div>
              <div style="font-size:11.5px;color:#9CA3AF;line-height:1.5;margin:0;">
                已自动启用 7 天历史去重 · 国内外配比目标约 8 : 2 · 由 GitHub Actions 定时投递
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


# -------------------- SMTP 发送 --------------------


def send_email(subject: str, html_body: str, qq_email: str, smtp_code: str, to_email: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header("每日新闻精选", "utf-8")), qq_email))
    msg["To"] = to_email

    plain_fallback = "请使用支持 HTML 的邮箱客户端查看本期每日新闻精选。"
    msg.attach(MIMEText(plain_fallback, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.qq.com", 465, timeout=20) as server:
        server.login(qq_email, smtp_code)
        server.sendmail(qq_email, [to_email], msg.as_string())


# -------------------- 主流程 --------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="抓取新闻并通过 QQ 邮箱 SMTP 定时发送 HTML 日报")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="仅抓取并生成 preview.html，不发送邮件、不更新 sent_history.json",
    )
    args = parser.parse_args()

    now = now_shanghai()
    edition = get_edition_info(now)

    history_entries = prune_history(load_history(), now)
    print(f"[INFO] 当前北京时间: {now.strftime('%Y-%m-%d %H:%M:%S')} ({edition['slot']})")
    print(f"[INFO] 有效去重指纹数（近 {HISTORY_RETENTION_DAYS} 天）: {len(history_entries)}")

    sections = collect_news(history_entries)
    all_items = [item for sec in sections for item in sec["items"]]

    if not all_items:
        print("[WARN] 本期未抓取到新条目（可能网络异常或全部已去重），跳过发送。", file=sys.stderr)
        return 0

    intl_cnt = sum(1 for x in all_items if x["region"] == "intl")
    dom_cnt = len(all_items) - intl_cnt
    print(f"[INFO] 本期共选取 {len(all_items)} 条（国外 {intl_cnt} / 国内 {dom_cnt}）")

    llm_enabled = maybe_summarize_with_llm(sections)
    html_body = render_html(sections, edition, llm_enabled)

    if args.dry_run:
        preview_path = BASE_DIR / "preview.html"
        preview_path.write_text(html_body, encoding="utf-8")
        print(f"[INFO] dry-run 完成，已生成预览文件: {preview_path}")
        return 0

    qq_email = os.getenv("QQ_EMAIL", DEFAULT_QQ_EMAIL).strip() or DEFAULT_QQ_EMAIL
    smtp_code = os.getenv("QQ_SMTP_CODE", "").strip()
    to_email = os.getenv("TO_EMAIL", qq_email).strip() or qq_email

    if not smtp_code:
        print("[ERROR] 缺少环境变量 QQ_SMTP_CODE（QQ 邮箱 SMTP 授权码）。", file=sys.stderr)
        return 1

    send_email(edition["subject"], html_body, qq_email, smtp_code, to_email)
    print(f"[INFO] 邮件已成功发送至 {to_email}: {edition['subject']}")

    stamp = now.isoformat(timespec="seconds")
    for item in all_items:
        history_entries[item["fp"]] = stamp
    save_history(history_entries)
    print(f"[INFO] 已更新 {HISTORY_FILE.name}，当前记录数: {len(history_entries)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
