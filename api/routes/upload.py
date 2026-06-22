import httpx
from fastapi import APIRouter, File, HTTPException, UploadFile, BackgroundTasks, Request
from pydantic import BaseModel

from core.exceptions.base import ValidationException
from core.logging.logger import get_logger
from core.security.validator import SecurityValidator
from core.storage.asset_manager import AssetManager
from api.dependencies import get_current_user
from fastapi import APIRouter, File, HTTPException, UploadFile, BackgroundTasks, Request, Depends
asset_manager = AssetManager.get_instance()
logger = get_logger()
router = APIRouter()

class URLUploadRequest(BaseModel):
    url: str

async def warmup_uploaded_image(image_uri: str):
    """
    Background task to warm up YOLO object detection and SAM2 embeddings.
    """
    try:
        from core.storage.asset_manager import AssetManager
        from providers.vision.object_detection.yolo_provider import YOLOProvider
        from providers.vision.sam_provider import SAMProvider

        asset_mgr = AssetManager.get_instance()
        local_path = asset_mgr.get_local_path(image_uri)

        # 1. Warm up YOLO detection
        yolo = YOLOProvider.get_instance()
        logger.info(f"[Warmup Task] Triggering background YOLO detection for: {local_path}")
        await yolo.detect(local_path)

        # 2. Warm up SAM2 embeddings
        sam = SAMProvider()
        logger.info(f"[Warmup Task] Triggering background SAM2 embedding pre-encoding for: {local_path}")
        await sam.preload_features(local_path)

    except Exception as e:
        logger.error(f"[Warmup Task] Background warmup failed for {image_uri}: {e}")

async def strip_metadata_and_save(file_content: bytes, uri: str, asset_mgr: AssetManager) -> str:
    """Removes EXIF and other metadata from image before saving to S3 for privacy/security."""
    from PIL import Image
    import io

    img = Image.open(io.BytesIO(file_content))
    # This effectively removes all EXIF and metadata
    data = list(img.getdata())
    img_without_exif = Image.new(img.mode, img.size)
    img_without_exif.putdata(data)

    clean_buffer = io.BytesIO()
    # Save as JPEG for better compression/standardization in cloud
    img_without_exif.save(clean_buffer, format="JPEG", quality=90)
    clean_buffer.seek(0)

    return await asset_mgr.save_asset(uri, clean_buffer)

@router.post("/")
async def upload_file(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user)
):
    try:
        # --- Unified Rate Protection ---
        from core.cache.service import MemoryCache
        cache = MemoryCache.get_instance()
        upload_key = f"upload_limit:{user_id}"

        current_uploads = await cache.get(upload_key) or 0
        if int(current_uploads) > 30: # Slightly relaxed global limit
             logger.warning(f"Upload blocked for user {user_id}: Rate limit exceeded.")
             raise HTTPException(status_code=429, detail="Too many uploads. Please try again later.")

        await cache.set(upload_key, int(current_uploads) + 1, ttl=3600)
        # ---------------------------

        content = await file.read()
        security = SecurityValidator()
        security.validate_upload(len(content), file.content_type, file.filename, content=content)

        uri = asset_manager.create_uri(None, "uploads", "jpg")
        saved_uri = await strip_metadata_and_save(content, uri, asset_manager)

        background_tasks.add_task(warmup_uploaded_image, saved_uri)
        return {"filename": file.filename, "path": asset_manager.get_public_url(saved_uri)}
    except ValidationException as ve:
        raise HTTPException(status_code=400, detail=ve.message) from ve
    except Exception as e:
        logger.error(f"Upload failed: {e!s}")
        raise HTTPException(status_code=500, detail="Upload failed") from e

@router.post("/mask")
async def upload_mask(
    request: Request,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user)
):
    try:
        # --- Rate Protection ---
        from core.cache.service import MemoryCache
        cache = MemoryCache.get_instance()
        upload_key = f"upload_limit:mask:{user_id}"

        count = await cache.get(upload_key) or 0
        if int(count) > 50:
            raise HTTPException(status_code=429, detail="Too many mask uploads.")
        await cache.set(upload_key, int(count) + 1, ttl=3600)
        # -----------------------

        # Validate upload
        content = await file.read()
        file_size = len(content)
        security = SecurityValidator()
        security.validate_upload(file_size, file.content_type, file.filename, content=content)
        await file.seek(0)

        ext = file.filename.split('.')[-1] if '.' in file.filename else 'png'
        uri = asset_manager.create_uri(None, "masks", ext)
        saved_uri = await asset_manager.save_asset(uri, file.file)
        return {"mask_id": uri.split("_")[-1].split('.')[0], "path": asset_manager.get_public_url(saved_uri)}
    except ValidationException as ve:
        raise HTTPException(status_code=400, detail=ve.message) from ve
    except Exception as e:
        logger.error(f"Mask upload failed: {e!s}")
        raise HTTPException(status_code=500, detail="Mask upload failed") from e

@router.post("/reference")
async def upload_reference(
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user)
):
    try:
        # Validate upload
        content = await file.read()
        file_size = len(content)
        security = SecurityValidator()
        security.validate_upload(file_size, file.content_type, file.filename, content=content)
        await file.seek(0) # Reset to beginning

        ext = file.filename.split('.')[-1] if '.' in file.filename else 'png'
        uri = asset_manager.create_uri(None, "references", ext)
        saved_uri = await asset_manager.save_asset(uri, file.file)
        return {"reference_path": saved_uri, "path": asset_manager.get_public_url(saved_uri)}
    except ValidationException as ve:
        raise HTTPException(status_code=400, detail=ve.message) from ve
    except Exception as e:
        logger.error(f"Reference upload failed: {e!s}")
        raise HTTPException(status_code=500, detail="Reference upload failed") from e

@router.post("/url")
async def upload_url(
    payload: URLUploadRequest,
    user_id: str = Depends(get_current_user)
):
    try:
        security = SecurityValidator()
        if not security.validate_url(payload.url):
            logger.warning(f"Blocked suspicious URL upload attempt: {payload.url}")
            raise HTTPException(status_code=400, detail="Invalid or restricted URL")

        logger.info(f"Downloading reference from URL: {payload.url}")
        # PRODUCTION: Disable follow_redirects to prevent SSRF bypasses via redirection to local IPs
        async with httpx.AsyncClient(follow_redirects=False) as client:
            response = await client.get(payload.url, timeout=10.0)
            if response.is_redirect:
                logger.warning(f"SSRF Protection: Blocked redirect for URL {payload.url}")
                raise HTTPException(status_code=400, detail="Redirects are not allowed for security reasons")

            if response.status_code != 200:
                raise HTTPException(status_code=400, detail=f"Failed to fetch image: HTTP {response.status_code}")

            content = response.content
            content_type = response.headers.get("content-type", "image/png")

        ext = "png"
        if "jpeg" in content_type or "jpg" in content_type:
            ext = "jpg"
        elif "webp" in content_type:
            ext = "webp"

        # Validate downloaded content
        security = SecurityValidator()
        security.validate_upload(len(content), content_type, f"downloaded.{ext}", content=content)

        uri = asset_manager.create_uri(None, "references", ext)
        import io
        saved_uri = await asset_manager.save_asset(uri, io.BytesIO(content))
        return {"reference_path": saved_uri, "path": asset_manager.get_public_url(saved_uri)}
    except ValidationException as ve:
        raise HTTPException(status_code=400, detail=ve.message) from ve
    except Exception as e:
        logger.error(f"URL Upload failed: {e!s}")
        raise HTTPException(status_code=500, detail=f"Failed to download image from URL: {str(e)}")
