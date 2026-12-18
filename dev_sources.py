"""GitHub 开源与 Hugging Face 免 API Key 公开数据源抓取模块。"""

from __future__ import annotations

import datetime as dt
import re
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


def _fmt_num(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def _clean_markdown_readme(raw: str, max_paras: int = 8, max_chars: int = 2000) -> list[str]:
    if not raw:
        return []
    text = re.sub(r"<!--.*?-->", " ", raw, flags=re.S)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    paras: list[str] = []
    total = 0
    for line in re.split(r"\n\s*\n", text):
        cleaned = re.sub(r"^[#>*\-\s`]+", "", line.strip())
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if len(cleaned) < 25:
            continue
        if any(skip in cleaned.lower() for skip in ("license", "shield.io", "badge", "table of contents", "star history")):
            if len(cleaned) < 120:
                continue
        paras.append(cleaned[:500])
        total += len(cleaned[:500])
        if len(paras) >= max_paras or total >= max_chars:
            break
    return paras


def _fetch_github_readme(full_name: str, session: requests.Session) -> list[str]:
    for branch in ("HEAD", "main", "master"):
        try:
            r = session.get(
                f"https://raw.githubusercontent.com/{full_name}/{branch}/README.md",
                timeout=5,
            )
            if r.status_code == 200 and r.text:
                paras = _clean_markdown_readme(r.text[:12000])
                if paras:
                    return paras
        except Exception:
            continue
    return []

def fetch_github_section(
    history_entries: dict[str, Any],
    make_fp_fn: Callable[[str, str], str],
    now: dt.datetime,
    target: int = 14,
    detail_limit: int = 8,
) -> tuple[dict[str, Any], dict[str, int]]:
    """抓取 GitHub Trending Daily + Search API 兜底，返回 (section_dict, source_stats)。"""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})

    raw_items: list[dict[str, Any]] = []
    stats = {"trending": 0, "search_api": 0, "readme_ok": 0}
    seen_urls: set[str] = set()

    if BeautifulSoup:
        try:
            r = session.get("https://github.com/trending?since=daily", timeout=10)
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                for art in soup.select("article.Box-row")[:25]:
                    h2 = art.select_one("h2 a")
                    if not h2:
                        continue
                    href = (h2.get("href") or "").strip()
                    full_name = href.strip("/")
                    if not full_name or "/" not in full_name:
                        continue
                    url = f"https://github.com/{full_name}"
                    if url in seen_urls:
                        continue
                    desc_el = art.select_one("p")
                    desc = re.sub(r"\s+", " ", desc_el.get_text(" ", strip=True)) if desc_el else ""
                    lang_el = art.select_one('[itemprop="programmingLanguage"]')
                    lang = lang_el.get_text(strip=True) if lang_el else ""
                    star_links = art.select('a[href$="/stargazers"]')
                    stars_str = star_links[0].get_text(strip=True).replace(",", "") if star_links else ""
                    today_el = art.select_one("span.d-inline-block.float-sm-right")
                    today_str = re.sub(r"[^\d]", "", today_el.get_text(strip=True)) if today_el else ""
                    badge_parts = []
                    if lang:
                        badge_parts.append(lang)
                    if stars_str.isdigit():
                        s_txt = f"★{_fmt_num(int(stars_str))}"
                        if today_str.isdigit():
                            s_txt += f" (+{today_str})"
                        badge_parts.append(s_txt)
                    badge = " · ".join(badge_parts) or "开源"
                    raw_items.append({
                        "title": f"{full_name}: {desc}" if desc else full_name,
                        "full_name": full_name,
                        "summary": desc or f"GitHub 今日热门开源项目 {full_name}",
                        "url": url,
                        "source": "GitHub Trending",
                        "region": "intl",
                        "img": "",
                        "ts": now.timestamp(),
                        "fp": make_fp_fn(full_name, url),
                        "paywalled": False,
                        "meta_badge": badge,
                        "skip_web_fetch": True,
                    })
                    seen_urls.add(url)
                    stats["trending"] += 1
        except Exception:
            pass

    if len(raw_items) < target + 4:
        since_date = (now.date() - dt.timedelta(days=10)).isoformat()
        try:
            r = session.get(
                "https://api.github.com/search/repositories",
                params={
                    "q": f"created:>{since_date} stars:>50",
                    "sort": "stars",
                    "order": "desc",
                    "per_page": 20,
                },
                headers={"Accept": "application/vnd.github+json"},
                timeout=10,
            )
            if r.status_code == 200:
                for repo in r.json().get("items", []):
                    full_name = repo.get("full_name") or ""
                    url = repo.get("html_url") or ""
                    if not full_name or not url or url in seen_urls:
                        continue
                    desc = (repo.get("description") or "").strip()
                    lang = (repo.get("language") or "").strip()
                    stars = int(repo.get("stargazers_count") or 0)
                    badge = f"{lang} · ★{_fmt_num(stars)}" if lang else f"★{_fmt_num(stars)}"
                    raw_items.append({
                        "title": f"{full_name}: {desc}" if desc else full_name,
                        "full_name": full_name,
                        "summary": desc or f"近期高星开源项目 {full_name}",
                        "url": url,
                        "source": "GitHub Search",
                        "region": "intl",
                        "img": "",
                        "ts": now.timestamp() - 60,
                        "fp": make_fp_fn(full_name, url),
                        "paywalled": False,
                        "meta_badge": badge,
                        "skip_web_fetch": True,
                    })
                    seen_urls.add(url)
                    stats["search_api"] += 1
        except Exception:
            pass

    fresh = [it for it in raw_items if it["fp"] not in history_entries]
    selected = fresh[:target]
    if len(selected) < min(target, len(raw_items)):
        used = {it["fp"] for it in selected}
        for it in raw_items:
            if it["fp"] not in used:
                selected.append(it)
                used.add(it["fp"])
            if len(selected) >= target:
                break

    for idx, it in enumerate(selected):
        paras: list[str] = []
        if it.get("summary"):
            paras.append(it["summary"])
        if idx < detail_limit and it.get("full_name"):
            readme_paras = _fetch_github_readme(it["full_name"], session)
            if readme_paras:
                paras.extend(readme_paras)
                stats["readme_ok"] += 1
        it["body_paras"] = paras
        it["has_full_text"] = len(paras) >= 2 or sum(len(p) for p in paras) >= 160

    section = {
        "key": "github_os",
        "title": "GitHub 开源",
        "accent": "#0F766E",
        "accent_bg": "#F0FDFA",
        "title_color": "#134E4A",
        "meta_color": "#0F766E",
        "detail_limit": detail_limit,
        "items": selected,
    }
    return section, stats

def fetch_huggingface_section(
    history_entries: dict[str, Any],
    make_fp_fn: Callable[[str, str], str],
    now: dt.datetime,
    target: int = 14,
    detail_limit: int = 8,
) -> tuple[dict[str, Any], dict[str, int]]:
    """调用 Hugging Face 公开免鉴权 API（Daily Papers / Trending Models / Trending Spaces）。"""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    papers: list[dict[str, Any]] = []
    models: list[dict[str, Any]] = []
    spaces: list[dict[str, Any]] = []
    stats = {"papers": 0, "models": 0, "spaces": 0}

    # 1. Daily Papers
    try:
        r = session.get("https://huggingface.co/api/daily_papers", timeout=10)
        if r.status_code == 200 and isinstance(r.json(), list):
            for entry in r.json()[:15]:
                p = entry.get("paper") or entry
                pid = (p.get("id") or "").strip()
                title = (p.get("title") or entry.get("title") or "").strip()
                summary = re.sub(r"\s+", " ", (p.get("summary") or entry.get("summary") or "").strip())
                upvotes = int(p.get("upvotes") or entry.get("upvotes") or 0)
                if not pid or not title:
                    continue
                url = f"https://huggingface.co/papers/{pid}"
                paras = [summary] if summary else []
                papers.append({
                    "title": title,
                    "summary": summary[:280] or title,
                    "url": url,
                    "source": "HF Daily Papers",
                    "region": "intl",
                    "img": "",
                    "ts": now.timestamp(),
                    "fp": make_fp_fn(pid, url),
                    "paywalled": False,
                    "meta_badge": f"论文 · ▲{upvotes}" if upvotes else "论文",
                    "body_paras": paras,
                    "has_full_text": len(summary) >= 120,
                    "skip_web_fetch": True,
                })
                stats["papers"] += 1
    except Exception:
        pass

    # 2. Trending Models
    try:
        r = session.get(
            "https://huggingface.co/api/models",
            params={"sort": "trendingScore", "direction": "-1", "limit": 15},
            timeout=10,
        )
        if r.status_code == 200 and isinstance(r.json(), list):
            for m in r.json():
                mid = (m.get("id") or "").strip()
                if not mid:
                    continue
                url = f"https://huggingface.co/{mid}"
                task = (m.get("pipeline_tag") or "").strip()
                likes = int(m.get("likes") or 0)
                downloads = int(m.get("downloads") or 0)
                desc = f"Hugging Face 热门趋势模型 {mid}"
                if task:
                    desc += f"，任务类型：{task}"
                if downloads:
                    desc += f"，累计下载 {_fmt_num(downloads)}"
                if likes:
                    desc += f"，点赞 {_fmt_num(likes)}"
                desc += "。"
                badge = f"模型 · ♥{_fmt_num(likes)}" if likes else "模型"
                models.append({
                    "title": f"{mid}（{task}）" if task else mid,
                    "summary": desc,
                    "url": url,
                    "source": "HF Models",
                    "region": "intl",
                    "img": "",
                    "ts": now.timestamp() - 30,
                    "fp": make_fp_fn(mid, url),
                    "paywalled": False,
                    "meta_badge": badge,
                    "body_paras": [desc],
                    "has_full_text": True,
                    "skip_web_fetch": True,
                })
                stats["models"] += 1
    except Exception:
        pass

    # 3. Trending Spaces
    try:
        r = session.get(
            "https://huggingface.co/api/spaces",
            params={"sort": "trendingScore", "direction": "-1", "limit": 10},
            timeout=10,
        )
        if r.status_code == 200 and isinstance(r.json(), list):
            for sp in r.json():
                sid = (sp.get("id") or "").strip()
                if not sid:
                    continue
                url = f"https://huggingface.co/spaces/{sid}"
                sdk = (sp.get("sdk") or "").strip()
                likes = int(sp.get("likes") or 0)
                desc = f"Hugging Face 热门交互应用 Space {sid}"
                if sdk:
                    desc += f"（框架：{sdk}）"
                if likes:
                    desc += f"，点赞 {_fmt_num(likes)}"
                desc += "。"
                badge = f"Space · ♥{_fmt_num(likes)}" if likes else "Space"
                spaces.append({
                    "title": f"{sid}（{sdk}）" if sdk else sid,
                    "summary": desc,
                    "url": url,
                    "source": "HF Spaces",
                    "region": "intl",
                    "img": "",
                    "ts": now.timestamp() - 60,
                    "fp": make_fp_fn(sid, url),
                    "paywalled": False,
                    "meta_badge": badge,
                    "body_paras": [desc],
                    "has_full_text": True,
                    "skip_web_fetch": True,
                })
                stats["spaces"] += 1
    except Exception:
        pass

    # 均衡挑选：论文 6 + 模型 5 + Space 3（不足由其他池补齐；优先去重）
    def _pick(pool: list[dict[str, Any]], quota: int, used: set[str]) -> list[dict[str, Any]]:
        fresh = [x for x in pool if x["fp"] not in history_entries and x["fp"] not in used]
        chosen = fresh[:quota]
        for x in chosen:
            used.add(x["fp"])
        if len(chosen) < quota:
            for x in pool:
                if x["fp"] not in used:
                    chosen.append(x)
                    used.add(x["fp"])
                if len(chosen) >= quota:
                    break
        return chosen

    used_fps: set[str] = set()
    selected = _pick(papers, 6, used_fps) + _pick(models, 5, used_fps) + _pick(spaces, 3, used_fps)
    if len(selected) < target:
        for pool in (papers, models, spaces):
            for x in pool:
                if x["fp"] not in used_fps:
                    selected.append(x)
                    used_fps.add(x["fp"])
                if len(selected) >= target:
                    break

    section = {
        "key": "huggingface",
        "title": "Hugging Face",
        "accent": "#CA8A04",
        "accent_bg": "#FEFCE8",
        "title_color": "#713F12",
        "meta_color": "#A16207",
        "detail_limit": detail_limit,
        "items": selected[:target],
    }
    return section, stats
