from datetime import datetime
from typing import Any,Literal
from pydantic import BaseModel,Field

EventType = Literal[
    "sale",
    "return",
    "void",
    "giftcard_redeem",
    "loyalty_earn",
    "loyalty_burn",
]

class LedgeEventIn(BaseModel):
    event_id:str=Field(...,min_length=1)
    store_id:str=Field(...,min_length=1)
    terminal_id:str=Field(...,min_length=1)
    event_type:EventType
    reference_event_id:str|None =None
    card_id :str|None=None
    account_id:str|None=None
    is_offline:bool=False
    amount_minor:int=0
    loyalty_points:int=0
    occurred_at:datetime
    payload:dict[str,Any]=Field(default_factory=dict)

class BatchIngestRequest(BaseModel):
    events:list[LedgeEventIn]

class BatchIngestResponse(BaseModel):
    accepted:int
    duplicates:int
    orphan_returns_parked:int
    adjustments_created:int