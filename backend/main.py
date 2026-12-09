import base64
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parent
SERVICES = ROOT / "services"
sys.path.insert(0, str(SERVICES))

from pipeline import analyze_image, analyze_invoice
from evidence import create_evidence_image
from ai_detector import model_status, predict_ai_image

APP_VERSION = "1.0.0"
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}

app = FastAPI(
    title="DeepfakeVerify API",
    description="Image forensics and invoice consistency analysis. Results are indicators, not proof of authenticity.",
    version=APP_VERSION,
)

origins = [x.strip() for x in os.getenv("FRONTEND_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins else ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {"message": "DeepfakeVerify API is running", "version": APP_VERSION, "docs": "/docs"}

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/api/capabilities")
def capabilities():
    return {
        "image_forensics": True,
        "invoice_ocr": True,
        "ai_generated_image_model": model_status()["available"],
        "ai_model_note": model_status()["reason"],
        "supported_formats": sorted(ALLOWED_EXTENSIONS),
        "max_upload_mb": MAX_UPLOAD_MB,
    }

def image_data_url(path: str | None) -> str | None:
    """Read a generated PNG and return it as a data URL, then delete the file.

    Sending the picture inside the JSON keeps server paths private and needs no
    static file hosting, so it works the same locally and on Render.
    """
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as handle:
            encoded = base64.b64encode(handle.read()).decode("ascii")
        return f"data:image/png;base64,{encoded}"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


async def save_upload(file: UploadFile) -> tuple[str, str]:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported file type. Upload a JPG, PNG, WEBP, BMP, or TIFF image.")
    content = await file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {MAX_UPLOAD_MB} MB.")
    temp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        temp.write(content)
        temp.close()
    except Exception:
        temp.close()
        os.unlink(temp.name)
        raise
    return temp.name, file.filename or "uploaded-image"

@app.post("/api/analyze")
async def analyze(file: UploadFile = File(...)):
    temp_path = None
    try:
        temp_path, original_name = await save_upload(file)
        image_result = analyze_image(temp_path, output_dir=str(ROOT / "outputs"))
        if image_result.get("status") != "ok":
            raise HTTPException(status_code=422, detail=image_result.get("error") or "Image analysis failed.")

        invoice_result = analyze_invoice(temp_path)
        evidence_path = None
        if invoice_result.get("status") == "ok":
            evidence_path = create_evidence_image(
                temp_path, image_result, invoice_result,
                output_dir=str(ROOT / "outputs")
            )

        # Keep server-local paths out of the public JSON response.
        ela = dict(image_result.get("ela") or {})
        ela_image = image_data_url(ela.pop("ela_image_path", None))
        evidence_image = image_data_url(evidence_path)
        ai_status = model_status()
        ai_result = predict_ai_image(temp_path) if ai_status["available"] else {
            "status": "not_configured",
            "message": ai_status["reason"]
        }
        # One overall line for the reviewer: any indicator means "look closer".
        indicators = list(image_result.get("flags", []))
        if invoice_result.get("status") == "ok":
            indicators += invoice_result.get("flags", [])
        if ai_result.get("status") == "ok" and ai_result.get("label") == "AI_GENERATED":
            indicators.append(
                f"AI model: classified as AI-generated ({ai_result['confidence'] * 100:.0f}% confidence)")
        final_assessment = {
            "level": "review" if indicators else "clear",
            "label": "Manual review recommended" if indicators else "No indicators found",
            "indicators": indicators,
        }

        result = {
            "file_name": original_name,
            "final_assessment": final_assessment,
            "evidence_image": evidence_image,
            "ela_image": ela_image,
            "image_forensics": {
                "metadata": image_result.get("metadata"),
                "ela": ela,
                "flags": image_result.get("flags", []),
            },
            "document_analysis": {
                "status": invoice_result.get("status"),
                "fields": invoice_result.get("fields"),
                "validation": invoice_result.get("validation"),
                "ocr_confidence": invoice_result.get("ocr_confidence"),
                "raw_text": invoice_result.get("raw_text", []),
                "flags": invoice_result.get("flags", []),
            },
            "ai_detection": ai_result,
            "evidence_image_available": evidence_image is not None,
            "disclaimer": "These checks identify technical indicators and document inconsistencies. They do not prove whether a file is authentic or AI-generated.",
        }
        return result
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
