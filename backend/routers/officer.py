from fastapi import APIRouter, Depends, HTTPException

import database
from backend.auth import get_current_user

router = APIRouter(
    prefix="/api/officer",
    tags=["Officer Dashboard"]
)


@router.get("/dashboard")
def get_officer_dashboard(
    current_user: dict = Depends(get_current_user)
):
    # Only authenticated officers can access this endpoint.
    if current_user.get("role") != "officer":
        raise HTTPException(
            status_code=403,
            detail="Officer access required."
        )

    officer_id = current_user["id"]

    # Fetch only complaints assigned to this officer.
    complaints = database.get_officer_complaints(
        officer_id
    )

    # Calculate statistics for this officer.
    stats = database.get_officer_dashboard_stats(
        officer_id
    )

    return {
        "success": True,
        "officer": {
            "id": current_user["id"],
            "name": current_user["name"],
            "email": current_user["email"],
            "department": current_user["department"],
            "designation": current_user["designation"],
            "jurisdiction": current_user["jurisdiction"]
        },
        "stats": stats,
        "complaints": complaints
    }