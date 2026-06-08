"""
models/contracts.py

Pydantic models for vendor contract analysis output.
"""

from typing import List, Literal, Optional
from pydantic import BaseModel


class ContractFinding(BaseModel):
    severity: Literal["high", "medium", "low"]
    category: str
    quote: str
    explanation: str


class ContractAnalysis(BaseModel):
    vendor_name: Optional[str] = None
    vendor_type: Optional[str] = None
    summary: str
    score: int                      # 0–100, higher = safer contract
    findings: List[ContractFinding]
    missing_protections: List[str]  # Clauses that should be present but aren't
    positives: List[str]            # Good things found in the contract
