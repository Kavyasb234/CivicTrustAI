from fastapi import APIRouter, Depends, HTTPException

import database
from backend.auth import get_current_user

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("")
def list_notifications(current_user: dict = Depends(get_current_user)):
    role = current_user.get("role")
    if role not in {"citizen", "officer"}:
        raise HTTPException(403, "User access required.")
    return {"notifications": database.get_notifications(current_user["id"], role)}


@router.post("/{notification_id}/read")
def read_notification(notification_id: int, current_user: dict = Depends(get_current_user)):
    role = current_user.get("role")
    if not database.mark_notification_read(notification_id, current_user["id"], role):
        raise HTTPException(404, "Notification not found.")
    return {"success": True}
