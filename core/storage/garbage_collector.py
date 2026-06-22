import os
import time
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import Version, Asset, Task, EditingSessionDB
from core.logging.logger import get_logger

logger = get_logger()

class StorageGarbageCollector:
    def __init__(self, session_factory, storage_root: str = "data"):
        self.session_factory = session_factory
        self.storage_root = storage_root
        self.masks_dir = os.path.join(storage_root, "masks")
        self.results_dir = os.path.join(storage_root, "results")

    async def collect_garbage(self, min_age_seconds: float = 600.0) -> int:
        """
        Scans data directories and deletes orphaned files not registered in DB
        that are older than min_age_seconds (default 10 minutes).
        Returns number of deleted files.
        """
        logger.info("[Storage GC] Starting garbage collection scan...")

        # 1. Сбор всех активных путей из базы данных
        active_paths = set()
        async with self.session_factory() as session:
            # Сбор из ассетов
            assets_res = await session.execute(select(Asset.path))
            for row in assets_res.scalars().all():
                active_paths.add(self._normalize_path(row))

            # Сбор из версий
            versions_res = await session.execute(select(Version))
            for v in versions_res.scalars().all():
                if v.thumbnail_url:
                    active_paths.add(self._normalize_path(v.thumbnail_url))

                # Из artifacts (JSON list)
                artifacts = v.artifacts or []
                for art in artifacts:
                    if isinstance(art, dict) and "path" in art:
                        active_paths.add(self._normalize_path(art["path"]))

                # Из scene_state (JSON)
                scene = v.scene_state or {}
                objects = scene.get("objects", [])
                for obj in objects:
                    if isinstance(obj, dict) and "mask_path" in obj and obj["mask_path"]:
                        active_paths.add(self._normalize_path(obj["mask_path"]))

            # Сбор из задач (чтобы не удалить маски активных/завершенных задач)
            tasks_res = await session.execute(select(Task))
            for t in tasks_res.scalars().all():
                payload = t.payload or {}
                if isinstance(payload, dict):
                    if payload.get("image_path"):
                        active_paths.add(self._normalize_path(payload["image_path"]))
                    if payload.get("mask_path"):
                        active_paths.add(self._normalize_path(payload["mask_path"]))

                result = t.result or {}
                if isinstance(result, dict):
                    if result.get("image_url"):
                        active_paths.add(self._normalize_path(result["image_url"]))
                    for variant in result.get("variants", []):
                        active_paths.add(self._normalize_path(variant))

                    # Из метаданных масок
                    metadata = result.get("metadata", {})
                    if isinstance(metadata, dict):
                        if metadata.get("mask_path"):
                            active_paths.add(self._normalize_path(metadata["mask_path"]))
                        if metadata.get("protected_mask_path"):
                            active_paths.add(self._normalize_path(metadata["protected_mask_path"]))

            # Сбор из активных сессий редактирования
            sessions_res = await session.execute(select(EditingSessionDB))
            for s in sessions_res.scalars().all():
                for m in (s.temporary_masks or []):
                    active_paths.add(self._normalize_path(m))
                for a in (s.preview_assets or []):
                    active_paths.add(self._normalize_path(a))

                # Из активного графа
                graph = s.active_graph or {}
                nodes = graph.get("nodes", [])
                for node in nodes:
                    if isinstance(node, dict) and node.get("mask_path"):
                        active_paths.add(self._normalize_path(node["mask_path"]))

        logger.debug(f"[Storage GC] Found {len(active_paths)} active asset references in DB.")

        # 2. Сканирование физических файлов на диске
        deleted_count = 0
        now = time.time()

        for directory in [self.masks_dir, self.results_dir]:
            if not os.path.exists(directory):
                continue

            for filename in os.listdir(directory):
                file_path = os.path.join(directory, filename)
                if not os.path.isfile(file_path):
                    continue

                # Игнорируем файлы, созданные совсем недавно
                file_age = now - os.path.getmtime(file_path)
                if file_age < min_age_seconds:
                    continue

                norm_file_path = self._normalize_path(file_path)

                # Если файла нет в списке активных в БД, удаляем его
                # (Проверяем также по относительному пути для надежности)
                is_active = False
                for active_p in active_paths:
                    if norm_file_path == active_p or norm_file_path.endswith(active_p) or active_p.endswith(norm_file_path):
                        is_active = True
                        break

                if not is_active:
                    try:
                        os.remove(file_path)
                        deleted_count += 1
                        logger.info(f"[Storage GC] Deleted orphaned file: {file_path}")
                    except Exception as e:
                        logger.error(f"[Storage GC] Failed to delete file {file_path}: {e}")

        logger.info(f"[Storage GC] Garbage collection finished. Purged {deleted_count} orphaned files.")
        return deleted_count

    def _normalize_path(self, path: str) -> str:
        """Нормализует слэши и путь к файлу для надежного сопоставления"""
        if not path:
            return ""
        # Убираем префикс API url, если он есть
        if path.startswith("/data/"):
            path = path[6:] # Срезаем '/data/'
        return os.path.normpath(path).replace('\\', '/').lower()
