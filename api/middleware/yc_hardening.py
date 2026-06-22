import time
import asyncio
import os
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from collections import defaultdict
from core.observability.metrics import MetricsCollector
from core.config.manager import ConfigManager

class YCHardeningMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_concurrency: int = 150, rate_limit_window: float = 1.0, max_requests_per_window: int = 30):
        super().__init__(app)
        config = ConfigManager.get_instance()
        self.max_concurrency = int(config.get("yc.max_concurrency", max_concurrency))
        self.rate_limit_window = float(config.get("yc.rate_limit_window", rate_limit_window))
        self.max_requests_per_window = int(config.get("yc.rate_limit_max_req", max_requests_per_window))

        # Concurrency & Queue parameters
        self.max_queue_size = int(config.get("yc.max_queue_size", 50))
        self.queue_timeout = float(config.get("yc.queue_timeout", 2.0))

        self.current_concurrency = 0
        self.waiting_queue = []  # list of asyncio.Event
        self.concurrency_lock = asyncio.Lock()

        # Simple in-memory sliding window rate limiter
        self.request_history = defaultdict(list)
        self.limiter_lock = asyncio.Lock()

    def _wake_next_waiter(self):
        # Must be called under concurrency_lock
        while self.current_concurrency < self.max_concurrency and self.waiting_queue:
            next_event = self.waiting_queue.pop(0)
            self.current_concurrency += 1
            next_event.set()

    async def dispatch(self, request: Request, call_next) -> Response:
        # Extract Real Client IP from Yandex Load Balancer headers
        client_ip = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for")
        if client_ip:
            client_ip = client_ip.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"

        # 1. Concurrency Limiter (Backpressure Control) & Queue Control
        in_queue = False
        event = None

        async with self.concurrency_lock:
            if self.current_concurrency < self.max_concurrency:
                self.current_concurrency += 1
            else:
                if len(self.waiting_queue) >= self.max_queue_size:
                    MetricsCollector.get_instance().record_error("concurrency_limit_exceeded")
                    return JSONResponse(
                        status_code=429,
                        content={
                            "error": {
                                "code": "too_many_requests",
                                "message": "Instance queue limit exceeded (backpressure control)",
                                "details": f"Max concurrent: {self.max_concurrency}, Max queue: {self.max_queue_size}"
                            }
                        }
                    )
                event = asyncio.Event()
                self.waiting_queue.append(event)
                in_queue = True

        if in_queue:
            try:
                # Wait in queue for capacity to be freed up
                await asyncio.wait_for(event.wait(), timeout=self.queue_timeout)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                async with self.concurrency_lock:
                    if event in self.waiting_queue:
                        self.waiting_queue.remove(event)
                        has_capacity = False
                    else:
                        has_capacity = True

                if has_capacity:
                    async with self.concurrency_lock:
                        self.current_concurrency = max(0, self.current_concurrency - 1)
                        self._wake_next_waiter()

                MetricsCollector.get_instance().record_error("queue_timeout_exceeded")
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": {
                            "code": "queue_timeout",
                            "message": "Request queue timeout (backpressure control)",
                            "details": f"Timed out after waiting {self.queue_timeout}s in the queue"
                        }
                    }
                )

        try:
            # 2. Rate Limiter (IP sliding window)
            now = time.time()
            async with self.limiter_lock:
                # Proactive IP history cleanup: remove all entries older than window
                # To prevent memory leaks, we rebuild the dict if it's getting large
                if len(self.request_history) > 2000:
                    new_history = defaultdict(list)
                    for ip, ts in self.request_history.items():
                        valid_ts = [t for t in ts if now - t < self.rate_limit_window]
                        if valid_ts:
                            new_history[ip] = valid_ts
                    self.request_history = new_history
                else:
                    # Normal per-IP cleanup
                    for ip in list(self.request_history.keys()):
                        self.request_history[ip] = [t for t in self.request_history[ip] if now - t < self.rate_limit_window]
                        if not self.request_history[ip]:
                            del self.request_history[ip]

                timestamps = self.request_history[client_ip]
                if len(timestamps) >= self.max_requests_per_window:
                    MetricsCollector.get_instance().record_error("rate_limit_exceeded")
                    return JSONResponse(
                        status_code=429,
                        content={
                            "error": {
                                "code": "rate_limit_exceeded",
                                "message": "Rate limit exceeded (IP protection)",
                                "details": f"Max requests allowed: {self.max_requests_per_window} per {self.rate_limit_window}s"
                            }
                        }
                    )
                timestamps.append(now)
                self.request_history[client_ip] = timestamps

            response = await call_next(request)
            return response

        finally:
            async with self.concurrency_lock:
                self.current_concurrency = max(0, self.current_concurrency - 1)
                self._wake_next_waiter()
