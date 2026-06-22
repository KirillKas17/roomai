from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field
from core.router.scene_specification import SceneSpecification, SceneDelta, CameraConfiguration

class KeyframeDeltaSpecification(BaseModel):
    """
    Спецификация изменений (дельты) между ключевыми кадрами видео.
    """
    frame_index: int = Field(..., description="Индекс кадра в видеопоследовательности")
    timestamp_seconds: float = Field(..., description="Временная метка кадра в секундах")
    camera_override: Optional[CameraConfiguration] = Field(None, description="Изменение положения камеры в этом ключевом кадре")
    scene_delta: SceneDelta = Field(..., description="Дельта изменений сцены относительно предыдущего ключевого кадра")
    interpolation_type: str = Field("linear", description="Тип интерполяции между кадрами: 'linear', 'cubic', 'ease_in_out'")
    physics_simulation: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Параметры симуляции физики")

class VideoSpecification(BaseModel):
    """
    Полная спецификация для генерации/редактирования видео на основе изменений сцены.
    Позволяет описывать динамические переходы, анимацию и облет камеры.
    """
    video_id: str = Field(..., description="Уникальный идентификатор видео")
    fps: int = Field(30, description="Кадровая частота видео")
    duration_seconds: float = Field(..., description="Длительность видео в секундах")
    resolution_width: int = Field(768, description="Ширина разрешения видео")
    resolution_height: int = Field(768, description="Высота разрешения видео")
    
    # Базовое начальное состояние сцены
    initial_scene_spec: SceneSpecification = Field(..., description="Начальная спецификация сцены (кадр 0)")
    
    # Последовательность ключевых кадров
    keyframes: List[KeyframeDeltaSpecification] = Field(default_factory=list, description="Список изменений на ключевых кадрах")
    
    # Глобальные настройки рендеринга видео
    temporal_consistency_weight: float = Field(0.8, description="Вес консистентности кадров во времени (0.0 - 1.0)")
    motion_blur: bool = Field(False, description="Включение эффекта размытия движения")
    render_preset: str = Field("balanced", description="Пресет рендеринга видео")
