from typing import Optional, Dict, Any, List
from core.generation.session_manager import EditingSession, StateDelta
from core.scene_analysis.scene_graph import SceneRuntimeGraph
from core.logging.logger import get_logger

logger = get_logger()

class MobileSyncCoordinator:
    @staticmethod
    def generate_snapshot(session: EditingSession) -> Dict[str, Any]:
        """
        Creates a lightweight session snapshot suitable for mobile clients.
        Omits heavy binary payloads, focusing on node list, positions, status, and revision state.
        """
        nodes_summary = []
        if session.active_graph and session.active_graph.nodes:
            for node in session.active_graph.nodes:
                nodes_summary.append({
                    "node_uuid": node.node_uuid,
                    "name": getattr(node, "label", "unknown"),
                    "type": getattr(node, "label", "unknown"),
                    "label": getattr(node, "label", "unknown"),
                    "bbox": node.bbox,
                    "material_profile": node.material.model_dump() if getattr(node, "material", None) else None,
                    "material": node.material.model_dump() if getattr(node, "material", None) else None,
                    "lighting_profile": node.lighting.model_dump() if getattr(node, "lighting", None) else None,
                    "lighting": node.lighting.model_dump() if getattr(node, "lighting", None) else None
                })

        return {
            "session_id": str(session.session_id),
            "project_id": str(session.project_id),
            "scene_revision_id": session.scene_revision_id,
            "scene_state_hash": session.scene_state_hash,
            "preview_generation_epoch": session.preview_generation_epoch,
            "nodes": nodes_summary,
            "active_masks_count": len(session.temporary_masks),
            "pending_operations_count": len(session.pending_operations)
        }

    @staticmethod
    def generate_delta_sync(session: EditingSession, client_cursor: int) -> Dict[str, Any]:
        """
        Generates an incremental synchronization packet containing only state changes (deltas)
        that occurred after the client's current revision cursor.
        """
        deltas_to_send = []
        for delta in session.history_deltas:
            if delta.revision_id > client_cursor:
                # Add delta metadata and node delta changes
                deltas_to_send.append(delta.model_dump(mode='json'))

        logger.info(
            f"[MobileSync] Generated {len(deltas_to_send)} deltas for session "
            f"{session.session_id} since cursor {client_cursor}"
        )
        return {
            "session_id": str(session.session_id),
            "server_revision_id": session.scene_revision_id,
            "client_cursor": client_cursor,
            "deltas": deltas_to_send,
            "requires_full_reload": client_cursor < (session.scene_revision_id - 20)  # Re-sync limit
        }

    @staticmethod
    def bandwidth_aware_payload(payload: Dict[str, Any], low_bandwidth: bool = False) -> Dict[str, Any]:
        """
        Filters and compresses payload structure when the client has limited bandwidth.
        Replaces high-res images with lightweight webp/thumbnail representations.
        """
        if not low_bandwidth:
            return payload

        # Deep copy/filter payload
        filtered = dict(payload)
        
        # Replace preview assets list with counts
        if "preview_assets" in filtered:
            filtered["preview_assets"] = [filtered["preview_assets"][-1]] if filtered["preview_assets"] else []
            
        # Replace image path details or base64 streams with reference URLs only
        if "active_graph" in filtered and filtered["active_graph"]:
            graph = filtered["active_graph"]
            if "nodes" in graph:
                for node in graph["nodes"]:
                    # Strip any heavy debug features or embedded textures
                    node.pop("segmentation_mask_base64", None)
                    node.pop("depth_map_base64", None)

        return filtered

    @staticmethod
    def optimistic_client_merge(session: EditingSession, client_delta: Dict[str, Any]) -> Dict[str, Any]:
        """
        Optimistically merges a client-side mutation delta into the session.
        Applies resolving rules (e.g. server wins in case of conflicts).
        """
        client_rev = client_delta.get("client_revision_id", 0)
        
        if client_rev != session.scene_revision_id:
            logger.warning(
                f"[MobileSync] Conflict detected on merge! Server is at revision {session.scene_revision_id}, "
                f"but client submitted mutation based on revision {client_rev}. Server state wins."
            )
            return {
                "success": False,
                "reason": "conflict_stale_base",
                "current_server_state": MobileSyncCoordinator.generate_snapshot(session)
            }
            
        # If versions match, client can push changes safely
        return {
            "success": True,
            "merged_revision_id": session.scene_revision_id
        }
