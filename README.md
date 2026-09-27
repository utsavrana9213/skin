# ToneForge

A free, self-hostable Flask website for transferring a locally extracted skin tone from a reference image onto uncolored character line art.

## Features

- Free offline generative image-to-image skin transfer through the bundled stable-diffusion.cpp provider.
- In-memory image processing with Flask, OpenCV, NumPy, and Pillow.
- Drag-and-drop uploads for character art and reference images.
- Preview/download page with preserved linework.
- Local prompt interpreter for refinements such as freckles, spots, warm/cool undertones, gradients, and lighter/deeper shade changes.

## Run Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

No API key is required. The skin-transfer Apply and Regenerate actions use the same bundled local model as character generation. `IMAGE_EDIT_PROVIDER=local` is the default. Gemini remains an optional replaceable provider when explicitly selected with `IMAGE_EDIT_PROVIDER=gemini`, `GEMINI_API_KEY`, and `GEMINI_IMAGE_MODEL`. Reference, target, mask, and generated images are processed in temporary memory/files and are automatically removed.

## Deploy

Use a free Python host such as Render, Replit, or PythonAnywhere.

Render start command:

```bash
gunicorn app:app
```

## Privacy

Uploads and outputs are processed in memory for each request. The app does not include analytics, authentication, a database, or server-side file storage.

## Limitations

Automatic skin-region detection works best on clean, enclosed, light line-art regions. Arbitrary art can require manual cleanup or a future mask-painting tool for exact region control.
# skin
