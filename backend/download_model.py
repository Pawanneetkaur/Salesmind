"""Download the Vosk small English model (~40 MB) once, before first run."""
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
DEST = Path(__file__).parent / "models"

if (DEST / "vosk-model-small-en-us-0.15").exists():
    print("Model already downloaded.")
else:
    DEST.mkdir(exist_ok=True)
    print(f"Downloading {URL} (~40 MB)...")
    data = urllib.request.urlopen(URL).read()
    zipfile.ZipFile(io.BytesIO(data)).extractall(DEST)
    print(f"Done -> {DEST / 'vosk-model-small-en-us-0.15'}")
