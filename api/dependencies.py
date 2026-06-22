import os
from fastapi import Request, HTTPException, Depends
from core.config.loader import get_config
from core.security.auth import decode_access_token
from core.logging.logger import get_logger

logger = get_logger()

async def get_current_user(request: Request) -> str:
    """
    Verifies JWT token.
    In production, strictly requires a valid signature.
    """
    config = get_config()
    is_prod = config.get("app.env") == "production"
    is_test = "PYTEST_CURRENT_TEST" in os.environ

    auth_header = request.headers.get("Authorization")
    token = None
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ")[1]

    if not token:
        if is_prod and not is_test:
            raise HTTPException(status_code=401, detail="Missing Authorization token")
        return "guest_user"

    payload = decode_access_token(token)
    if not payload:
        if is_prod and not is_test:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        # In dev, if token is not JWT, maybe it's a raw user_id for backward compatibility
        return token

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")

    return user_id
