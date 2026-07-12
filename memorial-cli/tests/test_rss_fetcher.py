import pytest
from memorial.rss_fetcher import parse_feed, FeedEntry, _detect_encoding

RSS_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Blog</title>
    <item>
      <title>第一篇文章</title>
      <link>https://example.com/post-1</link>
      <description>这是第一篇文章的摘要</description>
      <pubDate>Mon, 01 Jan 2024 08:00:00 GMT</pubDate>
    </item>
    <item>
      <title>第二篇文章</title>
      <link>https://example.com/post-2</link>
      <description>这是第二篇文章的摘要</description>
      <pubDate>Tue, 02 Jan 2024 08:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

ATOM_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom Feed</title>
  <entry>
    <title>Atom 文章一</title>
    <link href="https://example.com/atom-1"/>
    <summary>Atom 摘要一</summary>
    <updated>2024-01-01T08:00:00Z</updated>
  </entry>
  <entry>
    <title>Atom 文章二</title>
    <link href="https://example.com/atom-2"/>
    <summary>Atom 摘要二</summary>
    <updated>2024-01-02T08:00:00Z</updated>
  </entry>
</feed>
"""


def test_parse_rss_returns_two_entries():
    entries = parse_feed(RSS_FIXTURE)
    assert len(entries) == 2


def test_parse_rss_first_entry_fields():
    entries = parse_feed(RSS_FIXTURE)
    assert entries[0] == FeedEntry(
        title="第一篇文章",
        link="https://example.com/post-1",
        summary="这是第一篇文章的摘要",
        published="Mon, 01 Jan 2024 08:00:00 GMT",
    )


def test_parse_atom_returns_two_entries():
    entries = parse_feed(ATOM_FIXTURE)
    assert len(entries) == 2


def test_parse_atom_first_entry_fields():
    entries = parse_feed(ATOM_FIXTURE)
    assert entries[0] == FeedEntry(
        title="Atom 文章一",
        link="https://example.com/atom-1",
        summary="Atom 摘要一",
        published="2024-01-01T08:00:00Z",
    )


def test_parse_feed_rejects_unknown_format():
    with pytest.raises(ValueError):
        parse_feed("<unknown><foo/></unknown>")


def test_parse_rss_skips_items_missing_title_or_link():
    xml = """<rss version="2.0"><channel>
      <item><description>无标题</description></item>
      <item><title>正常</title><link>https://example.com/ok</link></item>
    </channel></rss>"""
    entries = parse_feed(xml)
    assert len(entries) == 1
    assert entries[0].title == "正常"


def test_detect_encoding_prefers_header_charset():
    assert _detect_encoding(b"<rss></rss>", "gb2312") == "gb2312"


def test_detect_encoding_falls_back_to_xml_prolog():
    xml_bytes = '<?xml version="1.0" encoding="GBK"?><rss></rss>'.encode("gbk")
    assert _detect_encoding(xml_bytes, None) == "GBK"


def test_detect_encoding_defaults_to_utf8():
    assert _detect_encoding(b"<rss></rss>", None) == "utf-8"


def test_parse_atom_prefers_alternate_link_over_self():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>文章标题</title>
    <link rel="self" href="https://example.com/feed.xml"/>
    <link rel="alternate" href="https://example.com/article-1"/>
    <summary>摘要</summary>
    <updated>2024-01-01T08:00:00Z</updated>
  </entry>
</feed>
"""
    entries = parse_feed(xml)
    assert len(entries) == 1
    assert entries[0].link == "https://example.com/article-1"
