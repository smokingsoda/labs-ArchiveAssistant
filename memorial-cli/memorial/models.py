from dataclasses import dataclass
from enum import Enum
from typing import Optional


class SixMinistry(Enum):
    OFFICIALS = ("officials", "吏·名籍")
    TREASURY  = ("treasury",  "户·府库")
    RITES     = ("rites",     "礼·典章")
    MILITARY  = ("military",  "兵·行令")
    JUSTICE   = ("justice",   "刑·稽核")
    WORKS     = ("works",     "工·营造")

    def __init__(self, ministry_id: str, label: str) -> None:
        self.ministry_id = ministry_id
        self.label = label

    @classmethod
    def by_id(cls, ministry_id: str) -> Optional["SixMinistry"]:
        for m in cls:
            if m.ministry_id == ministry_id:
                return m
        return None


CONTENT_TYPE_LABELS: dict[str, str] = {
    "web_article": "网页",
    "document": "文档",
    "image_screenshot": "图像",
}


@dataclass
class KnowledgeItem:
    id: str
    topic_id: str
    content_type: str
    title: str
    summary: str
    full_text: str
    source_url: Optional[str]
    document_format: Optional[str]
    file_name: Optional[str]
    created_at: int  # epoch milliseconds
