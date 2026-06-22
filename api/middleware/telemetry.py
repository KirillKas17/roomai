import time
import uuid
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from core.observability.metrics import MetricsCollector
from core.logging.logger import get_logger

logger = get_logger()

class TelemetryMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        trace_id = request.headers.get("x-trace-id", str(uuid.uuid4()))
        
        start_time = time.time()
        try:
            response = await call_next(request)
        except Exception as e:
            duration = time.time() - start_time
            MetricsCollector.get_instance().record_api_latency(
                path=request.url.path,
                method=request.method,
                duration=duration,
                status_code=500
            )
            logger.error(f"API request failed: {request.method} {request.url.path} | {e}")
            raise e
            
        duration = time.time() - start_time
        
        response.headers["x-trace-id"] = trace_id
        
        MetricsCollector.get_instance().record_api_latency(
            path=request.url.path,
            method=request.method,
            duration=duration,
            status_code=response.status_code
        )
        
        return response
