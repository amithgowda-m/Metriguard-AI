# Deployment

## Streamlit Community Cloud (the intended target)

### Prerequisites
- A GitHub repository containing this project
- A Streamlit Community Cloud account (free, signs in with GitHub)

### System dependencies
`packages.txt` installs two apt packages:

```text
libgl1
libglib2.0-0
```

`rapidocr` hard-depends on the full `opencv_python` build, which links
`libGL.so.1` and `libgthread-2.0.so.0` — neither present in Streamlit Cloud's base
image. Without them the app fails at import with
`ImportError: libGL.so.1: cannot open shared object file`.

These install in seconds. No Tesseract is needed — the OCR models ship inside the
`rapidocr` wheel, avoiding both the multi-hour Tesseract builds reported on
Community Cloud and any runtime model download.

**Do not pin both `opencv-python` and `opencv-python-headless`.** They install to the
same `cv2/` directory and the winner depends on install order, which is
non-deterministic across rebuilds.

### Steps

1. **Push to GitHub**
   ```bash
   git init && git add . && git commit -m "MetriGuard AI"
   git branch -M main
   git remote add origin https://github.com/Shreyas-learn/metriguard-ai.git
   git push -u origin main
   ```

2. **Create the app** at https://share.streamlit.io
   - Repository: `Shreyas-learn/metriguard-ai`
   - Branch: `main`
   - Main file path: `app.py`

3. **Set the Python version** — open **Advanced settings** and choose **3.14**.

   > Community Cloud sets the Python version in this dialog, not through
   > `runtime.txt`. It **cannot be changed after deployment** — to change it you must
   > delete the app and redeploy.

4. **Configure secrets** (Advanced settings → Secrets, TOML format):
   ```toml
   PROVIDER = "none"
   SEED_DEMO_DATA = "true"
   ```
   Or, to enable the optional LLM assist:
   ```toml
   PROVIDER = "gemini"
   MODEL = "gemini-3.5-flash-lite"
   GEMINI_API_KEY = "your-key"
   SEED_DEMO_DATA = "true"
   ```
   Secrets are editable later without a redeploy.

5. **Deploy.** First build is 3–6 minutes.

### Post-deployment checklist
- [ ] Sign-in page renders
- [ ] "Sign in as Inspector" works
- [ ] Dashboard shows seeded inspections
- [ ] New Inspection → Demo 2 → Analyse produces findings
- [ ] OCR Evidence tab highlights a selected text element
- [ ] Reports → Generate PDF downloads a valid file
- [ ] Camera capture prompts for permission (HTTPS only)
- [ ] No `libGL.so.1` error on first load (confirms `packages.txt` was applied)

## Constraints and consequences

| Constraint | Consequence | Mitigation |
| --- | --- | --- |
| Ephemeral filesystem | SQLite is recreated on restart/redeploy | Demo data re-seeds automatically. For durability set `DATABASE_URL` to managed PostgreSQL |
| ~1 GB memory | torch/paddle OCR is not viable | RapidOCR on ONNX Runtime fits comfortably |
| Sleeps when idle | First request after sleep ≈ 30 s | Warm the app 5 minutes before a demo |
| CPU only | No GPU | Pipeline is CPU-native, ~0.4 s/image |
| Single process | Not sized for many concurrent users | Fine for demonstration and pilot use |

## Migrating to production

### PostgreSQL
```bash
DATABASE_URL=postgresql+psycopg://user:pass@host:5432/metriguard
```
No model changes are required — every column type is portable and `LargeBinary`
maps to `BYTEA`. Add `psycopg[binary]` to `requirements.txt`.

### Object storage for images
Replace the `image_data` / `processed_data` BLOB columns with object keys and add a
storage adapter. The only writers are `pipeline._persist_images` and
`repository.add_manual_evidence`.

### Container deployment
```dockerfile
FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8501
HEALTHCHECK CMD curl --fail http://localhost:8501/healthz || exit 1
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```
`opencv-python-headless` is already used, so no GUI libraries are needed in the image.

### Before any real enforcement use
- Replace the built-in auth with an identity provider (SSO/OIDC)
- Signed server-side sessions rather than Streamlit session state
- Encryption at rest, rate limiting on sign-in, account lockout
- Rotate out the published demo credentials
- Independent security review
