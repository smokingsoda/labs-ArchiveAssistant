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
    return parse_feed(raw.decode("utf-8", errors="replace"))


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
        link_el = entry.find(f"{ATOM_NS}link")
        link = link_el.get("href", "") if link_el is not None else ""
        summary = _text(entry, f"{ATOM_NS}summary")
        published = _text(entry, f"{ATOM_NS}updated") or None
        if title and link:
            entries.append(FeedEntry(title=title, link=link, summary=summary, published=published))
    return entries


def _text(el: ET.Element, tag: str) -> str:
    child = el.find(tag)
    return (child.text or "").strip() if child is not None else ""
