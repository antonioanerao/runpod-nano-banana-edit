import os
from pathlib import Path


def upload_dir() -> Path:
    return Path(
        os.getenv("UPLOAD_DIR")
        or os.getenv("SHARED_UPLOADS")
        or "/shared_uploads"
    )
