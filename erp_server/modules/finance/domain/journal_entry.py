from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID


@dataclass
class JournalLine:
    id: UUID
    entry_id: UUID
    account_id: UUID
    debit: Decimal
    credit: Decimal
    description: Optional[str] = None
    created_at: datetime = None
    # Populated by join queries
    account_code: Optional[str] = None
    account_name: Optional[str] = None


@dataclass
class JournalEntry:
    id: UUID
    date: date
    description: str
    status: str  # draft | posted | void
    source: str  # manual | ai | import
    reference: Optional[str] = None
    created_at: datetime = None
    updated_at: datetime = None
    deleted_at: Optional[datetime] = None
    lines: list[JournalLine] = field(default_factory=list)
