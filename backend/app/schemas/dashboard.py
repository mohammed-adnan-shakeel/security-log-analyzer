from datetime import datetime

from pydantic import BaseModel

from app.schemas.alert import AlertResponse


class TrendBucket(BaseModel):
    bucket: datetime
    count: int


class IpCount(BaseModel):
    ip: str
    count: int


class DashboardOverviewResponse(BaseModel):
    total_events: int
    total_alerts: int
    open_alerts: int
    alerts_by_severity: dict[str, int]
    events_last_24h: int
    sources_total: int
    sources_online: int
    top_source_ips: list[IpCount]
    event_trend: list[TrendBucket]
    recent_alerts: list[AlertResponse]