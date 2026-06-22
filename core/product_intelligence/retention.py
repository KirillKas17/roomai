from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from core.database.models import Project, Version, Task, AnalyticsEventDB
from core.database.repositories.product_repository import ProductRepository
from core.logging.logger import get_logger

logger = get_logger()

class RoomLifecycleManager:
    _instance: Optional['RoomLifecycleManager'] = None
    
    def __init__(self):
        self.triggers_enabled = True
    
    @classmethod
    def get_instance(cls) -> 'RoomLifecycleManager':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    async def get_room_history(self, project_id: str, session: AsyncSession) -> List[Dict[str, Any]]:
        stmt = select(Version).where(Version.project_id == project_id).order_by(Version.created_at.desc())
        result = await session.execute(stmt)
        versions = result.scalars().all()
        
        return [
            {
                'version_id': v.id,
                'version_number': v.version_number,
                'created_at': v.created_at.isoformat(),
                'room_total_price': v.config_snapshot.get('room_total_price') if v.config_snapshot else None
            }
            for v in versions
        ]
    
    async def suggest_improvements(
        self,
        project_id: str,
        session: AsyncSession
    ) -> Dict[str, Any]:
        stmt = select(Version).where(Version.project_id == project_id).order_by(Version.version_number.desc()).limit(1)
        result = await session.execute(stmt)
        latest_version = result.scalars().first()
        
        if not latest_version or not latest_version.scene_state:
            return {'suggestions': []}
        
        suggestions = []
        scene_state = latest_version.scene_state
        
        total_price = scene_state.get('room_total_price', 0)
        if total_price > 0 and total_price < 50000:
            suggestions.append({
                'type': 'budget_upgrade',
                'message': f'Could improve budget fit by upgrading {len(scene_state.get('items', []))} items',
                'priority': 'medium'
            })
        
        items = scene_state.get('items', [])
        styles = set()
        for item in items:
            style = (item.get('attributes') or {}).get('style')
            if style:
                styles.add(style)
        
        if len(styles) > 1:
            suggestions.append({
                'type': 'style_coherence',
                'message': 'Consider unifying styles for better room harmony',
                'priority': 'high'
            })
        
        return {'suggestions': suggestions, 'current_state': {'item_count': len(items), 'total_price': total_price}}

async def trigger_retention_events(
    project_id: str,
    session: AsyncSession,
    session_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    from api.analytics.tracker import track_async
    
    triggers = []
    manager = RoomLifecycleManager.get_instance()
    
    stmt = select(Project).where(Project.id == project_id)
    result = await session.execute(stmt)
    project = result.scalars().first()
    
    if not project:
        return triggers
    
    age_days = (datetime.utcnow() - project.created_at).days
    if age_days >= 7:
        triggers.append({'type': 'weekly_update', 'sent': True})
        await track_async(
            event_type='room_weekly_update',
            event_category='project',
            session_id=session_id,
            payload={'project_id': project_id, 'age_days': age_days}
        )
    
    suggestions = await manager.suggest_improvements(project_id, session)
    for suggestion in suggestions.get('suggestions', []):
        triggers.append({'type': 'improvement_suggestion', 'suggestion': suggestion})
    
    return triggers
