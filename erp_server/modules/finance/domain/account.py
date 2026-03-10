from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID


@dataclass
class Account:
    id: UUID
    code: str
    name: str
    type: str          # asset | liability | equity | income | expense
    normal_balance: str  # debit | credit
    name_en: Optional[str] = None
    parent_id: Optional[UUID] = None
    is_active: bool = True
    created_at: datetime = None
    updated_at: datetime = None
    deleted_at: Optional[datetime] = None
