import base64
import io
import os
import uuid
import asyncio
from typing import Any

from fastapi import APIRouter, Body, Form, HTTPException, Request, Depends
from PIL import Image
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from api.dto.models import SceneAnalysisDTO, InteractiveSegmentRequest, InteractiveSegmentResponse, SmartObjectAnalysisResponse, SmartObjectAnalyzeRequest, SmartObjectSegmentRequest, SmartObjectManualRequest
from core.config.manager import ConfigManager
from core.logging.logger import get_logger
from core.scene_analysis.analyzer import SceneAnalyzer
from core.vision.contours import extract_smooth_svg_path
from core.storage.asset_manager import AssetManager
from core.database.session import get_db
from api.analytics.tracker import track
from providers.vision.object_detection.yolo_provider import YOLOProvider
from providers.vision.sam_provider import SAMProvider
from providers.vision.gemini_vision_provider import GeminiVisionProvider
from api.dependencies import get_current_user

router = APIRouter(tags=['vision'])
config = ConfigManager.get_instance()
sam_provider = SAMProvider()
gemini_provider = GeminiVisionProvider()
yolo_provider = YOLOProvider.get_instance()
asset_manager = AssetManager.get_instance()
logger = get_logger()


def get_image_path(image_id: str) -> str:
    if not image_id:
        return None

    # 1. Handle asset:// URIs (Internal AssetManager resolution)
    if image_id.startswith('asset://'):
        return asset_manager.get_local_path(image_id)

    # 2. Handle /data/ relative URLs from frontend
    if image_id.startswith('/data/'):
        return asset_manager.get_local_path(image_id)

    # 3. Strict Sandbox Validation: Block any path outside project/storage root
    # even if it exists on disk.
    from core.security.validator import SecurityValidator
    try:
        storage_root = os.path.abspath(config.get('storage.root', 'data'))
        import tempfile
        temp_dir = os.path.abspath(tempfile.gettempdir())

        # If it's already an absolute path, verify it's within allowed dirs
        if os.path.isabs(image_id):
            local_path = os.path.abspath(image_id)
            if local_path.startswith(storage_root) or local_path.startswith(temp_dir):
                if os.path.exists(local_path):
                    return local_path
            logger.warning(f"Path traversal blocked: Absolute path {image_id} resolves outside sandbox.")
            return None

        # Resolve relative to storage_root
        local_path = os.path.abspath(os.path.join(storage_root, image_id))

        # Handle duplicate storage root name (e.g. data/data/...)
        storage_root_name = os.path.basename(storage_root)
        if not os.path.exists(local_path) and (image_id.startswith(storage_root_name + "/") or image_id.startswith(storage_root_name + "\\")):
            relative_without_root = image_id[len(storage_root_name) + 1:]
            local_path = os.path.abspath(os.path.join(storage_root, relative_without_root))

        if local_path.startswith(storage_root) or local_path.startswith(temp_dir):
            if os.path.exists(local_path):
                return local_path

    except Exception as e:
        logger.warning(f'Security check failed for path {image_id}: {e}')
        return None

    logger.warning(f'Access denied or path not found: {image_id}')
    return None


def extract_masked_color(image_path: str, mask_path: str) -> tuple[str, list[int]]:
    try:
        img = Image.open(image_path).convert('RGB')
        mask = Image.open(mask_path).convert('L')
        if img.size != mask.size:
            mask = mask.resize(img.size, Image.Resampling.NEAREST)
        img_arr = np.asarray(img)
        mask_arr = np.asarray(mask)
        masked_pixels = img_arr[mask_arr > 127]
        if len(masked_pixels) == 0:
            return '#ffffff', [255, 255, 255]
        mean_color = masked_pixels.mean(axis=0).astype(int)
        r, g, b = int(mean_color[0]), int(mean_color[1]), int(mean_color[2])
        color_hex = f'#{r:02x}{g:02x}{b:02x}'
        return color_hex, [r, g, b]
    except Exception as e:
        logger.error(f'Failed to extract color from mask: {e}')
        return '#ffffff', [255, 255, 255]


SUPPORTED_OBJECT_TYPES = {
    'bed', 'sofa', 'chair', 'armchair', 'nightstand', 'table', 'desk', 'cabinet',
    'dresser', 'lamp', 'floor lamp', 'curtain', 'curtains', 'blind', 'window',
    'door', 'plant', 'painting', 'artwork', 'mirror', 'rug', 'tv', 'television',
    'bookshelf'
}

LABEL_MAP = {
    'bed': 'Кровать',
    'sofa': 'Диван',
    'couch': 'Диван',
    'chair': 'Стул',
    'armchair': 'Кресло',
    'nightstand': 'Тумба',
    'table': 'Стол',
    'desk': 'Рабочий стол',
    'cabinet': 'Шкаф',
    'dresser': 'Комод',
    'lamp': 'Светильник',
    'floor lamp': 'Торшер',
    'curtain': 'Шторы',
    'curtains': 'Шторы',
    'blind': 'Жалюзи',
    'window': 'Окно',
    'door': 'Дверь',
    'plant': 'Растение',
    'painting': 'Картина',
    'artwork': 'Арт-объект',
    'mirror': 'Зеркало',
    'rug': 'Ковёр',
    'tv': 'Телевизор',
    'television': 'Телевизор',
    'bookshelf': 'Книжный шкаф',
}


def normalize_type(value: str) -> str:
    normalized = value.lower().replace('_', ' ').replace('-', ' ').strip()
    if normalized in SUPPORTED_OBJECT_TYPES:
        return normalized
    for key in SUPPORTED_OBJECT_TYPES:
        if key in normalized:
            return key
    return 'custom'


def normalize_bbox_1000(bbox: list[float], width: int, height: int) -> list[float] | None:
    if not bbox or len(bbox) != 4:
        return None
    ymin, xmin, ymax, xmax = [float(value) for value in bbox]
    if max(abs(ymin), abs(xmin), abs(ymax), abs(xmax)) <= 1.5:
        ymin, xmin, ymax, xmax = ymin * 1000, xmin * 1000, ymax * 1000, xmax * 1000
    x1 = max(0, min(width, xmin / 1000 * width))
    y1 = max(0, min(height, ymin / 1000 * height))
    x2 = max(0, min(width, xmax / 1000 * width))
    y2 = max(0, min(height, ymax / 1000 * height))
    if x2 <= x1 or y2 <= y1:
        return None
    pad = 12
    return [max(0, x1 - pad), max(0, y1 - pad), min(width - 1, x2 + pad), min(height - 1, y2 + pad)]


def bbox_to_normalized(bbox: list[float], width: int, height: int) -> list[float]:
    x1, y1, x2, y2 = [float(value) for value in bbox]
    return [
        max(0, min(100, x1 / width * 100)),
        max(0, min(100, y1 / height * 100)),
        max(0, min(100, (x2 - x1) / width * 100)),
        max(0, min(100, (y2 - y1) / height * 100)),
    ]


def bbox_from_mask(mask_path: str) -> list[float]:
    mask_img = Image.open(mask_path).convert('L')
    mask_arr = np.array(mask_img)
    rows, cols = np.where(mask_arr > 127)
    if len(rows) == 0 or len(cols) == 0:
        return [0, 0, float(mask_img.width - 1), float(mask_img.height - 1)]
    return [float(cols.min()), float(rows.min()), float(cols.max()), float(rows.max())]


async def resolve_image_from_payload(payload: dict) -> str:
    image_id = payload.get('image_id') or payload.get('image_path')
    if image_id:
        image_path = get_image_path(image_id)
        if image_path:
            return image_path

    image_base64 = payload.get('image_base64')
    if not image_base64:
        raise HTTPException(status_code=400, detail='Missing image_id, image_path, or image_base64')

    import base64
    import tempfile
    header, encoded = image_base64.split(',', 1) if ',' in image_base64 else ('', image_base64)
    mime = header.split(':', 1)[1].split(';', 1)[0] if ':' in header else 'image/png'
    ext = 'jpg' if 'jpeg' in mime else 'png'
    data = base64.b64decode(encoded)
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=f'.{ext}')
    temp_file.write(data)
    temp_file.close()
    return temp_file.name


def save_base64_mask(mask_base64: str, suffix: str = '.png') -> str:
    import base64
    import tempfile
    header, encoded = mask_base64.split(',', 1) if ',' in mask_base64 else ('', mask_base64)
    data = base64.b64decode(encoded)
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    temp_file.write(data)
    temp_file.close()
    return temp_file.name


def is_temp_path(path: str) -> bool:
    import tempfile
    return os.path.abspath(path).startswith(os.path.abspath(tempfile.gettempdir()))


@router.post('/analyze_scene', response_model=SceneAnalysisDTO)
async def analyze_scene(
    payload: dict[str, str] = Body(...),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    image_id = payload.get('image_path') or payload.get('image_id')
    session_id = payload.get('session_id')
    image_path = get_image_path(image_id) if image_id else None
    if not image_path:
        raise HTTPException(status_code=404, detail='Image not found')

    await track(
        event_type='scene_analyzed',
        event_category='vision',
        session_id=session_id,
        db=db,
        payload={'image_id': image_id}
    )

    return await SceneAnalyzer().analyze_scene(image_path)


def file_to_base64(filepath: str) -> str:
    if not filepath or not os.path.exists(filepath):
        return ""
    with open(filepath, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


@router.post('/detect_objects')
async def detect_objects(
    payload: dict = Body(...),
    user_id: str = Depends(get_current_user)
):
    image_id = payload.get("image_id") or payload.get("image_path")
    if not image_id:
        raise HTTPException(status_code=400, detail="Missing image_id")
    image_path = get_image_path(image_id)
    if not image_path:
        raise HTTPException(status_code=404, detail="Image not found")

    # Используем SceneAnalyzer для получения полного списка объектов с семантикой и SVG путями
    analysis = await SceneAnalyzer().analyze_scene(image_path)
    return {"objects": analysis.detected_objects}


@router.post('/select_object')
async def select_object(
    payload: dict = Body(...),
    user_id: str = Depends(get_current_user)
):
    image_id = payload.get("image_id") or payload.get("image_path")
    x = payload.get("x")
    y = payload.get("y")
    if not image_id or x is None or y is None:
        raise HTTPException(status_code=400, detail="Missing image_id, x, or y")

    image_path = get_image_path(image_id)
    if not image_path:
        raise HTTPException(status_code=404, detail="Image not found")

    objects = await yolo_provider.detect(image_path)
    found_object = None
    for obj in objects:
        bbox = obj.get("bbox")
        if bbox and len(bbox) == 4:
            xmin, ymin, xmax, ymax = bbox
            if xmin <= x <= xmax and ymin <= y <= ymax:
                found_object = obj
                break

    if not found_object:
        raise HTTPException(status_code=404, detail="No object found at the specified coordinate")

    mask_path = await sam_provider.click_segmentation(image_path, [{"x": x, "y": y, "label": 1}])
    mask_base64 = file_to_base64(mask_path)

    from core.vision.contours import extract_smooth_svg_path
    svg_path = extract_smooth_svg_path(mask_path)

    return {
        "object": found_object,
        "mask_path": asset_manager.get_public_url(mask_path),
        "mask_base64": mask_base64,
        "svg_path": svg_path
    }


@router.post('/segment_surface')
async def segment_surface(
    payload: dict = Body(...),
    user_id: str = Depends(get_current_user)
):
    image_id = payload.get("image_id") or payload.get("image_path")
    surface_type = payload.get("surface_type")
    if not image_id or not surface_type:
        raise HTTPException(status_code=400, detail="Missing image_id or surface_type")

    image_path = get_image_path(image_id)
    if not image_path:
        raise HTTPException(status_code=404, detail="Image not found")

    from providers.vision.segmentation_provider import SemanticSegmentationProvider
    seg_provider = SemanticSegmentationProvider()

    mask_path = await seg_provider.segment_surface(image_path, surface_type)
    if not mask_path:
        raise HTTPException(status_code=404, detail=f"Surface {surface_type} not found")

    mask_base64 = file_to_base64(mask_path)

    from core.vision.contours import extract_smooth_svg_path
    svg_path = extract_smooth_svg_path(mask_path)

    return {
        "mask_path": asset_manager.get_public_url(mask_path),
        "mask_base64": mask_base64,
        "svg_path": svg_path
    }


@router.post('/segment_image', response_model=InteractiveSegmentResponse)
async def segment_image(
    payload: InteractiveSegmentRequest = Body(...),
    user_id: str = Depends(get_current_user)
):
    image_id = payload.image_id
    image_path = get_image_path(image_id)
    if not image_path:
        raise HTTPException(status_code=404, detail="Image not found")

    # Attempt to load cached mask from VersionRepository scene_state if version_id is provided
    if payload.version_id:
        from core.database.session import AsyncSessionLocal
        from core.database.version_repository import VersionRepository

        async with AsyncSessionLocal() as session:
            repo = VersionRepository(session)
            version = await repo.get(payload.version_id)
            if version and version.scene_state:
                objects = version.scene_state.get("objects", [])
                # Find an object whose bounding box contains the click point
                click_pt = None
                if payload.click_coordinates and len(payload.click_coordinates) > 0:
                    click_pt = payload.click_coordinates[0]
                elif payload.x is not None and payload.y is not None:
                    click_pt = payload

                if click_pt:
                    for obj in objects:
                        bbox = obj.get("bbox")
                        if bbox and len(bbox) == 4:
                            xmin, ymin, xmax, ymax = bbox
                            if xmin <= click_pt.x <= xmax and ymin <= click_pt.y <= ymax:
                                mask_path = obj.get("mask_path")
                                if mask_path:
                                    local_mask_path = asset_manager.get_local_path(mask_path)
                                    if os.path.exists(local_mask_path):
                                        mask_base64 = file_to_base64(local_mask_path)
                                        color_hex, color_rgb = extract_masked_color(image_path, local_mask_path)

                                        from core.vision.contours import extract_smooth_svg_path
                                        svg_path = extract_smooth_svg_path(local_mask_path)

                                        return InteractiveSegmentResponse(
                                            object_id=obj.get("object_id") or f"custom_object_{uuid.uuid4().hex[:8]}",
                                            object_uuid=obj.get("object_uuid"),
                                            mask_path=asset_manager.get_public_url(mask_path),
                                            mask_base64=mask_base64,
                                            preview_base64=mask_base64,
                                            bbox=bbox,
                                            confidence=obj.get("confidence", 1.0),
                                            suggested_operations=["replace", "recolor", "remove"],
                                            color_hex=color_hex,
                                            color_rgb=color_rgb,
                                            svg_path=svg_path
                                        )

    # Fallback to SAM provider click segmentation
    points = []
    if payload.click_coordinates:
        for coord in payload.click_coordinates:
            points.append({"x": coord.x, "y": coord.y, "label": coord.label})
    elif payload.x is not None and payload.y is not None:
        points.append({"x": payload.x, "y": payload.y, "label": 1})

    if not points:
        raise HTTPException(status_code=400, detail="No coordinates provided for segmentation")

    mask_path = await sam_provider.click_segmentation(image_path, points)
    mask_base64 = file_to_base64(mask_path)

    # Calculate bounding box from mask
    try:
        mask_img = Image.open(mask_path).convert("L")
        mask_arr = np.array(mask_img)
        rows, cols = np.where(mask_arr > 127)
        if len(rows) > 0 and len(cols) > 0:
            bbox = [float(np.min(cols)), float(np.min(rows)), float(np.max(cols)), float(np.max(rows))]
        else:
            bbox = [0.0, 0.0, float(mask_img.width - 1), float(mask_img.height - 1)]
    except Exception as e:
        logger.error(f"Failed to calculate bbox from mask: {e}")
        bbox = [0.0, 0.0, 0.0, 0.0]

    color_hex, color_rgb = extract_masked_color(image_path, mask_path)

    from core.vision.contours import extract_smooth_svg_path
    svg_path = extract_smooth_svg_path(mask_path)

    return InteractiveSegmentResponse(
        object_id=f"custom_object_{uuid.uuid4().hex[:8]}",
        mask_path=asset_manager.get_public_url(mask_path),
        mask_base64=mask_base64,
        preview_base64=mask_base64,
        bbox=bbox,
        confidence=1.0,
        suggested_operations=["replace", "recolor", "remove"],
        color_hex=color_hex,
        color_rgb=color_rgb,
        svg_path=svg_path
    )


@router.post('/smart-object/analyze', response_model=SmartObjectAnalysisResponse)
async def analyze_smart_objects(
    payload: SmartObjectAnalyzeRequest = Body(...),
    user_id: str = Depends(get_current_user)
):
    image_path = await resolve_image_from_payload(payload.model_dump())
    try:
        detections = await gemini_provider.detect_objects(image_path)
    except Exception as exc:
        logger.error(f"Gemini Vision smart-object analysis failed: {exc}")
        raise HTTPException(status_code=502, detail='Gemini Vision analysis failed') from exc

    try:
        if not detections:
            return SmartObjectAnalysisResponse(objects=[])

        with Image.open(image_path) as image:
            width, height = image.size

        objects = []
        for detection in detections:
            label = detection.get('label') or detection.get('type') or 'object'
            object_type = normalize_type(label)
            if object_type == 'custom':
                continue
            raw_bbox = detection.get('bbox')
            bbox = normalize_bbox_1000(raw_bbox, width, height) if isinstance(raw_bbox, list) else None
            if not bbox:
                continue
            try:
                mask_path = await sam_provider.click_segmentation(image_path, box=bbox)
                mask_base64 = file_to_base64(mask_path)
                svg_path = extract_smooth_svg_path(mask_path)
                if not svg_path:
                    raise ValueError('Empty SVG contour')
            except Exception as exc:
                logger.error(f"SAM2 segmentation failed for {object_type}: {exc}")
                continue

            objects.append({
                'id': f"{object_type}-{uuid.uuid4().hex[:8]}",
                'type': object_type,
                'label': LABEL_MAP.get(object_type, label),
                'confidence': float(detection.get('confidence', 0.9)),
                'bbox': bbox_to_normalized(bbox, width, height),
                'mask': mask_base64,
                'mask_path': asset_manager.get_public_url(mask_path),
                'contour': svg_path,
                'svgPath': svg_path,
                'editable': True,
                'provider': 'gemini+sam2',
                'createdAt': int(uuid.uuid4().int >> 80)
            })

        return SmartObjectAnalysisResponse(objects=objects)
    finally:
        if is_temp_path(image_path):
            try:
                os.unlink(image_path)
            except OSError:
                pass


@router.post('/smart-object/segment')
async def segment_smart_object(payload: SmartObjectSegmentRequest = Body(...)):
    image_path = await resolve_image_from_payload(payload.model_dump())
    try:
        bbox = payload.bbox
        if not isinstance(bbox, list) or len(bbox) != 4:
            raise HTTPException(status_code=400, detail='Invalid bbox')

        with Image.open(image_path) as image:
            width, height = image.size

        x, y, object_width, object_height = [float(value) for value in bbox]
        pixel_bbox = [
            max(0, x / 100 * width),
            max(0, y / 100 * height),
            min(width - 1, (x + object_width) / 100 * width),
            min(height - 1, (y + object_height) / 100 * height),
        ]

        try:
            mask_path = await sam_provider.click_segmentation(image_path, box=pixel_bbox)
            mask_base64 = file_to_base64(mask_path)
            svg_path = extract_smooth_svg_path(mask_path)
            if not svg_path:
                raise ValueError('Empty SVG contour')
        except Exception as exc:
            logger.error(f"SAM2 smart-object segmentation failed: {exc}")
            raise HTTPException(status_code=502, detail='SAM2 segmentation failed') from exc

        mask_bbox = bbox_from_mask(mask_path)
        return {
            'mask': mask_base64,
            'maskPath': asset_manager.get_public_url(mask_path),
            'confidence': 1.0,
            'bbox': bbox_to_normalized(mask_bbox, width, height),
            'svgPath': svg_path,
        }
    finally:
        if is_temp_path(image_path):
            try:
                os.unlink(image_path)
            except OSError:
                pass


@router.post('/smart-object/manual')
async def manual_smart_object(payload: SmartObjectManualRequest = Body(...)):
    image_path = await resolve_image_from_payload(payload.model_dump())
    try:
        x = payload.x
        y = payload.y
        if x is None or y is None:
            raise HTTPException(status_code=400, detail='Missing marker point')

        with Image.open(image_path) as image:
            width, height = image.size

        point_x = max(0, min(width - 1, float(x) / 100 * width))
        point_y = max(0, min(height - 1, float(y) / 100 * height))
        crop_size = 256
        left = max(0, int(point_x) - crop_size // 2)
        top = max(0, int(point_y) - crop_size // 2)
        right = min(width, left + crop_size)
        bottom = min(height, top + crop_size)

        import tempfile
        temp_crop = tempfile.NamedTemporaryFile(delete=False, suffix='.jpg')
        temp_crop.close()
        with Image.open(image_path).convert('RGB') as source:
            crop = source.crop((left, top, right, bottom))
            crop.save(temp_crop.name, quality=88)

        object_type = 'custom'
        label = 'Новый объект'
        try:
            crop_detections = await gemini_provider.detect_objects(temp_crop.name)
            if crop_detections:
                candidate = crop_detections[0]
                object_type = normalize_type(candidate.get('label') or candidate.get('type') or 'custom')
                if object_type != 'custom':
                    label = LABEL_MAP.get(object_type, candidate.get('label') or object_type)
        except Exception as exc:
            logger.warning(f'Gemini manual object labeling failed: {exc}')
        finally:
            try:
                os.unlink(temp_crop.name)
            except OSError:
                pass

        try:
            mask_path = await sam_provider.click_segmentation(image_path, [{'x': int(point_x), 'y': int(point_y), 'label': 1}])
            mask_base64 = file_to_base64(mask_path)
            svg_path = extract_smooth_svg_path(mask_path)
            if not svg_path:
                raise ValueError('Empty SVG contour')
        except Exception as exc:
            logger.error(f'SAM2 manual object segmentation failed: {exc}')
            raise HTTPException(status_code=502, detail='SAM2 manual segmentation failed') from exc

        mask_bbox = bbox_from_mask(mask_path)
        return {
            'id': f"custom-{uuid.uuid4().hex[:8]}",
            'type': object_type,
            'label': label,
            'confidence': 0.92,
            'bbox': bbox_to_normalized(mask_bbox, width, height),
            'mask': mask_base64,
            'maskPath': asset_manager.get_public_url(mask_path),
            'contour': svg_path,
            'svgPath': svg_path,
            'editable': True,
            'provider': 'manual+gemini+sam2',
            'createdAt': int(uuid.uuid4().int >> 80)
        }
    finally:
        if is_temp_path(image_path):
            try:
                os.unlink(image_path)
            except OSError:
                pass

