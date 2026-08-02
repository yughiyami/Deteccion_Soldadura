# `api` service image — FastAPI + ONNX Runtime + the CV modules (Slice 4a).
#
# Until Slice 4a this file built the Streamlit monolith. It now builds the API
# ONLY: Streamlit moved to `Dockerfile.ui`, which shares none of the heavy
# native stack below. The startup command is NOT written here — it lives in
# `docker/api-entrypoint.sh`, the single source of truth for `--workers 1`
# (see `api/runtime.py` and `tests/integration/test_api_workers_guard.py`).
FROM python:3.11-slim

# Set the working directory in the container
WORKDIR /app

# Native libraries. Two independent reasons, both load-bearing:
#
#   libgl1 / libglib2.0-0   OpenCV (Slice 3b) — `import cv2` fails without them.
#
#   the Pango/HarfBuzz set  WeasyPrint (Slice 4b, task 4b.4). WeasyPrint loads
#                           these through ctypes AT RENDER TIME, not at import
#                           time, so dropping one does not break the build or
#                           `import weasyprint` — it breaks the first ficha an
#                           operator downloads. `libgdk-pixbuf-2.0-0` is what
#                           decodes the annotated JPEG/PNG artifacts the ficha
#                           embeds. `libcairo2` is named by the design ADR;
#                           WeasyPrint >= 53 renders PDF through pydyf rather
#                           than cairo, so it is kept for the ADR's stated
#                           contract and for gdk-pixbuf's own linkage, not
#                           because write_pdf() calls into it.
#                           `fonts-dejavu-core` is NOT cosmetic: with no font
#                           installed the document renders as empty boxes.
#
# `tests/integration/test_dockerfile_weasyprint_guard.py` fails if any of them
# is removed from this list.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libharfbuzz0b \
    libgdk-pixbuf-2.0-0 \
    libcairo2 \
    shared-mime-info \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Copy the requirements file into the container
COPY requirements.txt .

# Install dependencies, then FORCE a single OpenCV variant (task 3b.7).
#
# `cv2.aruco` is load-bearing: Module A's homography alignment gate and Module
# B's px/mm calibration both call it, and it ships ONLY in
# opencv-contrib-python. But pip does not treat opencv-python,
# opencv-python-headless and opencv-contrib-python as mutually exclusive even
# though all three write the SAME cv2/ package: ultralytics drags in the bare
# wheel and roboflow pins the headless one, so a plain install lands all three.
# Neither requirements.txt nor constraints.txt can prevent that — a constraints
# file can pin a version, it cannot exclude a distribution.
#
# THE UNINSTALL ALONE IS NOT ENOUGH. Measured in this image on 2026-08-02: pip
# installs headless 4.10.0.84, then bare 5.0.0.93, then contrib 4.10.0.84, all
# into one cv2/ directory. `pip uninstall opencv-python` then deletes every path
# in the BARE wheel's RECORD — paths that now hold CONTRIB's files — so what
# survives is a mutilated cv2 that imports fine and raises
# `AttributeError: module 'cv2' has no attribute 'aruco'`. That is the exact
# runtime failure design.md set out to prevent, reproduced BY the documented fix.
#
# So: uninstall the two intruders, then reinstall contrib last with
# --force-reinstall, which rewrites every file it owns and is the final writer
# into cv2/. The version is read out of requirements.txt rather than repeated
# here, so the pin keeps exactly one source of truth.
#
# The smoke check is the point of the whole step: it instantiates a real ArUco
# dictionary, so any future regression fails the BUILD instead of failing a
# production capture at the calibration gate.
RUN pip install --no-cache-dir -r requirements.txt && \
    pip uninstall -y opencv-python opencv-python-headless && \
    grep '^opencv-contrib-python==' requirements.txt > /tmp/opencv-pin.txt && \
    pip install --no-cache-dir --force-reinstall --no-deps -r /tmp/opencv-pin.txt && \
    rm /tmp/opencv-pin.txt && \
    python -c "import cv2; d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50); assert d is not None, 'aruco dictionary unavailable'; print('OpenCV', cv2.__version__, 'with cv2.aruco OK')"

# Copy the rest of the application code
COPY . .

# Copy models
COPY models/ /app/models/

# The startup command is the script, not a CMD written here: `--workers 1` is a
# hard SQLite-concurrency constraint with exactly one source of truth.
RUN chmod +x /app/docker/api-entrypoint.sh

# Expose port 8000 for the API
EXPOSE 8000

# Define environment variables
ENV PYTHONUNBUFFERED=1 \
    INSPECTION_DATA_DIR=/app/data

CMD ["/app/docker/api-entrypoint.sh"]
