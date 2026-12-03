import uuid
from io import BytesIO
from PIL import Image, ImageOps
import boto3
from starlette.concurrency import run_in_threadpool
from config import settings

def _get_s3_client():
    return boto3.client(
        "s3",
        region_name=settings.s3_region,
        aws_access_key_id=(
            settings.s3_access_key_id.get_secret_value()
            if settings.s3_access_key_id
            else None
        ),
        aws_secret_access_key=(
            settings.s3_secret_access_key.get_secret_value()
            if settings.s3_secret_access_key
            else None
        ),
        endpoint_url=settings.s3_endpoint_url,
    )

# Processes an uploaded profile image: fixes orientation, crops/resizes it to
# a 300x300 JPEG, saves it with a random name and returns that filename.
def process_profile_image(content: bytes) -> tuple[bytes, str]:
    # Open the image from the in-memory bytes; "with" closes it when done
    with Image.open(BytesIO(content)) as original:
        # Fix rotation based on EXIF metadata (e.g. sideways phone photos)
        img = ImageOps.exif_transpose(original)

        # Crop and resize to a 300x300 square without distorting the image
        img = ImageOps.fit(img, (300, 300), method=Image.Resampling.LANCZOS)

        # JPEG doesn't support transparency or palettes: convert to RGB
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGB")

        # Random unique name to avoid collisions and untrusted user filenames
        filename = f"{uuid.uuid4().hex}.jpg"

        output = BytesIO()
        # Save as JPEG with good quality and optimized file size
        img.save(output, "JPEG", quality=85, optimize=True)
        output.seek(0)  # Go back to the start of the BytesIO buffer
        
    return output.read(), filename

def _upload_to_s3(file_bytes: bytes, key: str) -> None:
    s3 = _get_s3_client()
    s3.upload_fileobj(
        BytesIO(file_bytes),
        settings.s3_bucket_name,
        key,
        ExtraArgs={"ContentType": "image/jpeg"},
    )


def _delete_from_s3(key: str) -> None:
    s3 = _get_s3_client()
    s3.delete_object(Bucket=settings.s3_bucket_name, Key=key)

async def upload_profile_image(file_bytes: bytes, filename: str) -> None:
    key = f"profile_pics/{filename}"
    await run_in_threadpool(_upload_to_s3, file_bytes, key)


async def delete_profile_image(filename: str | None) -> None:
    if filename is None:
        return
    key = f"profile_pics/{filename}"
    await run_in_threadpool(_delete_from_s3, key)