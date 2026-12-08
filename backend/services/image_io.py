"""Safe file handling shared by the analysis modules.

    check_upload(path)  -> None if the file can be analysed, else a readable reason
    load_upright(path)  -> the image as RGB, turned the way a person would view it
"""
import os

from PIL import Image, ImageOps, UnidentifiedImageError

SUPPORTED_FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "BMP", "TIFF", "GIF"}
MAX_FILE_MB = 25
MIN_SIDE = 64                 # smaller than this cannot hold readable content
MAX_PIXELS = 50_000_000       # about 50 megapixels


def check_upload(image_path):
    """Return None when the file is usable, otherwise a short message for the user."""
    if not isinstance(image_path, (str, os.PathLike)) or not os.path.isfile(image_path):
        return "File not found."
    size = os.path.getsize(image_path)
    if size == 0:
        return "The file is empty."
    if size > MAX_FILE_MB * 1024 * 1024:
        return f"The file is larger than {MAX_FILE_MB} MB."

    try:
        with Image.open(image_path) as img:
            image_format, (width, height) = img.format, img.size
            if image_format not in SUPPORTED_FORMATS:
                return f"Unsupported image format: {image_format}. Use JPEG or PNG."
            if min(width, height) < MIN_SIDE:
                return f"The image is too small ({width}x{height}). Minimum side is {MIN_SIDE} pixels."
            if width * height > MAX_PIXELS:
                return f"The image is too large ({width}x{height}). Maximum is about 50 megapixels."
            img.load()                      # decode fully: catches truncated or corrupt data
    except UnidentifiedImageError:
        return "This is not an image file. PDF and office documents are not supported yet."
    except Image.DecompressionBombError:
        return "The image is too large to open safely."
    except Exception as error:              # truncated or damaged file
        return f"The image file is damaged and cannot be read ({type(error).__name__})."
    return None


def load_upright(image_path):
    """Open the image as RGB with the EXIF rotation applied.

    Phone cameras often store a photo sideways plus an EXIF note saying how to
    turn it. Returns (image, was_rotated).
    """
    with Image.open(image_path) as img:
        orientation = img.getexif().get(0x0112, 1)
        upright = ImageOps.exif_transpose(img).convert("RGB")
    return upright, orientation not in (1, None)
