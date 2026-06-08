"""
models/pinterest.py

StyleSignals — extracted from a Pinterest board via Claude Vision.
Used to inform vendor ranking and the aesthetic summary.
"""

from typing import Optional
from pydantic import BaseModel


class StyleSignals(BaseModel):
    palette: list[str] = []          # dominant hex codes, e.g. ["#e8d5c4", "#2c3e50"]
    keywords: list[str] = []         # style descriptors, e.g. ["romantic", "garden", "blush"]
    aesthetic_summary: str = ""      # 2–3 sentences from Claude Vision
    mood: str = ""                   # short label, e.g. "romantic garden party"
    source_url: Optional[str] = None # sanitized board URL
