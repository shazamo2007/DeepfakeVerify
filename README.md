# DeepfakeVerify — integrated MVP

A React + FastAPI app that combines the supplied Member 2 image-forensics / invoice-analysis code with a web UI.

## Included now

- Image metadata and EXIF inspection.
- JPEG Error Level Analysis (ELA).
- EasyOCR extraction for invoice-like images.
- Invoice field extraction and arithmetic/date checks.
- Evidence image generation inside the backend.
- React upload UI and FastAPI endpoint.
- Render deployment configuration (`render.yaml`).

## Important: AI model status

The supplied AI Detection notebook trains a MobileNetV2 classifier on CIFAKE and reports:
- Accuracy: 95.49%
- Precision: 96.89%
- Recall: 94.00%
- F1: 95.42%
- Confusion matrix: `[[9698, 302], [600, 9400]]`

However, the uploaded material contained the notebook, not the exported `deepfake_mobilenetv2.keras` weights file. Therefore AI-generated-image inference is explicitly marked **Not connected** in this version. Do not present the notebook metrics as a live prediction for a user's uploaded image.

To enable it, export/download the trained file from Colab and place it at:
`backend/models/deepfake_mobilenetv2.keras`
The API already includes an optional lazy model loader. After placing the weights file, install the optional AI dependency from `backend`:

```powershell
python -m pip install -r requirements-ai.txt
```

Restart the backend. `GET /api/capabilities` should then report `ai_generated_image_model: true`. The notebook's model input is 96x96 RGB, sigmoid threshold 0.5, with MobileNetV2 preprocessing embedded in the saved model.

## Local setup — Windows PowerShell

### 1. Backend

Open a terminal:

```powershell
cd "D:\DeepfakeVerify_Final\backend"
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

If `py -3.11` is unavailable, install Python 3.11 or use `py -3.12 -m venv .venv` and continue.

Check:
- http://127.0.0.1:8000/health
- http://127.0.0.1:8000/docs

**EasyOCR first-run note:** the first invoice OCR request may download OCR model files. Allow internet access and wait for the first run. EasyOCR/PyTorch are large dependencies; local installation and cloud memory usage can take time.

### 2. Frontend

Open a second terminal:

```powershell
cd "D:\DeepfakeVerify_Final\frontend"
npm install
```

Create a file named `.env` in the `frontend` folder with:

```env
VITE_API_URL=http://localhost:8000
```

Then run:

```powershell
npm run dev
```

Open the local Vite URL shown in the terminal (normally http://localhost:5173).

Keep both terminals running.

## Run the self-test for the supplied forensics code

From `backend`:

```powershell
python services\test_member2.py --fast
```

The full tests include EasyOCR and can take longer / download OCR weights:

```powershell
python services\test_member2.py
```

## GitHub

From the project root:

```powershell
git init
git add .
git commit -m "Initial integrated DeepfakeVerify MVP"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/DeepfakeVerify.git
git push -u origin main
```

Replace the repository URL with your own. Do not commit `.env`, `.venv`, model weights, or API secrets.

## Deploy on Render

The repository includes `render.yaml` (Blueprint) for a two-service deployment.

1. Push the project to GitHub.
2. In Render, choose **New → Blueprint** and connect the repository.
3. Review the two services:
   - `deepfakeverify-api` (Python web service)
   - `deepfakeverify-frontend` (static site)
4. Deploy the backend first. Copy its public URL.
5. In the frontend service environment, set `VITE_API_URL` to the backend URL (no trailing slash), then redeploy the frontend.
6. Set backend `FRONTEND_ORIGINS` to the frontend public URL if you want to restrict CORS (optional; default `*` is permissive for the MVP).
7. Test `https://YOUR-BACKEND.onrender.com/health`, then open the frontend URL.

### Render resource warning

EasyOCR depends on PyTorch and downloads OCR weights on first use. The free Render instance may run out of memory or be too constrained for reliable OCR. Use a service with sufficient RAM (2 GB or more is a safer starting point), or deploy the image-forensics endpoint separately and keep OCR local until hosting resources are confirmed. The AI MobileNet model is not deployed in this package because the actual model file was not supplied.

## API

- `GET /` — service information
- `GET /health` — health check
- `GET /api/capabilities` — enabled capabilities
- `POST /api/analyze` — multipart field `file` with an image

Supported image formats: JPG/JPEG, PNG, WEBP, BMP, TIFF, GIF. PDF is not supported by the supplied OCR/forensics pipeline.

## Method limitations

- ELA is only treated as meaningful for JPEG; it is not proof of editing.
- Missing EXIF is common and does not prove an image is generated or manipulated.
- Editing-software EXIF tags can be absent, changed, or spoofed.
- Invoice validation currently supports the supplied invoice layout and assumes 14% tax.
- OCR may misread fields; inspect extracted text and source document.
- A `Passed` invoice check does not prove the invoice is genuine.
- AI-generated image detection remains disabled until the exported model file and optional TensorFlow dependency are installed. CIFAKE results do not guarantee generalization to other generators.
