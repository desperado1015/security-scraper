"""
보안 뉴스 스크래퍼 (Security News Scraper)
- KISA, 개인정보보호위원회, 보안뉴스 등 주요 보안 사이트 스크랩
- JSON 설정 파일 기반 사이트 관리 (추가/수정/삭제)
- 15분 자동 재수집
"""

import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import os
import sys
import json
import time
import re
import threading
import webbrowser
import tkinter as tk
from tkinter import ttk, messagebox

# ── 설정 ──────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}

TIMEOUT = 15
MAX_ITEMS = 15
AUTO_REFRESH_SEC = 15 * 60  # 15분

# ── 색상 테마 ──────────────────────────────────────────────────────────

COLORS = {
    "bg": "#1e1e2e",
    "bg_light": "#2a2a3e",
    "bg_card": "#313145",
    "fg": "#cdd6f4",
    "fg_dim": "#6c7086",
    "accent": "#89b4fa",
    "accent2": "#a6e3a1",
    "warning": "#f9e2af",
    "error": "#f38ba8",
    "border": "#45475a",
    "hover": "#3a3a50",
    "success": "#a6e3a1",
}

# ── 기본 사이트 설정 ──────────────────────────────────────────────────

DEFAULT_SITES = [
    {
        "name": "KISA 보호나라",
        "category": "보안공지",
        "url": "https://www.boho.or.kr/kr/bbs/list.do?bbsId=B0000133&menuNo=205020",
        "base_url": "https://www.boho.or.kr",
        "type": "table",
        "row_selector": "table tbody tr",
        "title_selector": "td:nth-child(2) a",
        "date_selector": "td:nth-child(5)",
        "link_attr": "href",
    },
    {
        "name": "KISA 보호나라",
        "category": "취약점 정보",
        "url": "https://www.boho.or.kr/kr/bbs/list.do?bbsId=B0000134&menuNo=205021",
        "base_url": "https://www.boho.or.kr",
        "type": "table",
        "row_selector": "table tbody tr",
        "title_selector": "td:nth-child(2) a",
        "date_selector": "td:last-child",
        "link_attr": "href",
    },
    {
        "name": "KISA 보호나라",
        "category": "공지사항",
        "url": "https://www.boho.or.kr/kr/bbs/list.do?bbsId=B0000132&menuNo=205065",
        "base_url": "https://www.boho.or.kr",
        "type": "table",
        "row_selector": "table tbody tr",
        "title_selector": "td:nth-child(2) a",
        "date_selector": "td:nth-child(5)",
        "link_attr": "href",
    },
    {
        "name": "개인정보보호위원회",
        "category": "자료실",
        "url": "https://www.pipc.go.kr/np/cop/bbs/selectBoardList.do?bbsId=BS217&mCode=C020010000",
        "base_url": "https://www.pipc.go.kr",
        "type": "table",
        "row_selector": "table tbody tr",
        "title_selector": "a[href*='selectBoardArticle']",
        "date_selector": "td:nth-child(4)",
        "link_attr": "href",
    },
    {
        "name": "보안뉴스",
        "category": "최신뉴스",
        "url": "https://www.boannews.com/media/t_list.asp",
        "base_url": "https://www.boannews.com",
        "type": "boannews",
        "encoding": "euc-kr",
    },
    {
        "name": "데일리시큐",
        "category": "보안뉴스",
        "url": "https://www.dailysecu.com/news/articleList.html?sc_section_code=S1N1",
        "base_url": "https://www.dailysecu.com",
        "type": "dailysecu",
    },
]


# ── 설정 파일 관리 ────────────────────────────────────────────────────

def get_config_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_config_path():
    return os.path.join(get_config_dir(), "sites_config.json")


def load_sites():
    config_path = get_config_path()
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                sites = json.load(f)
            if isinstance(sites, list) and len(sites) > 0:
                return sites
        except (json.JSONDecodeError, IOError):
            pass
    save_sites(DEFAULT_SITES)
    return DEFAULT_SITES[:]


def save_sites(sites):
    config_path = get_config_path()
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(sites, f, ensure_ascii=False, indent=2)


# ── 스크래핑 함수 ──────────────────────────────────────────────────────

_session = requests.Session()
_session.headers.update(HEADERS)


def fetch_page(url, encoding=None):
    try:
        resp = _session.get(url, timeout=TIMEOUT, verify=False)
        if encoding:
            resp.encoding = encoding
        else:
            content_type = resp.headers.get("Content-Type", "")
            if "charset" not in content_type.lower():
                resp.encoding = resp.apparent_encoding
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "lxml"), None
    except requests.exceptions.ConnectionError as e:
        return None, f"연결 실패: {e}"
    except requests.exceptions.Timeout:
        return None, f"시간 초과 ({TIMEOUT}초)"
    except requests.exceptions.HTTPError as e:
        return None, f"HTTP 오류: {e.response.status_code} {e.response.reason}"
    except requests.exceptions.RequestException as e:
        return None, f"요청 오류: {e}"


def scrape_table(site):
    soup, err = fetch_page(site["url"])
    if not soup:
        return [], err or "페이지 파싱 실패"

    items = []
    rows = soup.select(site["row_selector"])

    if not rows:
        return [], f"게시물 목록을 찾을 수 없음 (selector: {site['row_selector']})"

    for row in rows[:MAX_ITEMS]:
        try:
            title_el = None
            for sel in site["title_selector"].split(", "):
                title_el = row.select_one(sel.strip())
                if title_el:
                    break
            if not title_el:
                continue
            title = re.sub(r"\s+", " ", title_el.get_text(strip=True))
            if not title:
                continue
            link = title_el.get(site.get("link_attr", "href"), "")
            if link and not link.startswith("http"):
                if link.startswith("/"):
                    link = site["base_url"] + link
                else:
                    link = site["base_url"] + "/" + link
            date_text = ""
            date_el = row.select_one(site["date_selector"])
            if date_el:
                date_text = date_el.get_text(strip=True)
            items.append({"title": title, "link": link, "date": date_text})
        except Exception:
            continue

    if not items:
        return [], f"게시물 파싱 실패 (rows: {len(rows)}개 발견, 제목 추출 0건)"
    return items, None


def scrape_boannews(site):
    soup, err = fetch_page(site["url"], encoding=site.get("encoding"))
    if not soup:
        return [], err or "페이지 파싱 실패"

    items = []
    seen_links = set()
    news_links = soup.select("a[href*='view.asp?idx=']")
    if not news_links:
        return [], "뉴스 링크를 찾을 수 없음"

    for a_tag in news_links:
        link = a_tag.get("href", "")
        idx_match = re.search(r"idx=(\d+)", link)
        if not idx_match or idx_match.group(1) in seen_links:
            continue
        title = a_tag.get_text(strip=True)
        if not title or len(title) < 10 or len(title) > 200:
            continue
        seen_links.add(idx_match.group(1))
        if not link.startswith("http"):
            link = site["base_url"] + "/" + link.lstrip("/")
        date_text = ""
        parent = a_tag.find_parent(["li", "div", "td", "dl"])
        if parent:
            text = parent.get_text()
            date_match = re.search(r"\d{4}[년.-]\s*\d{1,2}[월.-]\s*\d{1,2}", text)
            if date_match:
                date_text = date_match.group()
        items.append({"title": title, "link": link, "date": date_text})
        if len(items) >= MAX_ITEMS:
            break
    return items, None


def scrape_dailysecu(site):
    soup, err = fetch_page(site["url"])
    if not soup:
        return [], err or "페이지 파싱 실패"

    items = []
    articles = soup.select(".article-list-content li, .type2 li, li.item")
    if not articles:
        articles_links = soup.select("a[href*='articleView.html?idxno=']")
        seen = set()
        for a_tag in articles_links:
            title = a_tag.get_text(strip=True)
            if not title or len(title) < 5 or title in seen:
                continue
            seen.add(title)
            link = a_tag.get("href", "")
            if not link.startswith("http"):
                link = site["base_url"] + "/" + link.lstrip("/")
            items.append({"title": title, "link": link, "date": ""})
            if len(items) >= MAX_ITEMS:
                break
        if not items:
            return [], "기사 목록을 찾을 수 없음 (403 차단 또는 구조 변경)"
        return items, None

    for article in articles[:MAX_ITEMS]:
        try:
            a_tag = article.select_one("a.links, .titles a, a[href*='articleView']")
            if not a_tag:
                continue
            title = a_tag.get_text(strip=True)
            link = a_tag.get("href", "")
            if not link.startswith("http"):
                link = site["base_url"] + "/" + link.lstrip("/")
            date_el = article.select_one(".byline em, .list-dated")
            date_text = date_el.get_text(strip=True) if date_el else ""
            items.append({"title": title, "link": link, "date": date_text})
        except Exception:
            continue
    return items, None


def scrape_asec(site):
    api_url = "https://asec.ahnlab.com/ko/wp-json/wp/v2/posts?per_page=15&_fields=title,link,date"
    api_err = None
    try:
        resp = _session.get(api_url, timeout=TIMEOUT, verify=False)
        resp.raise_for_status()
        posts = resp.json()
        items = []
        for post in posts:
            title = BeautifulSoup(post["title"]["rendered"], "lxml").get_text(strip=True)
            date_text = post["date"][:10]
            items.append({"title": title, "link": post["link"], "date": date_text})
        if items:
            return items, None
    except Exception as e:
        api_err = str(e)

    soup, err = fetch_page(site["url"])
    if not soup:
        return [], f"API 오류: {api_err or 'unknown'} / HTML 오류: {err}"
    items = []
    posts = soup.select(".post-block-item, article.post")
    for post in posts[:MAX_ITEMS]:
        a_tag = post.select_one("h3 a, .post-title a, h2 a")
        if not a_tag:
            continue
        title = a_tag.get_text(strip=True)
        link = a_tag.get("href", "")
        date_el = post.select_one(".slider-meta-date, .post-date, time")
        date_text = date_el.get_text(strip=True) if date_el else ""
        items.append({"title": title, "link": link, "date": date_text})
    if not items:
        return [], f"API/HTML 모두 실패 (API: {api_err or 'N/A'})"
    return items, None


def scrape_fsc(site):
    """금융위원회 전용 스크래퍼 (ul li > div.inner 구조)"""
    soup, err = fetch_page(site["url"])
    if not soup:
        return [], err or "페이지 파싱 실패"

    board = soup.select_one("div.board-wrap")
    if not board:
        return [], "게시판 영역(div.board-wrap)을 찾을 수 없음"

    items = []
    for li in board.select("ul li")[:MAX_ITEMS]:
        try:
            a_tag = li.select_one("a[href]")
            if not a_tag:
                continue

            # 제목: div.cont 내 텍스트 또는 a 태그 텍스트
            cont = li.select_one("div.cont")
            title = cont.get_text(strip=True) if cont else a_tag.get_text(strip=True)
            title = re.sub(r"\s+", " ", title)
            # 담당부서/전화번호 등 부가정보 제거
            for suffix in ["담당부서", "전화번호"]:
                idx = title.find(suffix)
                if idx > 0:
                    title = title[:idx].strip()
            if not title:
                continue

            link = a_tag.get("href", "")
            if link and not link.startswith("http"):
                link = site["base_url"] + link

            date_el = li.select_one("div.day")
            date_text = date_el.get_text(strip=True) if date_el else ""

            items.append({"title": title, "link": link, "date": date_text})
        except Exception:
            continue

    if not items:
        return [], "게시물 파싱 실패"
    return items, None


def scrape_ismsp(site):
    """ISMS-P 전용 스크래퍼 (div.tbody > div.tr_group 구조, onclick 링크)"""
    soup, err = fetch_page(site["url"])
    if not soup:
        return [], err or "페이지 파싱 실패"

    tbody = soup.select_one("div.tbody")
    if not tbody:
        return [], "게시판 영역(div.tbody)을 찾을 수 없음"

    items = []
    for row in tbody.select("div.tr_group")[:MAX_ITEMS]:
        try:
            # 제목: onclick 또는 href에 fn_goView가 있는 요소
            title_el = row.select_one("[onclick*='fn_goView']")
            if not title_el:
                title_el = row.select_one("a[href*='fn_goView']")
            if not title_el:
                continue

            title = re.sub(r"\s+", " ", title_el.get_text(strip=True))
            if not title or len(title) < 3:
                continue

            # 링크: onclick 또는 href에서 ID 추출
            attr_text = title_el.get("onclick", "") or title_el.get("href", "")
            id_match = re.search(r"fn_goView\('([^']+)'\)", attr_text)
            if id_match:
                ntc_id = id_match.group(1)
                # URL 경로에서 info 페이지 유추: List → Info
                list_path = site["url"].split("?")[0]
                info_path = list_path.replace("List.do", "Info.do")
                # 파라미터명 유추: ntcMtrid 또는 rcsrmId 등
                param_name = "ntcMtrid"
                if "rcsrm" in list_path.lower():
                    param_name = "rcsrmId"
                elif "ntc" in list_path.lower():
                    param_name = "ntcMtrid"
                link = f"{site['base_url']}{info_path.replace(site['base_url'], '')}?{param_name}={ntc_id}"
            else:
                link = ""

            # 날짜: tr_group 내에서 날짜 패턴 찾기
            date_text = ""
            for el in row.select("div.td, span, div"):
                t = el.get_text(strip=True)
                m = re.search(r"\d{4}-\d{2}-\d{2}", t)
                if m:
                    date_text = m.group()
                    break

            items.append({"title": title, "link": link, "date": date_text})
        except Exception:
            continue

    if not items:
        return [], "게시물 파싱 실패"
    return items, None


def scrape_egov(site):
    """eGovFrame 인라인 JS 방식 (과기정통부 등 - td_NTT_SJ_N 패턴)"""
    try:
        resp = _session.get(site["url"], timeout=TIMEOUT, verify=False)
        resp.raise_for_status()
        # eGovFrame 사이트는 대부분 UTF-8
        text = resp.content.decode("utf-8", errors="replace")
    except Exception as e:
        return [], f"요청 실패: {e}"

    # fn_detail(ID)에서 게시물 ID 추출
    detail_ids = []
    seen = set()
    for m in re.finditer(r'fn_detail\((\d+)\)', text):
        aid = m.group(1)
        if aid not in seen:
            seen.add(aid)
            detail_ids.append(aid)

    if not detail_ids:
        return [], "게시물 ID(fn_detail)를 찾을 수 없음"

    # 인라인 JS에서 제목 추출: unescape('TITLE') 패턴
    titles = []
    for m in re.finditer(r"sHtml\+= unescape\('([^']+)'\);\s*\n?\s*sHtml\+= newHtml;", text):
        titles.append(m.group(1))

    # 날짜 추출: 주석이 아닌 마지막 html('DATE') 호출
    dates = {}
    for m in re.finditer(r"^\s*\$\('#td_'\+'REG_DT'\+'_(\d+)'\)\.html\('([^']+)'\);", text, re.MULTILINE):
        idx = int(m.group(1))
        val = m.group(2).strip()
        if val:
            dates[idx] = val

    items = []
    base_url = site.get("base_url", "")

    # URL에서 mPid, mId 파라미터 추출
    from urllib.parse import urlparse, parse_qs
    parsed_url = urlparse(site["url"])
    params = parse_qs(parsed_url.query)
    m_pid = params.get("mPid", [""])[0]
    m_id = params.get("mId", [""])[0]
    s_code = params.get("sCode", ["user"])[0]

    for i, aid in enumerate(detail_ids[:MAX_ITEMS]):
        title = titles[i] if i < len(titles) else ""
        if not title:
            continue
        title = re.sub(r"\s+", " ", title).strip()
        link = f"{base_url}/bbs/view.do?sCode={s_code}&mPid={m_pid}&mId={m_id}&nttSeqNo={aid}"
        date_text = dates.get(i, "")
        # "Mar 12, 2026" → "2026-03-12"
        if date_text and re.match(r'[A-Za-z]', date_text):
            try:
                dt = datetime.strptime(date_text, "%b %d, %Y")
                date_text = dt.strftime("%Y-%m-%d")
            except Exception:
                pass
        items.append({"title": title, "link": link, "date": date_text})

    if not items:
        return [], "인라인 JS에서 게시물 파싱 실패"
    return items, None


def scrape_rss(site):
    """RSS/Atom 피드 파싱"""
    try:
        resp = _session.get(site["url"], timeout=TIMEOUT, verify=False)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.content, "xml")
    except Exception as e:
        return [], f"RSS 피드 요청 실패: {e}"

    items = []
    # RSS 2.0: <item>, Atom: <entry>
    entries = soup.select("item") or soup.select("entry")
    if not entries:
        return [], "RSS 항목(item/entry)을 찾을 수 없음"

    for entry in entries[:MAX_ITEMS]:
        try:
            title_el = entry.find("title")
            title = title_el.get_text(strip=True) if title_el else ""
            if not title:
                continue

            # 링크: RSS <link>, Atom <link href="">
            link_el = entry.find("link")
            if link_el:
                link = link_el.get("href") or link_el.get_text(strip=True)
            else:
                link = ""

            # 날짜: pubDate(RSS) / published or updated(Atom)
            date_el = entry.find("pubDate") or entry.find("published") or entry.find("updated") or entry.find("dc:date")
            date_text = ""
            if date_el:
                raw = date_el.get_text(strip=True)
                m = re.search(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", raw)
                if m:
                    date_text = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
                else:
                    # RFC 2822: "Mon, 10 Mar 2026 09:00:00 +0900"
                    try:
                        from email.utils import parsedate_to_datetime
                        dt = parsedate_to_datetime(raw)
                        date_text = dt.strftime("%Y-%m-%d")
                    except Exception:
                        date_text = raw[:10]

            items.append({"title": title, "link": link, "date": date_text})
        except Exception:
            continue

    if not items:
        return [], "RSS 항목 파싱 실패"
    return items, None


def scrape_json_api(site):
    """범용 JSON API 파싱 (eGovFrame 등)"""
    try:
        resp = _session.get(site["url"], headers={"Accept": "application/json"},
                            timeout=TIMEOUT, verify=False)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return [], f"JSON API 요청 실패: {e}"

    # 결과 리스트 자동 탐지: 최상위 list이거나 resultList, data, items, list, rows 등
    result_list = None
    if isinstance(data, list):
        result_list = data
    elif isinstance(data, dict):
        for key in ["resultList", "data", "items", "list", "rows", "result", "contents", "boardList"]:
            if key in data and isinstance(data[key], list):
                result_list = data[key]
                break
        if not result_list:
            # 중첩 dict에서 첫 번째 list 찾기
            for v in data.values():
                if isinstance(v, dict):
                    for vv in v.values():
                        if isinstance(vv, list) and len(vv) > 0:
                            result_list = vv
                            break
                if result_list:
                    break

    if not result_list:
        return [], "JSON 응답에서 게시물 목록을 찾을 수 없음"

    items = []
    # 제목/링크/날짜 필드명 자동 탐지
    title_keys = ["title", "nttSj", "sj", "bbsSj", "subject", "articleTitle", "postTitle", "name"]
    link_keys = ["link", "url", "href", "detailUrl", "articleUrl"]
    date_keys = ["date", "frstRegisterPnttm", "registDt", "regDt", "createDt", "createdAt",
                 "publishDate", "pubDate", "writeDt", "nttCn"]
    id_keys = ["nttId", "bbsId", "articleId", "id", "seq", "idx", "boardSeq"]

    for row in result_list[:MAX_ITEMS]:
        if not isinstance(row, dict):
            continue
        title = ""
        for k in title_keys:
            if k in row and row[k]:
                title = str(row[k]).strip()
                break
        if not title:
            continue

        link = ""
        for k in link_keys:
            if k in row and row[k]:
                link = str(row[k]).strip()
                if link and not link.startswith("http"):
                    link = site.get("base_url", "") + link
                break

        date_text = ""
        for k in date_keys:
            if k in row and row[k]:
                raw = str(row[k])
                m = re.search(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", raw)
                if m:
                    date_text = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
                else:
                    date_text = raw[:10]
                break

        items.append({"title": title, "link": link, "date": date_text})

    if not items:
        return [], "JSON 항목 파싱 실패"
    return items, None


def scrape_dl_list(site):
    """dl/dt/dd 정의 목록 게시판 파싱"""
    soup, err = fetch_page(site["url"])
    if not soup:
        return [], err or "페이지 파싱 실패"

    items = []
    dl_items = soup.select("dl")
    if not dl_items:
        return [], "dl 목록을 찾을 수 없음"

    for dl in dl_items[:MAX_ITEMS]:
        try:
            dt = dl.select_one("dt")
            if not dt:
                continue
            a_tag = dt.select_one("a") or dt
            title = re.sub(r"\s+", " ", a_tag.get_text(strip=True))
            if not title or len(title) < 3:
                continue

            link = ""
            if a_tag.name == "a":
                link = a_tag.get("href", "")
                if link and not link.startswith("http"):
                    link = site.get("base_url", "") + ("" if link.startswith("/") else "/") + link

            date_text = ""
            for dd in dl.select("dd"):
                text = dd.get_text(strip=True)
                m = re.search(r"\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}", text)
                if m:
                    date_text = m.group()
                    break

            items.append({"title": title, "link": link, "date": date_text})
        except Exception:
            continue

    if not items:
        return [], "dl 항목 파싱 실패"
    return items, None


def scrape_fsec(site):
    """금융보안원 전용 스크래퍼 (JSON POST API)"""
    from html import unescape as html_unescape
    # URL에서 menuNo 추출: /bbs/66 → 66
    menu_no = site["url"].rstrip("/").rsplit("/", 1)[-1]
    try:
        resp = _session.post(
            f"{site['base_url']}/bbs/list",
            json={"menuNo": menu_no, "pagingSearchDto": {"pageIndex": 1, "pageSize": MAX_ITEMS}},
            timeout=TIMEOUT, verify=False)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return [], f"API 요청 실패: {e}"

    if data.get("resultCode") != "00" or not data.get("resultData"):
        return [], f"API 응답 오류: {data.get('resultCode', 'unknown')}"

    items = []
    for row in data["resultData"][:MAX_ITEMS]:
        title = html_unescape(row.get("title", "")).strip()
        if not title:
            continue
        bbs_no = row.get("bbsNo", "")
        link = f"{site['base_url']}/bbs/{menu_no}/{bbs_no}" if bbs_no else ""
        date_text = row.get("regDate", "")
        items.append({"title": title, "link": link, "date": date_text})

    if not items:
        return [], "게시물 파싱 실패"
    return items, None


def scrape_news_link(site):
    """범용 뉴스 사이트 스크래퍼 — a[href] 링크 패턴 기반 추출
    site에 link_pattern(정규식)을 지정하면 해당 패턴의 링크만 추출.
    container_selector가 있으면 해당 영역 안에서만 탐색."""
    soup, err = fetch_page(site["url"])
    if not soup:
        return [], err or "페이지 파싱 실패"

    link_pattern = site.get("link_pattern", r"/view/|/article|/news/")
    container_sel = site.get("container_selector", "")
    base = soup if not container_sel else (soup.select_one(container_sel) or soup)

    seen_links = set()
    items = []
    for a_tag in base.select("a[href]"):
        href = a_tag.get("href", "")
        if not re.search(link_pattern, href):
            continue
        title = re.sub(r"\s+", " ", a_tag.get_text(strip=True))
        if not title or len(title) < 10 or title in seen_links:
            continue
        seen_links.add(title)

        link = href
        if link and not link.startswith("http"):
            link = site["base_url"] + ("" if link.startswith("/") else "/") + link

        # 날짜: 부모/형제 요소에서 탐색
        date_text = ""
        parent = a_tag.find_parent(["li", "div", "dl", "article", "section"])
        if parent:
            for el in parent.select("span, time, em, .date, .time, .byline"):
                t = el.get_text(strip=True)
                m = re.search(r"\d{4}[.\-/]\s*\d{1,2}[.\-/]\s*\d{1,2}", t)
                if m:
                    date_text = m.group()
                    break

        # 폴백: URL에서 날짜 추출 (20260312... 패턴)
        if not date_text:
            url_date = re.search(r"/(\d{4})(\d{2})(\d{2})\d{4,}", href)
            if url_date:
                date_text = f"{url_date.group(1)}-{url_date.group(2)}-{url_date.group(3)}"

        items.append({"title": title, "link": link, "date": date_text})
        if len(items) >= MAX_ITEMS:
            break

    if not items:
        return [], f"기사 링크를 찾을 수 없음 (pattern: {link_pattern})"
    return items, None


SCRAPER_MAP = {
    "table": scrape_table,
    "boannews": scrape_boannews,
    "dailysecu": scrape_dailysecu,
    "asec": scrape_asec,
    "fsc": scrape_fsc,
    "ismsp": scrape_ismsp,
    "rss": scrape_rss,
    "json_api": scrape_json_api,
    "dl_list": scrape_dl_list,
    "egov": scrape_egov,
    "news_link": scrape_news_link,
    "fsec": scrape_fsec,
}


def parse_date(date_str):
    if not date_str:
        return "0000-00-00"
    s = date_str.strip()
    m = re.search(r"(\d{4})[년.\-/]\s*(\d{1,2})[월.\-/]\s*(\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"(\d{1,2})[.\-/](\d{1,2})", s)
    if m:
        return f"9999-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return "0000-00-00"


def sort_items_by_date(items):
    return sorted(items, key=lambda x: parse_date(x.get("date", "")), reverse=True)


def get_output_dir():
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "output")
    else:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def save_markdown(results, today, timestamp):
    output_dir = get_output_dir()
    os.makedirs(output_dir, exist_ok=True)
    filename = os.path.join(output_dir, f"{today}_보안스크랩.md")

    md_lines = [f"# 보안 뉴스 스크랩 ({today})", f"\n> 수집 시각: {timestamp}\n"]
    total_count = 0
    success_count = 0
    fail_list = []

    for label, items in results.items():
        md_lines.append(f"\n## {label}\n")
        if not items:
            md_lines.append("*수집 실패 또는 새 게시물 없음*\n")
            fail_list.append(label)
            continue
        success_count += 1
        md_lines.append("| # | 제목 | 날짜 |")
        md_lines.append("|---|------|------|")
        for i, item in enumerate(items, 1):
            title = item["title"].replace("|", "\\|")
            link = item["link"]
            date = item["date"]
            if link:
                md_lines.append(f"| {i} | [{title}]({link}) | {date} |")
            else:
                md_lines.append(f"| {i} | {title} | {date} |")
            total_count += 1
        md_lines.append("")

    md_lines.append("\n---")
    md_lines.append(f"\n**수집 요약:** 총 {total_count}건 / {success_count}개 사이트 성공")
    if fail_list:
        md_lines.append(f"\n**수집 실패:** {', '.join(fail_list)}")

    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))
    return filename


# ══════════════════════════════════════════════════════════════════════
#  사이트 추가/수정 다이얼로그
# ══════════════════════════════════════════════════════════════════════

class SiteDialog:
    """사이트 추가/수정 다이얼로그 (edit_data가 있으면 수정 모드)"""

    SCRAPER_TYPES = [
        ("CSS선택자 테이블 파싱 (table tbody tr)", "table"),
        ("a[href] 링크 추출 (ASP 게시판)", "boannews"),
        ("article-list li 구조 (언론사)", "dailysecu"),
        ("WordPress REST API (JSON)", "asec"),
        ("ul > li > div 리스트 구조", "fsc"),
        ("onclick JS 함수 방식", "ismsp"),
        ("RSS / Atom 피드 파싱", "rss"),
        ("범용 JSON API 파싱", "json_api"),
        ("dl / dt / dd 정의 목록", "dl_list"),
        ("eGovFrame 인라인 JS (정부 사이트)", "egov"),
        ("범용 뉴스 링크 추출 (a[href] 패턴)", "news_link"),
        ("금융보안원 JSON POST API", "fsec"),
    ]

    def __init__(self, parent, edit_data=None):
        self.result = None
        self.is_edit = edit_data is not None

        title = "사이트 수정" if self.is_edit else "사이트 추가"
        btn_text = "저장" if self.is_edit else "추가"

        self.dialog = tk.Toplevel(parent)
        self.dialog.title(title)
        self.dialog.geometry("550x580")
        self.dialog.configure(bg=COLORS["bg"])
        self.dialog.resizable(False, True)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self.dialog.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 550) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 580) // 2
        self.dialog.geometry(f"+{x}+{y}")

        # ── 하단 버튼 (먼저 pack → 항상 하단 고정) ──
        btn_frame = tk.Frame(self.dialog, bg=COLORS["bg_card"], padx=25, pady=12)
        btn_frame.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Frame(self.dialog, bg=COLORS["border"], height=1).pack(side=tk.BOTTOM, fill=tk.X)

        tk.Button(btn_frame, text=btn_text, bg=COLORS["accent"], fg=COLORS["bg"],
                  font=("맑은 고딕", 11, "bold"), padx=30, pady=6, borderwidth=0,
                  cursor="hand2", command=self._on_save).pack(side=tk.RIGHT, padx=(8, 0))
        tk.Button(btn_frame, text="취소", bg=COLORS["bg_light"], fg=COLORS["fg"],
                  font=("맑은 고딕", 11), padx=30, pady=6, borderwidth=0,
                  cursor="hand2", command=self._close_dialog).pack(side=tk.RIGHT)

        # ── 본문 (스크롤 가능) ──
        container = tk.Frame(self.dialog, bg=COLORS["bg"])
        container.pack(fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(container, bg=COLORS["bg"], highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient=tk.VERTICAL, command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        main = tk.Frame(canvas, bg=COLORS["bg"], padx=25, pady=20)
        canvas_window = canvas.create_window((0, 0), window=main, anchor=tk.NW)

        def _on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event):
            canvas.itemconfig(canvas_window, width=event.width)

        main.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        # 마우스 휠 스크롤
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        self.dialog.protocol("WM_DELETE_WINDOW", self._close_dialog)

        tk.Label(main, text=title, bg=COLORS["bg"],
                 fg=COLORS["accent"], font=("맑은 고딕", 14, "bold")).pack(anchor=tk.W, pady=(0, 15))

        self.entries = {}
        fields = [
            ("name", "사이트 이름", "예: KISA 보호나라"),
            ("category", "카테고리", "예: 보안공지"),
            ("url", "URL (게시판 주소)", "https://..."),
            ("base_url", "기본 URL (도메인)", "예: https://www.boho.or.kr"),
        ]

        for key, label, placeholder in fields:
            tk.Label(main, text=label, bg=COLORS["bg"],
                     fg=COLORS["fg"], font=("맑은 고딕", 10)).pack(anchor=tk.W, pady=(8, 2))
            entry = tk.Entry(main, bg=COLORS["bg_light"], fg=COLORS["fg"],
                             insertbackground=COLORS["fg"], font=("맑은 고딕", 10),
                             borderwidth=1, relief=tk.SOLID)
            entry.pack(fill=tk.X, ipady=4)

            # 수정 모드: 기존 값 채우기 / 추가 모드: placeholder
            if edit_data and edit_data.get(key):
                entry.insert(0, edit_data[key])
            else:
                entry.insert(0, placeholder)
                entry.config(fg=COLORS["fg_dim"])
                entry.bind("<FocusIn>", lambda e, ent=entry, ph=placeholder: self._on_focus_in(ent, ph))
                entry.bind("<FocusOut>", lambda e, ent=entry, ph=placeholder: self._on_focus_out(ent, ph))
            self.entries[key] = entry

        # URL 입력 시 자동 타입 감지 바인딩
        self.entries["url"].bind("<FocusOut>", lambda e: self._auto_detect_type(), add="+")

        # 스크래퍼 타입
        self.type_label = tk.Label(main, text="스크래퍼 타입", bg=COLORS["bg"],
                 fg=COLORS["fg"], font=("맑은 고딕", 10))
        self.type_label.pack(anchor=tk.W, pady=(8, 2))

        self.detect_hint = tk.Label(main, text="", bg=COLORS["bg"],
                 fg=COLORS["accent2"], font=("맑은 고딕", 8))
        self.detect_hint.pack(anchor=tk.W)

        default_type = edit_data.get("type", "table") if edit_data else "table"
        self.type_var = tk.StringVar(value=default_type)
        type_frame = tk.Frame(main, bg=COLORS["bg"])
        type_frame.pack(fill=tk.X)

        for display, value in self.SCRAPER_TYPES:
            tk.Radiobutton(type_frame, text=display, variable=self.type_var, value=value,
                           bg=COLORS["bg"], fg=COLORS["fg"], selectcolor=COLORS["bg_light"],
                           activebackground=COLORS["bg"], activeforeground=COLORS["accent"],
                           font=("맑은 고딕", 9)).pack(anchor=tk.W)

        # CSS 선택자
        selector_frame = tk.Frame(main, bg=COLORS["bg"])
        selector_frame.pack(fill=tk.X, pady=(8, 0))
        tk.Label(selector_frame, text="CSS 선택자 (table 타입만, 비워두면 기본값 사용)",
                 bg=COLORS["bg"], fg=COLORS["fg_dim"], font=("맑은 고딕", 9)).pack(anchor=tk.W)

        sel_inner = tk.Frame(selector_frame, bg=COLORS["bg"])
        sel_inner.pack(fill=tk.X, pady=(2, 0))

        for key, label, default in [
            ("row_selector", "행:", "table tbody tr"),
            ("title_selector", "제목:", "td a"),
            ("date_selector", "날짜:", "td:nth-child(4)"),
        ]:
            row = tk.Frame(sel_inner, bg=COLORS["bg"])
            row.pack(fill=tk.X, pady=1)
            tk.Label(row, text=label, bg=COLORS["bg"], fg=COLORS["fg_dim"],
                     font=("맑은 고딕", 9), width=5, anchor=tk.E).pack(side=tk.LEFT)
            entry = tk.Entry(row, bg=COLORS["bg_light"], fg=COLORS["fg"],
                             insertbackground=COLORS["fg"], font=("맑은 고딕", 9),
                             borderwidth=1, relief=tk.SOLID)
            entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0), ipady=2)
            val = edit_data.get(key, default) if edit_data else default
            entry.insert(0, val)
            self.entries[key] = entry

    # ── URL 자동 타입 감지 ──

    URL_TYPE_RULES = [
        # 도메인 기반 매칭
        (r"boannews\.com", "boannews"),
        (r"dailysecu\.com", "dailysecu"),
        (r"asec\.ahnlab\.com", "asec"),
        (r"fsc\.go\.kr", "fsc"),
        (r"isms-p\.or\.kr", "ismsp"),
        (r"msit\.go\.kr", "egov"),
        (r"zdnet\.co\.kr", "news_link"),
        (r"etnews\.com", "news_link"),
        (r"ddaily\.co\.kr", "news_link"),
        (r"inews24\.com", "news_link"),
        (r"fsec\.or\.kr", "fsec"),
        # URL 패턴 기반 매칭
        (r"/rss[./]|/feed[./]|/atom[./]|rssFeed|\.rss$|\.xml$|/rss$|/feed$", "rss"),
        (r"/wp-json/|/wp/v2/", "asec"),
        (r"/api/|resultType=json|\.json$|/json[./]", "json_api"),
        (r"view\.asp\?", "boannews"),
        (r"articleView\.html\?", "dailysecu"),
        (r"fn_goView|onclick.*goView", "ismsp"),
    ]

    def _auto_detect_type(self):
        """URL 입력값을 기반으로 스크래퍼 타입 자동 감지"""
        url = self.entries["url"].get().strip()
        if not url or url == "https://..." or not url.startswith("http"):
            self.detect_hint.config(text="")
            return

        detected = None
        for pattern, stype in self.URL_TYPE_RULES:
            if re.search(pattern, url, re.IGNORECASE):
                detected = stype
                break

        if detected:
            self.type_var.set(detected)
            type_name = dict((v, d) for d, v in self.SCRAPER_TYPES).get(detected, detected)
            self.detect_hint.config(text=f"자동 감지: {type_name}", fg=COLORS["accent2"])
        else:
            # 도메인/패턴 매칭 실패 시 백그라운드에서 페이지 분석
            self.detect_hint.config(text="분석 중...", fg=COLORS["fg_dim"])
            threading.Thread(target=self._detect_by_fetch, args=(url,), daemon=True).start()

    def _detect_by_fetch(self, url):
        """페이지를 실제 가져와서 구조 분석으로 타입 감지"""
        detected = "table"  # 기본값
        try:
            resp = _session.get(url, timeout=10, verify=False)
            content_type = resp.headers.get("Content-Type", "")

            # JSON 응답
            if "json" in content_type or "javascript" in content_type:
                try:
                    resp.json()
                    detected = "json_api"
                except Exception:
                    pass
            # XML/RSS 응답
            elif "xml" in content_type or "rss" in content_type or "atom" in content_type:
                detected = "rss"
            else:
                text = resp.text[:5000]
                soup = BeautifulSoup(text, "lxml")

                # RSS/Atom 체크
                if soup.find("rss") or soup.find("feed") or soup.find("channel"):
                    detected = "rss"
                # onclick JS 함수 체크
                elif soup.select("[onclick*='goView'], [onclick*='fn_go']"):
                    detected = "ismsp"
                # dl/dt/dd 구조 체크
                elif len(soup.select("dl > dt")) >= 3:
                    detected = "dl_list"
                # ul > li 리스트 구조 (board-wrap)
                elif soup.select_one("div.board-wrap") or soup.select_one("div.board_list"):
                    detected = "fsc"
                # article list 구조
                elif soup.select(".article-list-content li") or soup.select("a[href*='articleView']"):
                    detected = "dailysecu"
                # ASP view 링크
                elif soup.select("a[href*='view.asp']"):
                    detected = "boannews"
                # 기본: table
                elif soup.select("table tbody tr"):
                    detected = "table"

        except Exception:
            pass

        # UI 업데이트는 메인 스레드에서
        type_name = dict((v, d) for d, v in self.SCRAPER_TYPES).get(detected, detected)
        self.dialog.after(0, lambda: (
            self.type_var.set(detected),
            self.detect_hint.config(text=f"자동 감지: {type_name}", fg=COLORS["accent2"])
        ))

    def _close_dialog(self):
        try:
            self._canvas.unbind_all("<MouseWheel>")
        except Exception:
            pass
        self.dialog.destroy()

    def _on_focus_in(self, entry, placeholder):
        if entry.get() == placeholder:
            entry.delete(0, tk.END)
            entry.config(fg=COLORS["fg"])

    def _on_focus_out(self, entry, placeholder):
        if not entry.get().strip():
            entry.insert(0, placeholder)
            entry.config(fg=COLORS["fg_dim"])

    def _get_value(self, key, placeholder=""):
        val = self.entries[key].get().strip()
        if val == placeholder or val.startswith("예:"):
            return ""
        return val

    def _on_save(self):
        name = self._get_value("name", "예: KISA 보호나라")
        category = self._get_value("category", "예: 보안공지")
        url = self._get_value("url", "https://...")
        base_url = self._get_value("base_url", "예: https://www.boho.or.kr")

        if not name or not category or not url:
            messagebox.showwarning("입력 오류", "사이트 이름, 카테고리, URL은 필수입니다.",
                                   parent=self.dialog)
            return
        if not url.startswith("http"):
            messagebox.showwarning("입력 오류", "URL은 http:// 또는 https://로 시작해야 합니다.",
                                   parent=self.dialog)
            return
        if not base_url:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            base_url = f"{parsed.scheme}://{parsed.netloc}"

        site = {
            "name": name,
            "category": category,
            "url": url,
            "base_url": base_url,
            "type": self.type_var.get(),
        }
        if site["type"] == "table":
            site["row_selector"] = self.entries["row_selector"].get().strip() or "table tbody tr"
            site["title_selector"] = self.entries["title_selector"].get().strip() or "td a"
            site["date_selector"] = self.entries["date_selector"].get().strip() or "td:nth-child(4)"
            site["link_attr"] = "href"

        self.result = site
        self._close_dialog()


# ══════════════════════════════════════════════════════════════════════
#  GUI 애플리케이션
# ══════════════════════════════════════════════════════════════════════

class SecurityScraperApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("보안 뉴스 스크래퍼 v2.0")
        self.root.geometry("1100x780")
        self.root.minsize(900, 650)
        self.root.configure(bg=COLORS["bg"])

        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass

        self.sites = load_sites()
        self.results = {}
        self.error_logs = {}
        self.saved_file = None
        self.is_scraping = False

        # 자동 재수집 타이머
        self._countdown_remaining = 0
        self._countdown_after_id = None

        self._setup_styles()
        self._build_ui()

        self.root.after(500, self.start_scraping)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("Main.TFrame", background=COLORS["bg"])
        style.configure("Card.TFrame", background=COLORS["bg_card"])

        style.configure("Title.TLabel",
                        background=COLORS["bg"],
                        foreground=COLORS["accent"],
                        font=("맑은 고딕", 18, "bold"))
        style.configure("Subtitle.TLabel",
                        background=COLORS["bg"],
                        foreground=COLORS["fg_dim"],
                        font=("맑은 고딕", 10))
        style.configure("Status.TLabel",
                        background=COLORS["bg"],
                        foreground=COLORS["fg"],
                        font=("맑은 고딕", 10))

        style.configure("Accent.TButton",
                        background=COLORS["accent"],
                        foreground=COLORS["bg"],
                        font=("맑은 고딕", 10, "bold"),
                        padding=(15, 8))
        style.map("Accent.TButton",
                  background=[("active", COLORS["accent2"]), ("disabled", COLORS["border"])])

        style.configure("Small.TButton",
                        background=COLORS["bg_card"],
                        foreground=COLORS["fg"],
                        font=("맑은 고딕", 9),
                        padding=(8, 4))
        style.map("Small.TButton",
                  background=[("active", COLORS["hover"]), ("disabled", COLORS["border"])])

        style.configure("green.Horizontal.TProgressbar",
                        troughcolor=COLORS["bg_light"],
                        background=COLORS["accent"],
                        thickness=6)

        style.configure("Treeview",
                        background=COLORS["bg_light"],
                        foreground=COLORS["fg"],
                        fieldbackground=COLORS["bg_light"],
                        font=("맑은 고딕", 10),
                        rowheight=28)
        style.configure("Treeview.Heading",
                        background=COLORS["bg_card"],
                        foreground=COLORS["fg_dim"],
                        font=("맑은 고딕", 9, "bold"))
        style.map("Treeview",
                  background=[("selected", COLORS["accent"])],
                  foreground=[("selected", COLORS["bg"])])

    def _build_ui(self):
        main = ttk.Frame(self.root, style="Main.TFrame")
        main.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)

        # ── 헤더 ──
        header = ttk.Frame(main, style="Main.TFrame")
        header.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(header, text="보안 뉴스 스크래퍼",
                  style="Title.TLabel").pack(side=tk.LEFT)
        self.timestamp_label = ttk.Label(header, text="", style="Subtitle.TLabel")
        self.timestamp_label.pack(side=tk.RIGHT, pady=(8, 0))

        # ── 진행 상태 바 ──
        progress_frame = ttk.Frame(main, style="Main.TFrame")
        progress_frame.pack(fill=tk.X, pady=(0, 5))

        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(
            progress_frame, variable=self.progress_var,
            maximum=len(self.sites), style="green.Horizontal.TProgressbar")
        self.progress_bar.pack(fill=tk.X, ipady=2)

        self.status_label = ttk.Label(main, text="준비 중...", style="Status.TLabel")
        self.status_label.pack(fill=tk.X, pady=(2, 8))

        # ── 통계 바 ──
        stats_frame = ttk.Frame(main, style="Main.TFrame")
        stats_frame.pack(fill=tk.X, pady=(0, 8))

        self.stats_total = self._make_stat_box(stats_frame, "수집 건수", "0건")
        self.stats_success = self._make_stat_box(stats_frame, "성공 사이트", "0개")
        self.stats_fail = self._make_stat_box(stats_frame, "실패 사이트", "0개")

        # ── 사이드바 + 본문 ──
        body = ttk.Frame(main, style="Main.TFrame")
        body.pack(fill=tk.BOTH, expand=True)

        # 왼쪽: 사이트 목록
        left = ttk.Frame(body, style="Main.TFrame", width=280)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        left.pack_propagate(False)

        left_header = tk.Frame(left, bg=COLORS["bg"])
        left_header.pack(fill=tk.X, pady=(0, 5))

        tk.Label(left_header, text="수집 대상", bg=COLORS["bg"],
                 fg=COLORS["fg_dim"], font=("맑은 고딕", 10)).pack(side=tk.LEFT)

        btn_del = ttk.Button(left_header, text="삭제", style="Small.TButton",
                             command=self._remove_site)
        btn_del.pack(side=tk.RIGHT, padx=(4, 0))
        btn_add = ttk.Button(left_header, text="추가", style="Small.TButton",
                             command=self._add_site)
        btn_add.pack(side=tk.RIGHT)

        self.site_listbox = tk.Listbox(
            left, bg=COLORS["bg_light"], fg=COLORS["fg"],
            selectbackground=COLORS["accent"], selectforeground=COLORS["bg"],
            font=("맑은 고딕", 11), borderwidth=0, highlightthickness=0,
            activestyle="none")
        self.site_listbox.pack(fill=tk.BOTH, expand=True)
        self.site_listbox.bind("<<ListboxSelect>>", self._on_site_select)
        self.site_listbox.bind("<Double-Button-1>", lambda e: self._scrape_selected_site())

        # 선택 사이트 수정 버튼
        self.btn_edit_site = ttk.Button(
            left, text="선택 사이트 수정", style="Small.TButton",
            command=self._edit_selected_site)
        self.btn_edit_site.pack(fill=tk.X, pady=(5, 0))

        # 순서 변경 버튼
        order_frame = tk.Frame(left, bg=COLORS["bg"])
        order_frame.pack(fill=tk.X, pady=(3, 0))
        tk.Button(order_frame, text="▲ 위로", bg=COLORS["bg_card"], fg=COLORS["fg"],
                  font=("맑은 고딕", 9), borderwidth=0, padx=5, pady=2,
                  cursor="hand2", command=lambda: self._move_site(-1)).pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Button(order_frame, text="▼ 아래로", bg=COLORS["bg_card"], fg=COLORS["fg"],
                  font=("맑은 고딕", 9), borderwidth=0, padx=5, pady=2,
                  cursor="hand2", command=lambda: self._move_site(1)).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self._refresh_site_list()

        # 오른쪽: 뉴스 목록
        right = ttk.Frame(body, style="Main.TFrame")
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.section_label = tk.Label(
            right, text="사이트를 선택하세요", bg=COLORS["bg"],
            fg=COLORS["fg_dim"], font=("맑은 고딕", 11), anchor=tk.W)
        self.section_label.pack(fill=tk.X, pady=(0, 5))

        tree_frame = ttk.Frame(right, style="Main.TFrame")
        tree_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("num", "title", "date")
        self.tree = ttk.Treeview(tree_frame, columns=columns,
                                 show="headings", selectmode="browse")
        self.tree.heading("num", text="#")
        self.tree.heading("title", text="제목")
        self.tree.heading("date", text="날짜")
        self.tree.column("num", width=40, minwidth=40, stretch=False, anchor=tk.CENTER)
        self.tree.column("title", width=600, minwidth=200)
        self.tree.column("date", width=120, minwidth=80, stretch=False, anchor=tk.CENTER)

        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<Double-1>", self._on_item_double_click)
        self.tree.tag_configure("recent", foreground=COLORS["warning"],
                                font=("맑은 고딕", 10, "bold"))
        self._item_links = {}

        # 에러 로그 패널
        self.error_frame = tk.Frame(right, bg=COLORS["bg_light"])
        self.error_text = tk.Text(
            self.error_frame, bg=COLORS["bg_light"], fg=COLORS["error"],
            font=("Consolas", 10), wrap=tk.WORD, borderwidth=0,
            highlightthickness=0, padx=15, pady=15, state=tk.DISABLED)
        self.error_text.pack(fill=tk.BOTH, expand=True)

        # ── 하단 버튼 ──
        bottom = ttk.Frame(main, style="Main.TFrame")
        bottom.pack(fill=tk.X, pady=(10, 0))

        self.btn_rescrape = ttk.Button(
            bottom, text="다시 수집", style="Accent.TButton",
            command=self._manual_scrape)
        self.btn_rescrape.pack(side=tk.LEFT)
        self.btn_rescrape.state(["disabled"])

        self.btn_open_file = ttk.Button(
            bottom, text="MD파일 열기", style="Accent.TButton",
            command=self._open_saved_file)
        self.btn_open_file.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_open_file.state(["disabled"])

        self.btn_open_folder = ttk.Button(
            bottom, text="폴더 열기", style="Accent.TButton",
            command=self._open_folder)
        self.btn_open_folder.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_open_folder.state(["disabled"])

        # 카운트다운 + 힌트
        right_info = tk.Frame(bottom, bg=COLORS["bg"])
        right_info.pack(side=tk.RIGHT)

        self.countdown_label = tk.Label(
            right_info, text="", bg=COLORS["bg"],
            fg=COLORS["warning"], font=("맑은 고딕", 10, "bold"))
        self.countdown_label.pack(anchor=tk.E)

        tk.Label(right_info, text="사이트 더블클릭 = 재수집 / 항목 더블클릭 = 브라우저",
                 bg=COLORS["bg"], fg=COLORS["fg_dim"],
                 font=("맑은 고딕", 9)).pack(anchor=tk.E)

    def _refresh_site_list(self):
        self.site_listbox.delete(0, tk.END)
        self.site_labels = []
        for site in self.sites:
            label = f"{site['name']} - {site['category']}"
            self.site_labels.append(label)
            self.site_listbox.insert(tk.END, f"  ○  {label}")

    def _move_site(self, direction):
        """사이트 순서 변경 (direction: -1=위로, 1=아래로)"""
        sel = self.site_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= len(self.sites):
            return
        self.sites[idx], self.sites[new_idx] = self.sites[new_idx], self.sites[idx]
        save_sites(self.sites)
        self._refresh_site_list()
        self.site_listbox.selection_set(new_idx)
        self.site_listbox.see(new_idx)

    # ── 사이트 관리 ──

    def _add_site(self):
        if self.is_scraping:
            messagebox.showinfo("알림", "수집 중에는 사이트를 추가할 수 없습니다.", parent=self.root)
            return
        dialog = SiteDialog(self.root)
        self.root.wait_window(dialog.dialog)
        if dialog.result:
            self.sites.append(dialog.result)
            save_sites(self.sites)
            self._refresh_site_list()
            self.progress_bar.config(maximum=len(self.sites))

    def _remove_site(self):
        if self.is_scraping:
            messagebox.showinfo("알림", "수집 중에는 사이트를 삭제할 수 없습니다.", parent=self.root)
            return
        sel = self.site_listbox.curselection()
        if not sel:
            messagebox.showinfo("알림", "삭제할 사이트를 먼저 선택하세요.", parent=self.root)
            return
        idx = sel[0]
        label = self.site_labels[idx]
        if not messagebox.askyesno("사이트 삭제", f"'{label}' 사이트를 삭제하시겠습니까?",
                                   parent=self.root):
            return
        self.sites.pop(idx)
        save_sites(self.sites)
        self.results.pop(label, None)
        self.error_logs.pop(label, None)
        self._refresh_site_list()
        self.progress_bar.config(maximum=max(len(self.sites), 1))
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._item_links.clear()
        self.error_frame.pack_forget()
        self.tree.master.pack(fill=tk.BOTH, expand=True)
        self.section_label.config(text="사이트를 선택하세요", fg=COLORS["fg_dim"])

    def _edit_selected_site(self):
        """선택 사이트 수정 다이얼로그"""
        if self.is_scraping:
            return
        sel = self.site_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        old_label = self.site_labels[idx]
        site_data = self.sites[idx]

        dialog = SiteDialog(self.root, edit_data=site_data)
        self.root.wait_window(dialog.dialog)

        if dialog.result:
            self.sites[idx] = dialog.result
            save_sites(self.sites)

            # 결과/로그 키 이름 변경
            new_label = f"{dialog.result['name']} - {dialog.result['category']}"
            if old_label != new_label:
                if old_label in self.results:
                    self.results[new_label] = self.results.pop(old_label)
                if old_label in self.error_logs:
                    self.error_logs[new_label] = self.error_logs.pop(old_label)

            self._refresh_site_list()
            # 수정한 항목 다시 선택
            self.site_listbox.selection_set(idx)
            self.site_listbox.see(idx)

    # ── 통계 박스 ──

    def _make_stat_box(self, parent, title, value):
        frame = tk.Frame(parent, bg=COLORS["bg_card"], padx=15, pady=8)
        frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        tk.Label(frame, text=title, bg=COLORS["bg_card"],
                 fg=COLORS["fg_dim"], font=("맑은 고딕", 9)).pack(anchor=tk.W)
        val_label = tk.Label(frame, text=value, bg=COLORS["bg_card"],
                             fg=COLORS["accent2"], font=("맑은 고딕", 16, "bold"))
        val_label.pack(anchor=tk.W)
        return val_label

    # ── 사이트/항목 선택 ──

    def _on_site_select(self, event):
        sel = self.site_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        label = self.site_labels[idx]
        items = self.results.get(label, [])

        for item in self.tree.get_children():
            self.tree.delete(item)
        self._item_links.clear()

        if not items:
            if label not in self.results:
                self.section_label.config(text=f"{label}  —  미수집", fg=COLORS["fg_dim"])
                self.error_frame.pack_forget()
                self.tree.master.pack(fill=tk.BOTH, expand=True)
                return

            self.section_label.config(text=f"{label}  —  수집 실패", fg=COLORS["error"])
            error_msg = self.error_logs.get(label, "알 수 없는 오류")
            site_info = self.sites[idx] if idx < len(self.sites) else None

            log_text = f"수집 실패: {label}\n{'=' * 50}\n\n"
            log_text += f"[오류 내용]\n{error_msg}\n\n"
            if site_info:
                log_text += f"[요청 URL]\n{site_info['url']}\n\n"
                log_text += f"[스크래퍼 타입] {site_info['type']}\n"
                if site_info['type'] == 'table':
                    log_text += f"[행 선택자] {site_info.get('row_selector', 'N/A')}\n"
                    log_text += f"[제목 선택자] {site_info.get('title_selector', 'N/A')}\n"
            log_text += f"\n{'=' * 50}\n\n[가능한 원인]\n"
            if "연결 실패" in error_msg or "시간 초과" in error_msg:
                log_text += "- 서버 점검 중이거나 접속 불가 상태\n- 방화벽/네트워크 차단\n"
            elif "HTTP 오류" in error_msg:
                if "403" in error_msg:
                    log_text += "- 자동화 접근 차단 (User-Agent 또는 IP 차단)\n"
                elif "404" in error_msg:
                    log_text += "- 페이지 URL이 변경되었을 수 있음\n"
                else:
                    log_text += "- 서버 오류 발생\n"
            elif "찾을 수 없음" in error_msg or "파싱 실패" in error_msg:
                log_text += "- 사이트 HTML 구조가 변경되었을 수 있음\n- CSS 선택자 업데이트 필요\n"
            else:
                log_text += "- 네트워크 연결 확인 필요\n"

            self.tree.master.pack_forget()
            self.error_frame.pack(fill=tk.BOTH, expand=True)
            self.error_text.config(state=tk.NORMAL)
            self.error_text.delete("1.0", tk.END)
            self.error_text.insert(tk.END, log_text)
            self.error_text.config(state=tk.DISABLED)
            return

        self.error_frame.pack_forget()
        self.tree.master.pack(fill=tk.BOTH, expand=True)
        self.section_label.config(text=f"{label}  —  {len(items)}건", fg=COLORS["accent"])

        today = datetime.now().date()
        week_ago = today - timedelta(days=7)

        for i, item in enumerate(items, 1):
            tags = ()
            parsed = parse_date(item.get("date", ""))
            if parsed and parsed >= week_ago.strftime("%Y-%m-%d") and parsed <= today.strftime("%Y-%m-%d"):
                tags = ("recent",)
            iid = self.tree.insert("", tk.END, values=(i, item["title"], item["date"]), tags=tags)
            self._item_links[iid] = item["link"]

    def _on_item_double_click(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        link = self._item_links.get(sel[0], "")
        if link:
            webbrowser.open(link)

    def _open_saved_file(self):
        if self.saved_file and os.path.exists(self.saved_file):
            os.startfile(self.saved_file)

    def _open_folder(self):
        output_dir = get_output_dir()
        if os.path.exists(output_dir):
            os.startfile(output_dir)

    def _scrape_selected_site(self):
        """선택한 사이트 1개만 수집"""
        if self.is_scraping:
            messagebox.showinfo("알림", "수집 중입니다.", parent=self.root)
            return
        sel = self.site_listbox.curselection()
        if not sel:
            messagebox.showinfo("알림", "수집할 사이트를 먼저 선택하세요.", parent=self.root)
            return
        idx = sel[0]
        site = self.sites[idx]
        label = self.site_labels[idx]

        self._update_site_status(idx, "loading")
        self.status_label.config(text=f"수집 중: {label}")

        def worker():
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

            scraper = SCRAPER_MAP.get(site["type"], scrape_table)
            items, error_msg = scraper(site)
            if items:
                items = sort_items_by_date(items)
            self.results[label] = items
            if error_msg:
                self.error_logs[label] = error_msg
            else:
                self.error_logs.pop(label, None)

            def update_ui():
                if items:
                    self._update_site_status(idx, "success")
                    self.status_label.config(text=f"{label}: {len(items)}건 수집 완료")
                else:
                    self._update_site_status(idx, "fail")
                    self.status_label.config(text=f"{label}: 수집 실패")
                # 선택 상태이면 결과 표시
                cur_sel = self.site_listbox.curselection()
                if cur_sel and cur_sel[0] == idx:
                    self._on_site_select(None)

            self.root.after(0, update_ui)

        threading.Thread(target=worker, daemon=True).start()

    def _update_site_status(self, idx, status):
        if idx >= self.site_listbox.size():
            return
        label = self.site_labels[idx]
        if status == "loading":
            text = f"  ◉  {label}"
        elif status == "success":
            text = f"  ✓  {label}"
        elif status == "fail":
            text = f"  ✗  {label}"
        else:
            text = f"  ○  {label}"

        self.site_listbox.delete(idx)
        self.site_listbox.insert(idx, text)

        if status == "success":
            self.site_listbox.itemconfig(idx, fg=COLORS["success"])
        elif status == "fail":
            self.site_listbox.itemconfig(idx, fg=COLORS["error"])
        elif status == "loading":
            self.site_listbox.itemconfig(idx, fg=COLORS["warning"])

    # ── 카운트다운 타이머 ──

    def _start_countdown(self):
        """15분 카운트다운 시작"""
        self._countdown_remaining = AUTO_REFRESH_SEC
        self._tick_countdown()

    def _stop_countdown(self):
        """카운트다운 중지"""
        if self._countdown_after_id:
            self.root.after_cancel(self._countdown_after_id)
            self._countdown_after_id = None
        self.countdown_label.config(text="")

    def _tick_countdown(self):
        """1초마다 카운트다운 업데이트"""
        if self._countdown_remaining <= 0:
            self.countdown_label.config(text="자동 재수집 중...")
            self.start_scraping()
            return

        mins = self._countdown_remaining // 60
        secs = self._countdown_remaining % 60
        self.countdown_label.config(text=f"다음 수집까지 {mins:02d}:{secs:02d}")
        self._countdown_remaining -= 1
        self._countdown_after_id = self.root.after(1000, self._tick_countdown)

    # ── 스크래핑 ──

    def _manual_scrape(self):
        """수동 다시 수집 (카운트다운 리셋)"""
        self._stop_countdown()
        self.start_scraping()

    def start_scraping(self):
        if self.is_scraping:
            return

        self._stop_countdown()
        self.is_scraping = True
        self.results.clear()
        self.error_logs.clear()
        self.btn_rescrape.state(["disabled"])
        self.btn_open_file.state(["disabled"])
        self.btn_open_folder.state(["disabled"])
        self.progress_var.set(0)
        self.progress_bar.config(maximum=max(len(self.sites), 1))

        for i in range(len(self.sites)):
            self._update_site_status(i, "pending")

        for item in self.tree.get_children():
            self.tree.delete(item)
        self._item_links.clear()
        self.error_frame.pack_forget()
        self.tree.master.pack(fill=tk.BOTH, expand=True)
        self.section_label.config(text="수집 중...", fg=COLORS["warning"])

        thread = threading.Thread(target=self._scrape_worker, daemon=True)
        thread.start()

    def _scrape_worker(self):
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        today = datetime.now().strftime("%Y-%m-%d")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        self.root.after(0, lambda: self.timestamp_label.config(text=f"수집 시각: {timestamp}"))

        total = 0
        success = 0
        fail = 0

        for i, site in enumerate(self.sites):
            label = f"{site['name']} - {site['category']}"

            self.root.after(0, lambda idx=i: self._update_site_status(idx, "loading"))
            self.root.after(0, lambda l=label: self.status_label.config(text=f"수집 중: {l}"))

            scraper = SCRAPER_MAP.get(site["type"], scrape_table)
            items, error_msg = scraper(site)
            if items:
                items = sort_items_by_date(items)
            self.results[label] = items
            if error_msg:
                self.error_logs[label] = error_msg

            if items:
                total += len(items)
                success += 1
                self.root.after(0, lambda idx=i: self._update_site_status(idx, "success"))
            else:
                fail += 1
                self.root.after(0, lambda idx=i: self._update_site_status(idx, "fail"))

            self.root.after(0, lambda v=i + 1: self.progress_var.set(v))
            self.root.after(0, lambda t=total: self.stats_total.config(text=f"{t}건"))
            self.root.after(0, lambda s=success: self.stats_success.config(text=f"{s}개"))
            self.root.after(0, lambda f=fail: self.stats_fail.config(text=f"{f}개"))

            time.sleep(0.3)

        self.saved_file = save_markdown(self.results, today, timestamp)
        self.root.after(0, lambda: self._on_scrape_complete(total, success, fail))

    def _on_scrape_complete(self, total, success, fail):
        self.is_scraping = False
        self.status_label.config(
            text=f"수집 완료! 총 {total}건 수집 ({success}개 사이트 성공, {fail}개 실패)")
        self.btn_rescrape.state(["!disabled"])
        self.btn_open_file.state(["!disabled"])
        self.btn_open_folder.state(["!disabled"])

        self.section_label.config(text="왼쪽 사이트 목록에서 선택하세요", fg=COLORS["fg_dim"])

        for i, label in enumerate(self.site_labels):
            if self.results.get(label):
                self.site_listbox.selection_clear(0, tk.END)
                self.site_listbox.selection_set(i)
                self.site_listbox.see(i)
                self._on_site_select(None)
                break

        # 카운트다운 시작
        self._start_countdown()

    def run(self):
        self.root.mainloop()


# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app = SecurityScraperApp()
    app.run()
