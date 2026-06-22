import os

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from api.routes.admin_users import verify_admin

router = APIRouter(prefix="/logs", tags=["Logs"])

@router.get("/")
async def stream_logs(_ = Depends(verify_admin)):
    log_file = "logs/engine.log"
    if not os.path.exists(log_file):
        return {"error": "Log file not found"}

    def generate():
        with open(log_file) as f:
            # Simple tail implementation
            f.seek(0, os.SEEK_END)
            while True:
                line = f.readline()
                if not line:
                    import time
                    time.sleep(0.5)
                    continue
                yield line

    return StreamingResponse(generate(), media_type="text/plain")

@router.get("/last")
async def get_last_logs(lines: int = 100, _ = Depends(verify_admin)):
    log_file = "logs/engine.log"
    if not os.path.exists(log_file):
        return {"error": "Log file not found"}

    with open(log_file) as f:
        content = f.readlines()
        return {"logs": content[-lines:]}
