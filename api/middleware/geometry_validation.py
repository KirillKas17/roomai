import json
import os
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from core.config.manager import ConfigManager
from core.logging.logger import get_logger

logger = get_logger()

class GeometryValidationMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self.config = ConfigManager.get_instance()

    async def dispatch(self, request: Request, call_next) -> Response:
        # Check if production environment
        is_production = self.config.get("app.env", self.config.env) in ("prod", "production")
        
        # Check if it's a generation task creation/edit request
        is_tasks_post = request.method == "POST" and ("/api/v1/tasks" in request.url.path)
        is_export = "/export" in request.url.path

        if is_production and is_tasks_post and not is_export:
            # Safely read request body to validate geometry inputs
            body_bytes = await request.body()
            
            # Restore body for subsequent route handlers to read
            async def receive():
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            request._receive = receive

            try:
                payload = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
            except Exception as e:
                logger.error(f"[GeometryValidationMiddleware] Failed to parse request JSON: {e}")
                payload = {}

            # Geometry signals validation
            has_mask = bool(
                payload.get("mask_id") or 
                payload.get("mask_path") or 
                payload.get("brush_mask_rle") or 
                payload.get("eraser_mask_rle")
            )
            
            params = payload.get("params") or {}
            has_depth_or_control = bool(
                params.get("depth_map") or 
                params.get("depth_map_path") or 
                params.get("control_image") or 
                params.get("control_image_path") or 
                params.get("depth") or 
                params.get("control")
            )

            # Check if geometry preservation is guaranteed: (mask AND depth) OR (mask AND control)
            if not (has_mask and has_depth_or_control):
                logger.warning(
                    f"[GeometryValidationMiddleware] Blocked request without strict geometry constraints. "
                    f"Path: {request.url.path}, Payload: {payload}"
                )
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": {
                            "code": "geometry_validation_error",
                            "message": "GeometryValidationException: Production request must contain: mask AND (depth OR control image).",
                            "details": {
                                "violation": "Missing mandatory spatial signals (must have mask AND either depth or control image) in production request."
                            }
                        }
                    }
                )

        return await call_next(request)
