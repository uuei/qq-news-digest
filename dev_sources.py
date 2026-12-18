"""GitHub 开源与 Hugging Face 免 API Key 公开数据源抓取模块（含结构化技术元数据与 README/Model Card）。"""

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


def _clean_markdown_readme(raw: str, max_paras: int = 16, max_chars: int = 2900) -> list[str]:
    """提取 README / Model Card 有效结构化段落（跳过 YAML 头、徽章、图片、纯装饰行）。"""
    if not raw:
        return []
    text = re.sub(r"^---\s*\n.*?\n---\s*\n", "", raw, flags=re.S)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    paras: list[str] = []
    total = 0
    for block in re.split(r"\n\s*\n", text):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        cleaned_lines = []
        for ln in lines:
            if re.match(r"^[-=*_|:\s]{3,}$", ln):
                continue
            if any(bad in ln.lower() for bad in ("shields.io", "badge", "star-history", "contributors-img")):
                continue
            ln = re.sub(r"^[#>*\-\s`]+", "", ln).strip()
            if ln:
                cleaned_lines.append(ln)
        cleaned = re.sub(r"\s+", " ", " ".join(cleaned_lines)).strip()
        if len(cleaned) < 22:
            continue
        low = cleaned.lower()
        if any(s in low for s in ("table of contents", "license", "mit license", "apache 2.0")) and len(cleaned) < 90:
            continue
        piece = cleaned[:480]
        paras.append(piece)
        total += len(piece)
        if len(paras) >= max_paras or total >= max_chars:
            break
    return paras


def _fetch_github_readme(full_name: str, session: requests.Session) -> list[str]:
    for branch in ("HEAD", "main", "master"):
        try:
            r = session.get(
                f"https://raw.githubusercontent.com/{full_name}/{branch}/README.md",
                timeout=6,
            )
            if r.status_code == 200 and r.text:
                paras = _clean_markdown_readme(r.text[:24000], max_paras=16, max_chars=2800)
                if paras:
                    return paras
        except Exception:
            continue
    return []


def _fetch_github_repo_meta(full_name: str, session: requests.Session) -> dict[str, Any]:
    try:
        r = session.get(
            f"https://api.github.com/repos/{full_name}",
            headers={"Accept": "application/vnd.github+json"},
            timeout=6,
        )
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}

def fetch_github_section(
    history_entries: dict[str, Any],
    make_fp_fn: Callable[[str, str], str],
    now: dt.datetime,
    target: int = 14,
    detail_limit: int = 8,
) -> tuple[dict[str, Any], dict[str, int]]:
    """抓取 GitHub Trending Daily + Search API 兜底 + Repo 元数据与完整 README。"""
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
                    full_name = (h2.get("href") or "").strip().strip("/")
                    if not full_name or "/" not in full_name:
                        continue
                    url = f"https://github.com/{full_name}"
                    if url in seen_urls:
                        continue
                    desc_el = art.select_one("p")
                    desc = re.sub(r"\s+", " ", desc_el.get_text(" ", strip=True)) if desc_el else ""
                    lang = art.select_one('[itemprop="programmingLanguage"]')
                    lang_txt = lang.get_text(strip=True) if lang else ""
                    star_links = art.select('a[href$="/stargazers"]')
                    stars_str = star_links[0].get_text(strip=True).replace(",", "") if star_links else ""
                    fork_links = art.select('a[href$="/forks"]')
                    forks_str = fork_links[0].get_text(strip=True).replace(",", "") if fork_links else ""
                    today_el = art.select_one("span.d-inline-block.float-sm-right")
                    today_str = re.sub(r"[^\d]", "", today_el.get_text(strip=True)) if today_el else ""
                    badge_parts = [p for p in [lang_txt, (f"★{_fmt_num(int(stars_str))}" + (f" (+{today_str})" if today_str.isdigit() else "")) if stars_str.isdigit() else ""] if p]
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
                        "meta_badge": " · ".join(badge_parts) or "开源",
                        "lang": lang_txt,
                        "stars": int(stars_str) if stars_str.isdigit() else 0,
                        "stars_today": int(today_str) if today_str.isdigit() else 0,
                        "forks": int(forks_str) if forks_str.isdigit() else 0,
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
                params={"q": f"created:>{since_date} stars:>50", "sort": "stars", "order": "desc", "per_page": 20},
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
                    lang_txt = (repo.get("language") or "").strip()
                    stars = int(repo.get("stargazers_count") or 0)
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
                        "meta_badge": f"{lang_txt} · ★{_fmt_num(stars)}" if lang_txt else f"★{_fmt_num(stars)}",
                        "lang": lang_txt,
                        "stars": stars,
                        "stars_today": 0,
                        "forks": int(repo.get("forks_count") or 0),
                        "license": (repo.get("license") or {}).get("spdx_id") or "",
                        "topics": (repo.get("topics") or [])[:6],
                        "pushed_at": (repo.get("pushed_at") or "")[:10],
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
        full_name = it.get("full_name") or ""
        if full_name and not it.get("topics"):
            meta = _fetch_github_repo_meta(full_name, session)
            if meta:
                it["lang"] = meta.get("language") or it.get("lang") or ""
                it["stars"] = int(meta.get("stargazers_count") or it.get("stars") or 0)
                it["forks"] = int(meta.get("forks_count") or it.get("forks") or 0)
                it["license"] = (meta.get("license") or {}).get("spdx_id") or it.get("license") or ""
                it["topics"] = (meta.get("topics") or [])[:8]
                it["pushed_at"] = (meta.get("pushed_at") or "")[:10]
                if not it.get("summary") and meta.get("description"):
                    it["summary"] = str(meta["description"]).strip()

        tech_meta: list[tuple[str, str]] = []
        if it.get("lang"):
            tech_meta.append(("主要语言", str(it["lang"])))
        if it.get("stars"):
            sv = _fmt_num(int(it["stars"])) + (f"（今日 +{it['stars_today']}）" if it.get("stars_today") else "")
            tech_meta.append(("Stars", sv))
        if it.get("forks"):
            tech_meta.append(("Forks", _fmt_num(int(it["forks"]))))
        if it.get("license") and it["license"] != "NOASSERTION":
            tech_meta.append(("许可证", str(it["license"])))
        if it.get("pushed_at"):
            tech_meta.append(("最近更新", str(it["pushed_at"])))
        if it.get("topics"):
            tech_meta.append(("Topics", " · ".join(it["topics"][:6])))
        it["tech_meta"] = tech_meta

        paras = [it["summary"]] if it.get("summary") else []
        if full_name and idx < max(detail_limit, 10):
            readme_paras = _fetch_github_readme(full_name, session)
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
        "summary_limit": 125,
        "items": selected,
    }
    return section, stats


def _fetch_hf_readme(kind: str, item_id: str, session: requests.Session) -> list[str]:
    prefix = f"spaces/{item_id}" if kind == "space" else item_id
    for branch in ("main", "HEAD"):
        try:
            r = session.get(f"https://huggingface.co/{prefix}/raw/{branch}/README.md", timeout=6)
            if r.status_code == 200 and r.text:
                paras = _clean_markdown_readme(r.text[:20000], max_paras=12, max_chars=2300)
                if paras:
                    return paras
        except Exception:
            continue
    return []


def fetch_huggingface_section(
    history_entries: dict[str, Any],
    make_fp_fn: Callable[[str, str], str],
    now: dt.datetime,
    target: int = 14,
    detail_limit: int = 8,
) -> tuple[dict[str, Any], dict[str, int]]:
    """调用 Hugging Face 公开免鉴权 API（Daily Papers 完整摘要 + Models/Spaces 元数据与 Model Card）。"""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    papers: list[dict[str, Any]] = []
    models: list[dict[str, Any]] = []
    spaces: list[dict[str, Any]] = []
    stats = {"papers": 0, "models": 0, "spaces": 0, "cards_ok": 0}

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
                num_comments = int(entry.get("numComments") or 0)
                authors = p.get("authors") or []
                if not pid or not title:
                    continue
                url = f"https://huggingface.co/papers/{pid}"
                tech_meta = [("类型", "论文（Daily Papers）"), ("arXiv ID", pid)]
                if authors:
                    tech_meta.append(("作者数", f"{len(authors)} 位"))
                if upvotes:
                    tech_meta.append(("点赞", str(upvotes)))
                if num_comments:
                    tech_meta.append(("讨论数", str(num_comments)))
                extra_links = [
                    ("arXiv 摘要页", f"https://arxiv.org/abs/{pid}"),
                    ("arXiv PDF", f"https://arxiv.org/pdf/{pid}.pdf"),
                ]
                papers.append({
                    "title": title,
                    "summary": summary[:360] or title,
                    "url": url,
                    "source": "HF Daily Papers",
                    "region": "intl",
                    "img": "",
                    "ts": now.timestamp(),
                    "fp": make_fp_fn(pid, url),
                    "paywalled": False,
                    "meta_badge": f"论文 · ▲{upvotes}" if upvotes else "论文",
                    "tech_meta": tech_meta,
                    "extra_links": extra_links,
                    "body_paras": [summary] if summary else [],
                    "has_full_text": len(summary) >= 120,
                    "skip_web_fetch": True,
                })
                stats["papers"] += 1
    except Exception:
        pass

    # 2. Trending Models
    try:
        r = session.get("https://huggingface.co/api/models", params={"sort": "trendingScore", "direction": "-1", "limit": 15}, timeout=10)
        if r.status_code == 200 and isinstance(r.json(), list):
            for m in r.json():
                mid = (m.get("id") or "").strip()
                if not mid:
                    continue
                url = f"https://huggingface.co/{mid}"
                task = (m.get("pipeline_tag") or "").strip()
                lib = (m.get("library_name") or "").strip()
                likes = int(m.get("likes") or 0)
                downloads = int(m.get("downloads") or 0)
                tscore = m.get("trendingScore")
                tags = [t for t in (m.get("tags") or []) if not t.startswith("region:")][:6]
                lic = next((t.split(":", 1)[1] for t in (m.get("tags") or []) if t.startswith("license:")), "")
                desc = f"Hugging Face 趋势模型 {mid}"
                if task:
                    desc += f"，任务类型：{task}"
                if lib:
                    desc += f"，框架/库：{lib}"
                if downloads:
                    desc += f"，下载 {_fmt_num(downloads)}"
                if likes:
                    desc += f"，点赞 {_fmt_num(likes)}"
                desc += "。"
                tech_meta = [("类型", "模型（Trending）")]
                if task:
                    tech_meta.append(("任务类型", task))
                if lib:
                    tech_meta.append(("架构/库", lib))
                if downloads:
                    tech_meta.append(("下载量", _fmt_num(downloads)))
                if likes:
                    tech_meta.append(("点赞", _fmt_num(likes)))
                if tscore is not None:
                    tech_meta.append(("趋势分", str(tscore)))
                if lic:
                    tech_meta.append(("许可证", lic))
                if tags:
                    tech_meta.append(("标签", " · ".join(tags[:5])))
                models.append({
                    "title": f"{mid}（{task}）" if task else mid,
                    "hf_kind": "model",
                    "hf_id": mid,
                    "summary": desc,
                    "url": url,
                    "source": "HF Models",
                    "region": "intl",
                    "img": "",
                    "ts": now.timestamp() - 30,
                    "fp": make_fp_fn(mid, url),
                    "paywalled": False,
                    "meta_badge": f"模型 · ♥{_fmt_num(likes)}" if likes else "模型",
                    "tech_meta": tech_meta,
                    "body_paras": [desc],
                    "has_full_text": True,
                    "skip_web_fetch": True,
                })
                stats["models"] += 1
    except Exception:
        pass

    # 3. Trending Spaces
    try:
        r = session.get("https://huggingface.co/api/spaces", params={"sort": "trendingScore", "direction": "-1", "limit": 10}, timeout=10)
        if r.status_code == 200 and isinstance(r.json(), list):
            for sp in r.json():
                sid = (sp.get("id") or "").strip()
                if not sid:
                    continue
                url = f"https://huggingface.co/spaces/{sid}"
                sdk = (sp.get("sdk") or "").strip()
                likes = int(sp.get("likes") or 0)
                tscore = sp.get("trendingScore")
                tags = [t for t in (sp.get("tags") or []) if not t.startswith("region:")][:5]
                desc = f"Hugging Face 热门交互应用 Space {sid}"
                if sdk:
                    desc += f"（框架：{sdk}）"
                if likes:
                    desc += f"，点赞 {_fmt_num(likes)}"
                desc += "。"
                tech_meta = [("类型", "Space（交互应用）")]
                if sdk:
                    tech_meta.append(("SDK 框架", sdk))
                if likes:
                    tech_meta.append(("点赞", _fmt_num(likes)))
                if tscore is not None:
                    tech_meta.append(("趋势分", str(tscore)))
                if tags:
                    tech_meta.append(("标签", " · ".join(tags[:5])))
                spaces.append({
                    "title": f"{sid}（{sdk}）" if sdk else sid,
                    "hf_kind": "space",
                    "hf_id": sid,
                    "summary": desc,
                    "url": url,
                    "source": "HF Spaces",
                    "region": "intl",
                    "img": "",
                    "ts": now.timestamp() - 60,
                    "fp": make_fp_fn(sid, url),
                    "paywalled": False,
                    "meta_badge": f"Space · ♥{_fmt_num(likes)}" if likes else "Space",
                    "tech_meta": tech_meta,
                    "body_paras": [desc],
                    "has_full_text": True,
                    "skip_web_fetch": True,
                })
                stats["spaces"] += 1
    except Exception:
        pass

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

    # 为选中的 Models / Spaces 抓取 Model Card / README
    for it in selected:
        if it.get("hf_kind") and it.get("hf_id"):
            card_paras = _fetch_hf_readme(it["hf_kind"], it["hf_id"], session)
            if card_paras:
                it["body_paras"].extend(card_paras)
                stats["cards_ok"] += 1

    section = {
        "key": "huggingface",
        "title": "Hugging Face",
        "accent": "#CA8A04",
        "accent_bg": "#FEFCE8",
        "title_color": "#713F12",
        "meta_color": "#A16207",
        "detail_limit": detail_limit,
        "summary_limit": 125,
        "items": selected[:target],
    }
    return section, stats
