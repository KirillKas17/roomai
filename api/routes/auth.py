from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from core.security.auth import create_access_token
from core.logging.logger import get_logger

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = get_logger()

class AuthInitRequest(BaseModel):
    user_id: str

@router.post("/init")
async def initialize_session(payload: AuthInitRequest):
    """
    Initializes a session and returns a JWT for the given user_id.
    In a real app, this would be a login or registration.
    """
    token = create_access_token({"sub": payload.user_id})
    return {"access_token": token, "token_type": "bearer"}
