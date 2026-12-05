import os
from datetime import date,datetime,timedelta
from zoneinfo import ZoneInfo

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://ledger_user:ledger_password@localhost:5432/pos_ledger",
)

BUSINESS_DAY_CUTOFF_HOUR = int(os.getenv("BUSINESS_DAY_CUTOFF_HOUR", "2"))
LEDGER_TIMEZONE = os.getenv("LEDGER_TIMEZONE", "UTC")
OFFLINE_GIFTCARD_CAP_MINOR = int(os.getenv("OFFLINE_GIFTCARD_CAP_MINOR", "2500"))

def to_business_date(occured_at,tz_name=LEDGER_TIMEZONE,cutoff_hour=BUSINESS_DAY_CUTOFF_HOUR):
    tz=ZoneInfo(tz_name)
    local_dt=occured_at.astimezone(tz)
    if local_dt.hour<cutoff_hour:
        return (local_dt-timedelta(days=1)).date()
    return local_dt.date()