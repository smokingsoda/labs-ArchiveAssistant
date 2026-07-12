import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional

ATOM_NS = "{http://www.w3.org/2005/Atom}"


@dataclass
class FeedEntry:
    title: str
    link: str
    summary: str
    published: Optional[str]


def fetch_feed(url: str) -> list[FeedEntry]:
    with urllib.request.urlopen(url, timeout=15) as response:
        raw = response.read()
        header_charset = response.headers.get_content_charset()
    encoding = _detect_encoding(raw, header_charset)
    return parse_feed(raw.decode(encoding, errors="replace"))


def _detect_encoding(raw: bytes, header_charset: Optional[str]) -> str:
    if header_charset:
        return header_charset
    match = re.search(rb'encoding=["\']([\w-]+)["\']', raw[:200])
    if match:
        return match.group(1).decode("ascii")
    return "utf-8"


def parse_feed(xml_text: str) -> list[FeedEntry]:
    root = ET.fromstring(xml_text)
    if root.tag == "rss":
        return _parse_rss(root)
    if root.tag == f"{ATOM_NS}feed":
        return _parse_atom(root)
    raise ValueError(f"不支持的 feed 格式：根标签 {root.tag}")


def _parse_rss(root: ET.Element) -> list[FeedEntry]:
    channel = root.find("channel")
    if channel is None:
        return []
    entries = []
    for item in channel.findall("item"):
        title = _text(item, "title")
        link = _text(item, "link")
        summary = _text(item, "description")
        published = _text(item, "pubDate") or None
        if title and link:
            entries.append(FeedEntry(title=title, link=link, summary=summary, published=published))
    return entries


def _parse_atom(root: ET.Element) -> list[FeedEntry]:
    entries = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        title = _text(entry, f"{ATOM_NS}title")
        link = _select_atom_link(entry)
        summary = _text(entry, f"{ATOM_NS}summary")
        published = _text(entry, f"{ATOM_NS}updated") or None
        if title and link:
            entries.append(FeedEntry(title=title, link=link, summary=summary, published=published))
    return entries


def _select_atom_link(entry: ET.Element) -> str:
    links = entry.findall(f"{ATOM_NS}link")
    for link_el in links:
        if link_el.get("rel", "alternate") == "alternate":
            return link_el.get("href", "")
    if links:
        return links[0].get("href", "")
    return ""


def _text(el: ET.Element, tag: str) -> str:
    child = el.find(tag)
    return (child.text or "").strip() if child is not None else ""
