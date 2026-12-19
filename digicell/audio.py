"""Bounded Azerbaijani dictation. Audio is transient and never authorizes a payment."""
from __future__ import annotations

import base64
import binascii
import http.client
import io
import json
import os
import re
import secrets
import ssl
import struct
import threading
import time
import wave

from . import config
from .deadline import available
from .state import key

MODEL = "gpt-transcribe"
RATE = 16000
MAX_SECONDS = 60
MAX_BYTES = RATE * 2 * MAX_SECONDS + 4096
MAX_ENCODED = (MAX_BYTES + 2) // 3 * 4
CONTEXT = (
    "Azərbaycan dilində mobil rabitə, internet paketləri, tariflər və balans barədə müştəri danışığı. "
    "Danışıq Azərbaycan əlifbası ilə olduğu kimi yazılır, başqa dilə tərcümə edilmir. "
    "Məbləğlər, ölçü vahidləri, inkar və düzəliş sözləri danışanın dediyi kimi saxlanılır."
)
KEYWORDS = ("DigiCell", "Azercell", "gigabayt", "meqabayt", "qəpik", "pulqabı", "rominq")
_slots = threading.BoundedSemaphore(2)
_tls = ssl.create_default_context()


class AudioError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def validate(encoded):
    if not isinstance(encoded, str) or len(encoded) > MAX_ENCODED:
        raise AudioError("Səs yazısı çox böyükdür. Maksimum 60 saniyə göndərin.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_BYTES:
            raise ValueError()
        with wave.open(io.BytesIO(raw), "rb") as audio:
            frames = audio.getnframes()
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getcomptype()) != (1, 2, RATE, "NONE"):
                raise ValueError()
            if not RATE * .3 <= frames <= RATE * MAX_SECONDS:
                raise ValueError()
            pcm = audio.readframes(frames)
            if len(pcm) != frames * 2:
                raise ValueError()
    except (ValueError, binascii.Error, EOFError, OSError, wave.Error, struct.error):
        raise AudioError("Səs oxunmadı. 0,3–60 saniyəlik yazı seçin və yenidən yoxlayın.") from None
    # Reject digital silence/DC without mistaking low-volume speech for silence.
    lo, hi = 32767, -32768
    for (sample,) in struct.iter_unpack("<h", pcm):
        lo, hi = min(lo, sample), max(hi, sample)
    if hi - lo < 8:
        raise AudioError("Səs eşidilmir. Mikrofona yaxın danışıb yenidən yazın.")
    clean = io.BytesIO()
    with wave.open(clean, "wb") as audio:
        audio.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        audio.writeframes(pcm)
    return clean.getvalue()


def redact(text):
    # Preserve amounts, decimals and negations; never rewrite the customer's intent.
    text = re.sub(r"\b(?:sk-[\w-]{8,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)\b", "[gizli]", text, flags=re.I)
    text = re.sub(r"(?:api[_ -]?key|account[_ -]?token|bearer)\s*[\"':= ]+\S+", "[gizli]", text, flags=re.I)
    text = re.sub(r"[^\s@]+@[^\s@]+\.[^\s@]+", "[gizli]", text)
    text = re.sub(r"(?:\+?994|0)[\s(.-]*\d{2}[)\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}\b", "[gizli]", text)
    return re.sub(r"((?:otp|pin|parol|şifrə|(?:təsdiq |sınaq )?kod(?:u|um|udur)?|code)[\s:=-]*)(?:\d[ -]?){3,}\d",
                  r"\1[gizli]", text, flags=re.I).strip()


def multipart(wav):
    boundary = "digicell-" + secrets.token_hex(20)
    fields = [("model", MODEL), ("response_format", "json"),
              ("languages[]", "az"), ("prompt", CONTEXT)]
    fields += [("keywords[]", term) for term in KEYWORDS]
    body = bytearray()
    for name, value in fields:
        body.extend((f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n').encode())
    body.extend((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="voice.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode())
    body.extend(wav)
    body.extend(f"\r\n--{boundary}--\r\n".encode())
    return boundary, bytes(body)


def transcribe(wav):
    token = os.environ.get("OPENAI_API_KEY", "").strip()
    if not config.openai_key_configured():
        raise AudioError("Səsli giriş üçün serverdə OpenAI açarı düzgün qurulmayıb. Hələlik mətni yazın.", 503)
    if not _slots.acquire(blocking=False):
        raise AudioError("Səsli giriş məşğuldur. Bir qədər sonra yenidən yoxlayın.", 429)
    conn = None
    try:
        timeout = available(25)
        if timeout < 1:
            raise TimeoutError()
        end = time.monotonic() + timeout
        boundary, body = multipart(wav)
        conn = http.client.HTTPSConnection("api.openai.com", timeout=timeout, context=_tls)
        conn.request("POST", "/v1/audio/transcriptions", body, {
            "Authorization": "Bearer " + token,
            "Content-Type": "multipart/form-data; boundary=" + boundary,
            "Accept": "application/json",
        })
        response = conn.getresponse()
        if response.status in (401, 403):
            raise AudioError("Serverin səs xidmətinə girişi təsdiqlənmədi. Administrator açarı və icazələri yoxlamalıdır.", 503)
        if response.status == 400:
            raise AudioError("Səs xidməti yazını qəbul etmədi. Yenidən yazın və ya mətni daxil edin.", 502)
        if response.status != 200:
            raise AudioError("Səs hazırda mətnə çevrilmədi. Bir qədər sonra yoxlayın və ya mətni yazın.", 503)
        data = bytearray()
        while True:
            left = min(available(25), end - time.monotonic())
            if left <= 0:
                raise TimeoutError()
            if conn.sock is not None:
                conn.sock.settimeout(left)
            chunk = response.read1(min(4096, 65537 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > 65536:
                raise ValueError()
        result = json.loads(data)
        text = result.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 4096:
            raise AudioError("Danışıq aydın tanınmadı. Yenidən yazın və ya mətni daxil edin.", 422)
        return redact(text)
    except AudioError:
        raise
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
        raise AudioError("Səs çevrilərkən bağlantı kəsildi. Mətni yazın və ya yenidən yoxlayın.", 503) from None
    finally:
        if conn:
            conn.close()
        _slots.release()


def dictation(store, session, client_id, encoded):
    if not store.snapshot("ui", session).get("sid"):
        raise AudioError("Yeni söhbət başladın.", 410)
    wav = validate(encoded)
    if not config.openai_key_configured():
        raise AudioError("Səsli giriş üçün serverdə OpenAI açarı düzgün qurulmayıb. Hələlik mətni yazın.", 503)
    # No transcript/audio in durable storage; reserve before any paid request.
    # One attempt per ID, even after an unknown response or worker restart.
    # A separate expiring receipt keeps duplicate protection independent of
    # message volume. Respect receipts created by the earlier session ledger.
    digest = key(client_id)
    legacy = store.snapshot("voice", session).get("issued", {})
    with store.update("voice_request", key(session, client_id)) as receipt:
        if receipt.get("issued") or digest in legacy:
            raise AudioError("Bu səs sorğusu artıq qəbul edilib. Yeni yazı ilə yenidən yoxlayın.", 409)
        receipt["issued"] = True
    return transcribe(wav)

