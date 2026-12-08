"""Image metadata analysis: format, dimensions, EXIF and editing-software hints."""
from PIL import Image, ExifTags

EDITING_SOFTWARE = [
    "photoshop", "gimp", "lightroom", "canva", "paint", "pixlr",
    "snapseed", "picsart", "affinity", "illustrator",
]


def extract_metadata(image_path):
    """Read basic image info and EXIF data. Returns a JSON-safe dict."""
    with Image.open(image_path) as img:
        result = {
            "format": img.format,
            "width": img.width,
            "height": img.height,
            "mode": img.mode,
        }
        exif = img.getexif()
        tags = dict(exif)
        tags.update(exif.get_ifd(0x8769))  # Exif sub-IFD: capture date, lens, ...

    exif_data = {}
    for tag_id, value in tags.items():
        if isinstance(value, bytes):
            continue
        name = ExifTags.TAGS.get(tag_id, str(tag_id))
        exif_data[name] = str(value)

    software = exif_data.get("Software")
    flags = []
    if not exif_data:
        flags.append("No EXIF data (stripped, screenshot, or generated image)")
    if software and any(name in software.lower() for name in EDITING_SOFTWARE):
        flags.append(f"Saved with editing software: {software}")

    result.update({
        "has_exif": bool(exif_data),
        "software": software,
        "camera": exif_data.get("Model"),
        "date_taken": exif_data.get("DateTimeOriginal") or exif_data.get("DateTime"),
        "exif": exif_data,
        "flags": flags,
    })
    return result
