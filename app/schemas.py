from typing import Literal
from pydantic import BaseModel, Field

Confidence = Literal["high", "medium", "low"]
Source = Literal["auto", "my_info", "custom", "manual", "same_text"]
Style = Literal["solid", "pixelate", "blur"]


class Finding(BaseModel):
    id: str
    category: str
    label: str
    confidence: Confidence
    box: list[int]            # [x, y, w, h] 원본 이미지 좌표
    preview: str
    checked: bool
    source: Source = "auto"


class MyInfoItem(BaseModel):
    kind: Literal["name", "phone", "email", "account", "card", "address", "other"]
    value: str


class Settings(BaseModel):
    my_info: list[MyInfoItem] = Field(default_factory=list)
    custom_keywords: list[str] = Field(default_factory=list)
    disabled_categories: list[str] = Field(default_factory=list)
    default_style: Style = "solid"


class RenderRequest(BaseModel):
    boxes: list[list[int]] = Field(default_factory=list)
    style: Style = "solid"


class ExportItem(BaseModel):
    image_id: str
    boxes: list[list[int]] = Field(default_factory=list)


class ExportRequest(BaseModel):
    items: list[ExportItem]
    style: Style = "solid"


class SameTextRequest(BaseModel):
    text: str
