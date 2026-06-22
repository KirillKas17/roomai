import os
import time
import uuid
import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field
from core.logging.logger import get_logger
from core.scene_analysis.scene_graph import SceneRuntimeGraph

logger = get_logger()


class StateDelta(BaseModel):
    revision_id: int
    parent_revision_id: int
    operation_id: str
    modified_nodes: List[Dict[str, Any]] = Field(default_factory=list)
    added_node_uuids: List[str] = Field(default_factory=list)
    removed_node_uuids: List[str] = Field(default_factory=list)
    artifact_paths: Dict[str, str] = Field(default_factory=dict)


class EditingSession(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    selected_object_id: Optional[str] = None
    temporary_masks: List[str] = Field(default_factory=list)
    pending_operations: List[Dict[str, Any]] = Field(default_factory=list)
    recent_clicks: List[Dict[str, Any]] = Field(default_factory=list)
    preview_assets: List[str] = Field(default_factory=list)
    scene_revision_id: int = 1
    scene_state_hash: str = ""
    preview_generation_epoch: int = 0
    generation_epoch: int = 0
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    active_graph: Optional[SceneRuntimeGraph] = None
    history_deltas: List[StateDelta] = Field(default_factory=list)
    revision_dag: Dict[int, List[int]] = Field(default_factory=dict)  # parent_rev -> list of child_revs
    session_version: int = 1
    target_scene_cache: Optional[Dict[str, Any]] = None
    target_scene_cache_index: Optional[int] = None

    def touch(self):
        self.updated_at = datetime.utcnow()

    def invalidate_cache(self):
        self.target_scene_cache = None
        self.target_scene_cache_index = None

    def generate_scene_hash(self) -> str:
        """
        Генерирует SHA256 хэш на основе текущего состояния сцены.
        """
        import hashlib
        import json

        state_data = {
            "temporary_masks": self.temporary_masks,
            "pending_operations": self.pending_operations,
            "recent_clicks": self.recent_clicks,
            "selected_object_id": self.selected_object_id,
            "active_graph_hash": self.active_graph.state_hash if self.active_graph else ""
        }

        serialized = json.dumps(state_data, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def apply_operation(self, op: Any) -> StateDelta:
        if self.active_graph is None:
            self.active_graph = SceneRuntimeGraph(session_id=str(self.session_id))
            self.active_graph.state_hash = self.active_graph.calculate_state_hash()

        parent_rev = self.scene_revision_id
        delta = op.apply_to_graph(self.active_graph)

        self.history_deltas.append(delta)
        self.revision_dag.setdefault(parent_rev, []).append(delta.revision_id)

        self.scene_revision_id = delta.revision_id
        self.scene_state_hash = self.generate_scene_hash()
        self.generation_epoch += 1
        self.invalidate_cache()
        self.touch()
        return delta

    def rollback_to_revision(self, target_revision: int):
        """
        Откатывает состояние active_graph до указанной ревизии, идя назад по истории дельт.
        """
        if not self.active_graph or target_revision >= self.scene_revision_id:
            return

        from core.scene_analysis.scene_graph import SceneNode

        graph = self.active_graph
        curr_rev = self.scene_revision_id
        while curr_rev > target_revision:
            target_delta = None
            for delta in reversed(self.history_deltas):
                if delta.revision_id == curr_rev:
                    target_delta = delta
                    break

            if not target_delta:
                break

            for node_data in target_delta.modified_nodes:
                node_uuid = node_data.get("node_uuid")
                if node_uuid in target_delta.removed_node_uuids:
                    node = SceneNode(**node_data)
                    graph.nodes.append(node)
                else:
                    for i, node in enumerate(graph.nodes):
                        if node.node_uuid == node_uuid:
                            graph.nodes[i] = SceneNode(**node_data)
                            break

            for node_uuid in target_delta.added_node_uuids:
                graph.nodes = [n for n in graph.nodes if n.node_uuid != node_uuid]

            curr_rev = target_delta.parent_revision_id

        self.scene_revision_id = target_revision
        self.active_graph.revision_id = target_revision
        self.active_graph.state_hash = self.active_graph.calculate_state_hash()
        self.scene_state_hash = self.generate_scene_hash()
        self.generation_epoch += 1
        self.invalidate_cache()
        self.touch()



class EditingSessionManager:
    _instance: Optional['EditingSessionManager'] = None

    def __init__(self):
        self._cleanup_task: Optional[asyncio.Task] = None
        self.start_cleanup_worker()

    @classmethod
    def get_instance(cls) -> 'EditingSessionManager':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def create_session(self, project_id: Any) -> EditingSession:
        self.start_cleanup_worker()
        from core.database.session import AsyncSessionLocal
        from core.database.repositories.session_repository import SessionRepository
        from core.scene_analysis.scene_graph import SceneRuntimeGraph

        session = EditingSession(project_id=str(project_id))
        session.active_graph = SceneRuntimeGraph(session_id=str(session.session_id))
        session.active_graph.state_hash = session.active_graph.calculate_state_hash()
        session.scene_state_hash = session.generate_scene_hash()

        async with AsyncSessionLocal() as db:
            from sqlalchemy import select
            from core.database.models import Project
            res = await db.execute(select(Project).where(Project.id == str(project_id)))
            if not res.scalars().first():
                db.add(Project(id=str(project_id), name="Session Project"))
                await db.commit()

            repo = SessionRepository(db)
            await repo.create(session)
        logger.info(f"[SessionManager] Created session {session.session_id} for project {project_id}")
        return session

    async def get_session(self, session_id: Any) -> Optional[EditingSession]:
        self.start_cleanup_worker()
        from core.database.session import AsyncSessionLocal
        from core.database.repositories.session_repository import SessionRepository

        async with AsyncSessionLocal() as db:
            repo = SessionRepository(db)
            session = await repo.get(session_id)
            if session:
                session.touch()
                await repo.update(session)
            return session

    async def get_session_by_project(self, project_id: Any) -> Optional[EditingSession]:
        from core.database.session import AsyncSessionLocal
        from core.database.repositories.session_repository import SessionRepository

        async with AsyncSessionLocal() as db:
            repo = SessionRepository(db)
            return await repo.get_by_project(project_id)

    async def orphan_cleanup(self, session_id: Any, active_masks: List[str]):
        session = await self.get_session(session_id)
        if not session:
            return

        orphaned = [m for m in session.temporary_masks if m not in active_masks]
        for m in orphaned:
            if m and os.path.exists(m):
                try:
                    os.remove(m)
                    logger.info(f"[SessionManager] Purged orphan mask: {m}")
                except Exception as e:
                    logger.error(f"[SessionManager] Failed to purge orphan mask {m}: {e}")
            if m in session.temporary_masks:
                session.temporary_masks.remove(m)

        from core.database.session import AsyncSessionLocal
        from core.database.repositories.session_repository import SessionRepository
        async with AsyncSessionLocal() as db:
            repo = SessionRepository(db)
            db_session = await repo.get(session_id)
            if db_session:
                db_session.temporary_masks = session.temporary_masks
                await repo.update(db_session)

    async def delete_session(self, session_id: Any):
        from core.database.session import AsyncSessionLocal
        from core.database.repositories.session_repository import SessionRepository
        async with AsyncSessionLocal() as db:
            repo = SessionRepository(db)
            session = await repo.get(session_id)
            if session:
                await repo.delete(session_id)
                self._purge_session_files(session)
        logger.info(f"[SessionManager] Deleted and purged session {session_id}")

    def _purge_session_files(self, session: EditingSession):
        """Physically deletes all temporary masks and previews created during the session"""
        files_to_delete = session.temporary_masks + session.preview_assets
        deleted_count = 0
        for path in files_to_delete:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                    deleted_count += 1
                except Exception as e:
                    logger.error(f"[SessionManager] Failed to purge session file {path}: {e}")
        if deleted_count > 0:
            logger.info(f"[SessionManager] Purged {deleted_count} temporary files for session {session.session_id}")

    def start_cleanup_worker(self):
        try:
            loop = asyncio.get_running_loop()
            if self._cleanup_task is None or self._cleanup_task.done():
                self._cleanup_task = loop.create_task(self._cleanup_stale_sessions_loop())
        except RuntimeError:
            pass

    def stop_cleanup_worker(self):
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()

    async def _cleanup_stale_sessions_loop(self, interval: float = 30.0, ttl_seconds: float = 1800.0):
        """Background worker to automatically evict stale sessions (default 30 mins TTL)"""
        logger.info("[SessionManager] Starting stale sessions cleanup background worker.")
        try:
            while True:
                await asyncio.sleep(interval)
                from core.database.session import AsyncSessionLocal
                from core.database.repositories.session_repository import SessionRepository
                from sqlalchemy import select
                from core.database.models import EditingSessionDB

                async with AsyncSessionLocal() as db:
                    now = datetime.utcnow()
                    result = await db.execute(select(EditingSessionDB))
                    rows = result.scalars().all()
                    for row in rows:
                        age = (now - row.updated_at).total_seconds()
                        if age > ttl_seconds:
                            logger.info(f"[SessionManager] Session {row.id} is stale (TTL expired). Evicting...")
                            repo = SessionRepository(db)
                            session = await repo.get(row.id)
                            if session:
                                await repo.delete(row.id)
                                self._purge_session_files(session)
        except asyncio.CancelledError:
            logger.info("[SessionManager] Cleanup background worker cancelled.")
        except Exception as e:
            logger.error(f"[SessionManager] Error in cleanup loop: {e}")

