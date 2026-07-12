import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Feed:
    name: str
    url: str


_TEMPLATE = """# 聚合拾遗订阅源配置
# 取消下面的注释并替换为你想关注的订阅源，可以有多个 [[feeds]] 块
#
# [[feeds]]
# name = "订阅源名称"
# url = "https://example.com/feed.xml"
"""


def _feeds_path() -> Path:
    env = os.environ.get("MEMORIAL_FEEDS_PATH")
    if env:
        return Path(env)
    return Path.home() / ".memorial" / "feeds.toml"


def feeds_file_exists() -> bool:
    return _feeds_path().exists()


def ensure_feeds_template() -> None:
    path = _feeds_path()
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_TEMPLATE, encoding="utf-8")


def load_feeds() -> list[Feed]:
    path = _feeds_path()
    with path.open("rb") as f:
        data = tomllib.load(f)
    return [Feed(name=entry["name"], url=entry["url"]) for entry in data.get("feeds", [])]
