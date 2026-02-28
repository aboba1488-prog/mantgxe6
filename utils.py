import os
import secrets
from pathlib import Path

from werkzeug.utils import secure_filename


ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "gif"}


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_image(file_storage, upload_folder: str) -> str | None:
    """Save uploaded image to upload_folder and return path relative to static/ or None."""
    if not file_storage or file_storage.filename == "":
        return None

    if not allowed_file(file_storage.filename):
        return None

    filename = secure_filename(file_storage.filename)
    random_hex = secrets.token_hex(8)
    ext = filename.rsplit(".", 1)[1].lower()
    new_name = f"{random_hex}.{ext}"

    dest_dir = Path(upload_folder)
    dest_dir.mkdir(parents=True, exist_ok=True)

    file_path = dest_dir / new_name
    file_storage.save(file_path)

    # Return path relative to static/
    # If upload_folder ends with "static/uploads", relative will be "uploads/<file>"
    try:
        static_path = Path(upload_folder)
        while static_path.name != "static" and static_path.parent != static_path:
            static_path = static_path.parent
        rel_path = file_path.relative_to(static_path)
    except ValueError:
        # Fallback: return filename only
        rel_path = Path("uploads") / new_name

    return str(rel_path).replace(os.sep, "/")


def delete_image(static_folder: str, image_url: str | None) -> None:
    """Delete image file from disk if it exists."""
    if not image_url:
        return
    file_path = Path(static_folder) / image_url
    try:
        if file_path.exists() and file_path.is_file():
            file_path.unlink()
    except OSError:
        # Swallow file deletion errors to avoid breaking main logic.
        pass

