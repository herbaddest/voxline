from datetime import datetime

from schemas.common import ORMModel


class NotificationOut(ORMModel):
    id: int
    kind: str
    title: str
    body: str
    link: str | None
    is_read: bool
    created_at: datetime
