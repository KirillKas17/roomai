import contextlib
import time
import uuid
from typing import Generator, Optional
from core.logging.logger import get_logger

logger = get_logger()

class SpanContext:
    def __init__(self, name: str, trace_id: str, parent_span_id: Optional[str] = None):
        self.name = name
        self.trace_id = trace_id
        self.span_id = f"span-{uuid.uuid4().hex[:8]}"
        self.parent_span_id = parent_span_id
        self.start_time = 0.0

    def start(self):
        self.start_time = time.time()
        logger.info(f"[Tracing] [START] {self.name} (Trace: {self.trace_id}, Span: {self.span_id})")

    def finish(self):
        duration = time.time() - self.start_time
        logger.info(
            f"[Tracing] [FINISH] {self.name} (Trace: {self.trace_id}, Span: {self.span_id}) "
            f"in {duration:.3f}s"
        )
        return duration


class TracingRuntime:
    """
    OpenTelemetry-ready custom tracing runtime.
    Integrates trace_id tracking and duration calculations.
    """
    _instance: Optional['TracingRuntime'] = None

    def __init__(self):
        self.active_trace_id: Optional[str] = None

    @classmethod
    def get_instance(cls) -> 'TracingRuntime':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @contextlib.contextmanager
    def span(self, name: str, trace_id: Optional[str] = None) -> Generator[SpanContext, None, None]:
        if not trace_id:
            trace_id = self.active_trace_id or f"trace-{uuid.uuid4().hex[:8]}"
            
        old_trace_id = self.active_trace_id
        self.active_trace_id = trace_id
        
        span_ctx = SpanContext(name, trace_id)
        span_ctx.start()
        
        try:
            yield span_ctx
        finally:
            span_ctx.finish()
            self.active_trace_id = old_trace_id
