from fastapi import APIRouter

from app import usage
from app.api.deps import CurrentUser
from app.models import UsagePublic

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/")
def read_usage(_user: CurrentUser) -> UsagePublic:
    """Tokens used in the current calendar month (UTC)."""
    return usage.this_month()
