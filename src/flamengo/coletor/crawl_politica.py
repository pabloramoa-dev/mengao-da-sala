# Extratores reaproveitados de https://github.com/pabloramoa-dev/noticias-crawl4ai/tree/746b19c8c990543372815d117c1663fba0f0065f/coleta.py
import asyncio
import re
from datetime import timedelta, timezone
from urllib.parse import urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import feedparser
import httpx
from bs4 import BeautifulSoup
from crawl4ai import CacheMode, CrawlerRunConfig
from dateutil.parser import parse

BRASILIA = ZoneInfo("America/Sao_Paulo")

def canonical(url):
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


def timestamp(value):
    try:
        date = parse(value)
        return date.replace(tzinfo=date.tzinfo or BRASILIA).astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def meta(soup, *names):
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return tag["content"]
    return None


async def page(crawler, url):
    result = await crawler.arun(url, config=CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS, check_robots_txt=True,
        wait_until="domcontentloaded", page_timeout=12000,
    ))
    if not result.success:
        return None
    return BeautifulSoup(result.html, "html.parser")


def extract(soup, url, name, date_hint=None):
    headline = soup.find("h1")
    title = meta(soup, "og:title") or (headline.get_text(" ", strip=True) if headline else "")
    published = meta(soup, "article:published_time", "datePublished", "pubdate", "dc.date")
    if not published:
        match = re.search(r'"datePublished"\s*:\s*"([^"]+)"', str(soup))
        published = match[1] if match else date_hint
    date = timestamp(published)
    summary = meta(soup, "og:description", "description")
    if not summary:
        paragraph = soup.select_one("article p")
        summary = paragraph.get_text(" ", strip=True) if paragraph else ""
    if title and date and summary:
        body = " ".join(p.get_text(" ", strip=True) for p in soup.select("article p")[:12])
        body = re.sub(r"\s+", " ", body).strip()
        references = []
        for tag in soup.select("article a[href], main a[href]"):
            link = urljoin(url, tag["href"])
            parts = urlsplit(link)
            host = parts.hostname or ""
            if parts.scheme == "https" and host != urlsplit(url).hostname and host.endswith((".gov.br", ".jus.br", ".leg.br")):
                references.append(canonical(link))
        return {"titulo": title, "resumo": summary.strip()[:420], "data": date.isoformat(),
                "fonte": name, "link": url, "links_oficiais_citados": list(dict.fromkeys(references))[:5], "corpo_disponivel": len(body) >= 80, "contexto_artigo": body[:4200]}


async def source(crawler, client, name, url, now):
    home = await page(crawler, url)
    if home is None:
        print(f"{name}: página indisponível ou limitada por robots.txt")
        return []

    host = urlsplit(url).hostname.removeprefix("www.")
    candidates = {}
    for feed in home.select('link[type="application/rss+xml"], link[type="application/atom+xml"]')[:2]:
        feed_url = urljoin(url, feed.get("href", ""))
        if urlsplit(feed_url).hostname not in {host, f"www.{host}"}:
            continue
        robots = crawler.robots_parser
        try:
            if not await robots.can_fetch(feed_url, "GiroDoMengao"):
                continue
            response = await client.get(feed_url)
            response.raise_for_status()
        except httpx.HTTPError:
            continue
        for item in feedparser.parse(response.content).entries[:35]:
            link = item.get("link")
            published = item.get("published")
            date = timestamp(published)
            if link and date and now - timedelta(hours=24) <= date <= now:
                candidates[canonical(link)] = published

    for anchor in home.select("h2 a[href], h3 a[href], a[href]:has(h2), a[href]:has(h3), article a[href]"):
        link = canonical(urljoin(url, anchor["href"]))
        parts = urlsplit(link)
        if parts.scheme == "https" and parts.hostname in {host, f"www.{host}"} and bool(parts.path.strip("/")):
            candidates.setdefault(link, None)

    async def read_article(link, published):
        if urlsplit(link).hostname not in {host, f"www.{host}"}:
            return None
        soup = await page(crawler, link)
        item = extract(soup, link, name, published) if soup else None
        if item and now - timedelta(hours=24) <= timestamp(item["data"]) <= now:
            return item
        return None

    items = []
    pending = list(candidates.items())[:8]
    for index in range(0, len(pending), 4):
        batch = await asyncio.gather(*(read_article(*entry) for entry in pending[index:index + 4]), return_exceptions=True)
        items.extend(item for item in batch if isinstance(item, dict))
    print(f"{name}: {len(items)} matérias nas últimas 24 horas")
    return items


