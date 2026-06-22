import os
import time
from pathlib import Path
from typing import List, Dict, Any, Optional
from core.logging.logger import get_logger
from core.storage.asset_manager import AssetManager

logger = get_logger()

class BackgroundArtifactSystem:
    def __init__(self, storage_root: Optional[str] = None):
        self.asset_manager = AssetManager.get_instance()
        self.storage_root = Path(storage_root) if storage_root else Path(self.asset_manager.storage_root)
        self.masks_dir = self.storage_root / "masks"
        self.results_dir = self.storage_root / "results"
        self.cache_dir = self.storage_root / "cache"

    async def enforce_ttl(self, max_age_seconds: float = 3600.0) -> int:
        """Removes temporary artifacts (masks, cache) older than TTL."""
        logger.info(f"[Artifact System] Enforcing TTL of {max_age_seconds} seconds...")
        deleted_count = 0
        now = time.time()

        for directory in [self.masks_dir, self.cache_dir]:
            if not directory.exists():
                continue

            for root, _, files in os.walk(directory):
                for filename in files:
                    file_path = Path(root) / filename
                    # Get modification time
                    mtime = file_path.stat().st_mtime
                    if now - mtime > max_age_seconds:
                        try:
                            file_path.unlink()
                            deleted_count += 1
                            logger.info(f"[Artifact System] TTL Eviction: Deleted stale file {file_path}")
                        except Exception as e:
                            logger.error(f"[Artifact System] Failed to delete file {file_path}: {e}")
        
        return deleted_count

    async def enforce_lru(self, max_size_mb: float = 500.0) -> int:
        """Removes older files based on LRU (least recently used) until directory fits max_size_mb."""
        logger.info(f"[Artifact System] Enforcing LRU with limit {max_size_mb} MB...")
        deleted_count = 0
        
        files_to_track: List[Dict[str, Any]] = []
        total_size = 0.0

        for directory in [self.masks_dir, self.results_dir, self.cache_dir]:
            if not directory.exists():
                continue

            for root, _, files in os.walk(directory):
                for filename in files:
                    file_path = Path(root) / filename
                    stat = file_path.stat()
                    size_mb = stat.st_size / (1024 * 1024)
                    total_size += size_mb
                    
                    # Track path, size, and last access time
                    files_to_track.append({
                        "path": file_path,
                        "size_mb": size_mb,
                        "atime": stat.st_atime
                    })

        logger.info(f"[Artifact System] Current total size of artifacts: {total_size:.2f} MB")

        if total_size <= max_size_mb:
            return 0

        # Sort by access time ascending (oldest first)
        files_to_track.sort(key=lambda x: x["atime"])

        for item in files_to_track:
            if total_size <= max_size_mb:
                break
            
            file_path = item["path"]
            try:
                file_path.unlink()
                total_size -= item["size_mb"]
                deleted_count += 1
                logger.info(f"[Artifact System] LRU Eviction: Deleted oldest accessed file {file_path}")
            except Exception as e:
                logger.error(f"[Artifact System] Failed to delete file {file_path} during LRU: {e}")

        return deleted_count

    async def clean_unused_dag_branches(self, active_revision_ids: List[str]) -> int:
        """Deletes artifacts (e.g. masks, previews) belonging to inactive DAG branches."""
        logger.info(f"[Artifact System] Scanning for artifacts belonging to inactive branches...")
        deleted_count = 0
        
        # Scans through project results and masks. If a filename contains a revision ID that
        # is not present in active_revision_ids, it is candidate for deletion.
        # Active revision ids can be passed from SessionManager's active DAG branch.
        for directory in [self.masks_dir, self.results_dir]:
            if not directory.exists():
                continue
            
            for file in directory.iterdir():
                if not file.is_file():
                    continue
                
                # Check if revision ID is in the filename (assuming formatting includes revision, e.g. "rev_X")
                # For safety, we match filename prefixes.
                # Let's say artifacts contain the revision_id or task_id.
                # If they are not linked to active revisions, we can remove them.
                # For safety in our local runtime, if the file contains "rev_" but the revision is not active:
                filename = file.name
                if "rev_" in filename:
                    try:
                        # Extract rev ID
                        parts = filename.split("rev_")
                        if len(parts) > 1:
                            rev_id = parts[1].split("_")[0].split(".")[0]
                            if rev_id not in active_revision_ids:
                                file.unlink()
                                deleted_count += 1
                                logger.info(f"[Artifact System] DAG Branch Cleanup: Deleted artifact {file} (inactive revision {rev_id})")
                    except Exception as e:
                        logger.error(f"[Artifact System] Failed to parse and delete DAG file {file}: {e}")
                        
        return deleted_count

    def clear_latent_cache(self) -> None:
        """Clears in-memory latent cache from RuntimeCache."""
        try:
            from core.generation.runtime_cache import RuntimeCache
            cache = RuntimeCache.get_instance()
            cache.clear()
            logger.info("[Artifact System] In-memory latent cache cleared.")
        except Exception as e:
            logger.error(f"[Artifact System] Failed to clear RuntimeCache: {e}")
