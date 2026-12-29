FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir kokoro-onnx==0.4.9 soundfile==0.13.1 opencv-python-headless==4.10.0.84 pillow==11.0.0
