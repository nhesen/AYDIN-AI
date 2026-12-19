"""Bounded, local-only screenshot reading. No image is sent to an AI provider."""
from __future__ import annotations

import base64
import binascii
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import warnings

from .deadline import available

MAX_BYTES = 1_000_000
_slots = threading.BoundedSemaphore(2)


class ImageError(ValueError):
    pass


def executable():
    found = shutil.which("tesseract")
    if found:
        return found
    if os.name == "nt":
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR/tesseract.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def redact(text):
    text = re.sub(r"\S*@\S*|\b(?:sk-|eyJ)\S+", "[gizli]", text)
    text = re.sub(r"(?i)((?:otp|pin|cvv|parol|şifrə|kod\w*)\s*[:=]\s*)\S+", r"\1[gizli]", text)
    text = re.sub(r"(?<!\w)(?:\+?\d[\s().-]*){4,}(?!\w)", "[gizli] ", text)
    text = re.sub(r"(?i)\b\d+(?:[.,]\d+)?\s*(?:azn|manat|qəpik|₼)", "[məbləğ]", text)
    return text.strip()


def extract(encoded):
    if len(encoded) > (MAX_BYTES + 2) // 3 * 4:
        raise ImageError("Şəkil 1 MB-dan böyükdür.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ImageError("Şəkil oxunmadı.") from None
    if not raw or len(raw) > MAX_BYTES:
        raise ImageError("Şəkil boşdur və ya 1 MB-dan böyükdür.")
    engine = executable()
    if not engine:
        raise ImageError("Lokal mətn oxuyucu quraşdırılmayıb. Tesseract OCR quraşdırın və ya mesajı söhbətə mətn kimi köçürün.")
    if not _slots.acquire(blocking=False):
        raise ImageError("Mətn oxuyucu məşğuldur. Bir qədər sonra təkrarlayın.")
    try:
        from PIL import Image, UnidentifiedImageError
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(raw)) as im:
                    if im.format not in {"PNG", "JPEG", "WEBP"} or im.width * im.height > 8_000_000:
                        raise ImageError("PNG, JPEG və ya WebP seçin; maksimum 8 milyon piksel.")
                    im.load()
                    clean = io.BytesIO()
                    im.convert("RGB").save(clean, format="PNG")
        except (OSError, UnidentifiedImageError, Image.DecompressionBombWarning, Image.DecompressionBombError):
            raise ImageError("Şəkil etibarlı deyil və ya həddən böyükdür.") from None
        budget = available(5.0)
        if budget <= 0:
            raise ImageError("Mətn oxuma vaxtı bitdi. Yenidən yoxlayın.")
        try:
            # Fixed command and language; subprocess.run kills and reaps on timeout.
            result = subprocess.run([engine, "stdin", "stdout", "-l", "eng", "--psm", "6"],
                                    input=clean.getvalue(), stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=budget, check=False,
                                    env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        except (OSError, subprocess.TimeoutExpired):
            raise ImageError("Mətn oxunmadı və ya vaxt bitdi. Mətni əl ilə köçürün.") from None
        text = redact(result.stdout.decode("utf-8", errors="replace"))[:3500]
        if result.returncode or not text:
            raise ImageError("Oxunaqlı mətn tapılmadı. Daha aydın şəkil seçin və ya mətni yazın.")
        return text
    finally:
        _slots.release()
