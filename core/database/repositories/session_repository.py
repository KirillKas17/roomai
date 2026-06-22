import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from abc import ABC, abstractmethod
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database.models import EditingSessionDB, SessionHistoryDB
from core.generation.session_manager import EditingSession, StateDelta
from core.scene_analysis.scene_graph import SceneRuntimeGraph
from core.config.manager import ConfigManager


class BaseSessionRepository(ABC):
    @abstractmethod
    async def get(self, session_id: Any) -> Optional[EditingSession]:
        pass

    @abstractmethod
    async def get_by_project(self, project_id: Any) -> Optional[EditingSession]:
        pass

    @abstractmethod
    async def create(self, model: EditingSession) -> EditingSession:
        pass

    @abstractmethod
    async def update(self, model: EditingSession, expected_state_hash: Optional[str] = None) -> bool:
        pass

    @abstractmethod
    async def delete(self, session_id: Any) -> None:
        pass


class SQLAlchemySessionRepository(BaseSessionRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    def _to_db(self, model: EditingSession) -> EditingSessionDB:
        db_row = EditingSessionDB(
            id=str(model.session_id),
            project_id=str(model.project_id),
            selected_object_id=model.selected_object_id,
            temporary_masks=model.temporary_masks,
            pending_operations=model.pending_operations,
            recent_clicks=model.recent_clicks,
            preview_assets=model.preview_assets,
            scene_revision_id=model.scene_revision_id,
            scene_state_hash=model.scene_state_hash,
            preview_generation_epoch=model.preview_generation_epoch,
            generation_epoch=model.generation_epoch,
            active_graph=model.active_graph.model_dump(mode='json') if model.active_graph else None,
            revision_dag={str(k): v for k, v in model.revision_dag.items()},
            session_version=model.session_version,
            target_scene_cache=model.target_scene_cache,
            target_scene_cache_index=model.target_scene_cache_index,
            updated_at=model.updated_at
        )
        # Handle history deltas separately or via relationship
        db_row.history_deltas = [
            SessionHistoryDB(
                session_id=db_row.id,
                revision_id=d.revision_id,
                parent_revision_id=d.parent_revision_id,
                operation_id=d.operation_id,
                delta_json=d.model_dump(mode='json')
            ) for d in model.history_deltas
        ]
        return db_row

    def _to_model(self, db_row: EditingSessionDB) -> EditingSession:
        active_graph = None
        if db_row.active_graph:
            active_graph = SceneRuntimeGraph(**db_row.active_graph)

        history_deltas = []
        if hasattr(db_row, "history_deltas") and db_row.history_deltas:
            # Sort by revision_id to maintain order
            sorted_history = sorted(db_row.history_deltas, key=lambda x: x.revision_id)
            history_deltas = [StateDelta(**d.delta_json) for d in sorted_history]

        revision_dag = {}
        if db_row.revision_dag:
            revision_dag = {int(k): v for k, v in db_row.revision_dag.items()}

        return EditingSession(
            session_id=str(db_row.id),
            project_id=str(db_row.project_id),
            selected_object_id=db_row.selected_object_id,
            temporary_masks=db_row.temporary_masks or [],
            pending_operations=db_row.pending_operations or [],
            recent_clicks=db_row.recent_clicks or [],
            preview_assets=db_row.preview_assets or [],
            scene_revision_id=db_row.scene_revision_id,
            scene_state_hash=db_row.scene_state_hash,
            preview_generation_epoch=db_row.preview_generation_epoch,
            generation_epoch=db_row.generation_epoch or 0,
            updated_at=db_row.updated_at,
            active_graph=active_graph,
            history_deltas=history_deltas,
            revision_dag=revision_dag,
            session_version=db_row.session_version or 1,
            target_scene_cache=db_row.target_scene_cache,
            target_scene_cache_index=db_row.target_scene_cache_index
        )

    async def get(self, session_id: Any) -> Optional[EditingSession]:
        from sqlalchemy.orm import selectinload
        result = await self.session.execute(
            select(EditingSessionDB)
            .options(selectinload(EditingSessionDB.history_deltas))
            .where(EditingSessionDB.id == str(session_id))
        )
        row = result.scalars().first()
        if row:
            return self._to_model(row)
        return None

    async def get_by_project(self, project_id: Any) -> Optional[EditingSession]:
        from sqlalchemy.orm import selectinload
        result = await self.session.execute(
            select(EditingSessionDB)
            .options(selectinload(EditingSessionDB.history_deltas))
            .where(EditingSessionDB.project_id == str(project_id))
        )
        row = result.scalars().first()
        if row:
            return self._to_model(row)
        return None

    async def create(self, model: EditingSession) -> EditingSession:
        db_row = self._to_db(model)
        self.session.add(db_row)
        await self.session.commit()
        return model

    async def update(self, model: EditingSession, expected_state_hash: Optional[str] = None) -> bool:
        result = await self.session.execute(
            select(EditingSessionDB).where(EditingSessionDB.id == str(model.session_id))
        )
        db_row = result.scalars().first()
        if not db_row:
            return False

        if expected_state_hash is not None and db_row.scene_state_hash != expected_state_hash:
            raise ValueError(
                f"Stale scene state hash. Database has '{db_row.scene_state_hash}', "
                f"but client expected '{expected_state_hash}'."
            )

        if db_row.session_version != model.session_version:
            raise ValueError(
                f"Session update conflict: database has version {db_row.session_version}, "
                f"but model expected version {model.session_version}."
            )

        # Update history deltas: delete existing and add new ones (sync)
        from sqlalchemy import delete
        await self.session.execute(
            delete(SessionHistoryDB).where(SessionHistoryDB.session_id == str(model.session_id))
        )

        new_deltas = [
            SessionHistoryDB(
                session_id=str(model.session_id),
                revision_id=d.revision_id,
                parent_revision_id=d.parent_revision_id,
                operation_id=d.operation_id,
                delta_json=d.model_dump(mode='json')
            ) for d in model.history_deltas
        ]
        self.session.add_all(new_deltas)

        from sqlalchemy import update

        stmt = (
            update(EditingSessionDB)
            .where(EditingSessionDB.id == str(model.session_id))
            .where(EditingSessionDB.session_version == model.session_version)
            .values(
                selected_object_id=model.selected_object_id,
                temporary_masks=model.temporary_masks,
                pending_operations=model.pending_operations,
                recent_clicks=model.recent_clicks,
                preview_assets=model.preview_assets,
                scene_revision_id=model.scene_revision_id,
                scene_state_hash=model.scene_state_hash,
                preview_generation_epoch=model.preview_generation_epoch,
                generation_epoch=model.generation_epoch,
                active_graph=model.active_graph.model_dump(mode='json') if model.active_graph else None,
                revision_dag={str(k): v for k, v in model.revision_dag.items()},
                target_scene_cache=model.target_scene_cache,
                target_scene_cache_index=model.target_scene_cache_index,
                session_version=model.session_version + 1,
                updated_at=datetime.utcnow()
            )
        )

        upd_result = await self.session.execute(stmt)
        if upd_result.rowcount == 0:
            raise ValueError(
                f"Session update conflict: database has different version, "
                f"but model expected version {model.session_version}."
            )

        model.session_version += 1
        await self.session.commit()
        return True

    async def delete(self, session_id: uuid.UUID) -> None:
        result = await self.session.execute(
            select(EditingSessionDB).where(EditingSessionDB.id == str(session_id))
        )
        db_row = result.scalars().first()
        if db_row:
            await self.session.delete(db_row)
            await self.session.commit()


class RedisSessionRepository(BaseSessionRepository):
    def __init__(self, host: Optional[str] = None, port: Optional[int] = None):
        config = ConfigManager.get_instance()
        self.host = host or config.get("redis.host", "localhost")
        self.port = port or config.get("redis.port", 6379)
        self.redis_client = None
        self._in_memory_fallback = {}

    async def _get_client(self):
        if self.redis_client is None:
            try:
                import redis.asyncio as aioredis
                self.redis_client = aioredis.Redis(
                    host=self.host,
                    port=self.port,
                    db=0,
                    decode_responses=True,
                    socket_timeout=2.0
                )
                await self.redis_client.ping()
            except Exception:
                self.redis_client = False
        return self.redis_client

    async def get(self, session_id: uuid.UUID) -> Optional[EditingSession]:
        client = await self._get_client()
        key = f"session:{session_id}"
        if client:
            try:
                data = await client.get(key)
                if data:
                    return EditingSession.model_validate_json(data)
                return None
            except Exception:
                pass
        data = self._in_memory_fallback.get(str(session_id))
        if data:
            return EditingSession.model_validate_json(data)
        return None

    async def create(self, model: EditingSession) -> EditingSession:
        client = await self._get_client()
        key = f"session:{model.session_id}"
        proj_key = f"project_session:{model.project_id}"
        serialized = model.model_dump_json()
        if client:
            try:
                await client.set(key, serialized)
                await client.set(proj_key, str(model.session_id))
                return model
            except Exception:
                pass
        self._in_memory_fallback[str(model.session_id)] = serialized
        self._in_memory_fallback[proj_key] = str(model.session_id)
        return model

    async def get_by_project(self, project_id: Any) -> Optional[EditingSession]:
        client = await self._get_client()
        proj_key = f"project_session:{project_id}"
        if client:
            try:
                session_id_str = await client.get(proj_key)
                if session_id_str:
                    return await self.get(session_id_str)
                return None
            except Exception:
                pass
        session_id_str = self._in_memory_fallback.get(proj_key)
        if session_id_str:
            return await self.get(session_id_str)
        return None

    async def _update_in_memory(self, model: EditingSession, expected_state_hash: Optional[str] = None) -> bool:
        current_data = self._in_memory_fallback.get(str(model.session_id))
        if not current_data:
            return False
        current = EditingSession.model_validate_json(current_data)
        if expected_state_hash is not None and current.scene_state_hash != expected_state_hash:
            raise ValueError(f"Stale scene state hash. Fallback has '{current.scene_state_hash}', but client expected '{expected_state_hash}'.")
        if current.session_version != model.session_version:
            raise ValueError(f"Session update conflict: Fallback has version {current.session_version}, but model expected version {model.session_version}.")
        model.session_version += 1
        self._in_memory_fallback[str(model.session_id)] = model.model_dump_json()
        return True

    async def update(self, model: EditingSession, expected_state_hash: Optional[str] = None) -> bool:
        client = await self._get_client()
        key = f"session:{model.session_id}"
        if client:
            try:
                import redis.exceptions as redis_exc
                async with client.pipeline(transaction=True) as pipe:
                    await pipe.watch(key)
                    data = await client.get(key)
                    if not data:
                        await pipe.unwatch()
                        return await self._update_in_memory(model, expected_state_hash)

                    current = EditingSession.model_validate_json(data)
                    if expected_state_hash is not None and current.scene_state_hash != expected_state_hash:
                        await pipe.unwatch()
                        raise ValueError(f"Stale scene state hash. Redis has '{current.scene_state_hash}', but client expected '{expected_state_hash}'.")

                    if current.session_version != model.session_version:
                        await pipe.unwatch()
                        raise ValueError(f"Session update conflict: Redis has version {current.session_version}, but model expected version {model.session_version}.")

                    model.session_version += 1
                    serialized = model.model_dump_json()

                    pipe.multi()
                    pipe.set(key, serialized)
                    await pipe.execute()
                    return True
            except Exception as e:
                # Handle WatchError specifically
                if "WatchError" in str(type(e)) or "WatchError" in str(e):
                    raise ValueError("Session update conflict: concurrent modification detected in Redis.")
                raise e
        else:
            return await self._update_in_memory(model, expected_state_hash)

    async def delete(self, session_id: uuid.UUID) -> None:
        client = await self._get_client()
        key = f"session:{session_id}"
        if client:
            try:
                data = await client.get(key)
                if data:
                    session = EditingSession.model_validate_json(data)
                    proj_key = f"project_session:{session.project_id}"
                    await client.delete(key)
                    await client.delete(proj_key)
                else:
                    await client.delete(key)
                return
            except Exception:
                pass
        # Fallback
        sid_str = str(session_id)
        if sid_str in self._in_memory_fallback:
            try:
                data = self._in_memory_fallback[sid_str]
                session = EditingSession.model_validate_json(data)
                proj_key = f"project_session:{session.project_id}"
                if proj_key in self._in_memory_fallback:
                    del self._in_memory_fallback[proj_key]
            except Exception:
                pass
            del self._in_memory_fallback[sid_str]


class SessionRepository(BaseSessionRepository):
    def __init__(self, db: Optional[AsyncSession] = None):
        config = ConfigManager.get_instance()
        repo_type = config.get("database.repository_type", "sqlalchemy")

        if repo_type == "redis":
            self._impl = RedisSessionRepository()
        else:
            self._impl = SQLAlchemySessionRepository(db)

    async def get(self, session_id: Any) -> Optional[EditingSession]:
        return await self._impl.get(session_id)

    async def get_by_project(self, project_id: Any) -> Optional[EditingSession]:
        return await self._impl.get_by_project(project_id)

    async def create(self, model: EditingSession) -> EditingSession:
        return await self._impl.create(model)

    async def update(self, model: EditingSession, expected_state_hash: Optional[str] = None) -> bool:
        return await self._impl.update(model, expected_state_hash=expected_state_hash)

    async def delete(self, session_id: Any) -> None:
        await self._impl.delete(session_id)
