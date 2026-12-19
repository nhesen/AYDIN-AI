"""Build T01.zip in a new directory from a reviewed checkout, without Git or credentials."""

import argparse
import hashlib
import io
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
# Explicit release manifest. Never walk the checkout or include test runs.
_MANIFEST = """
.dockerignore .env.example Dockerfile README.md railway.json requirements.txt
requirements-vector.txt run.py BASLA.cmd EVENT.cmd
tools/windows/OPENAI.cmd tools/windows/ULTRAFAST.cmd
data/knowledge.npz data/knowledge.sha256
kit/API.md kit/accounts.json kit/check_public.py kit/hp_client.py kit/practice.py
kit/practice_cases.json kit/public.json kit/service.py kit/kb/jsonl/core.jsonl
kit/kb/jsonl/optional.jsonl kit/kb/jsonl/policy.jsonl
NEBZ_App/app.css
NEBZ_App/app.js
NEBZ_App/assets/Inter-OFL.txt
NEBZ_App/assets/favicon.svg
NEBZ_App/assets/font-inter-latin-ext.woff2
NEBZ_App/assets/font-inter-latin.woff2
NEBZ_App/assets/icon-192.png
NEBZ_App/assets/icon-512.png
NEBZ_App/assets/mascot.png
NEBZ_App/integration.css
NEBZ_App/index.html
NEBZ_App/manifest.webmanifest
NEBZ_App/motion.css
NEBZ_App/optimizer.js
NEBZ_App/start.js
NEBZ_App/style.css
NEBZ_App/sw.js
NEBZ_App/theme.css
NEBZ_App/theme.js
ayla/care.py ayla/operations.py ayla/tariffs.py ayla/recommendations.py ayla/staff/index.html ayla/staff/app.js
ayla/__init__.py ayla/account_help.py ayla/amounts.py ayla/api.py ayla/cancellation.py
ayla/catalogue_context.py ayla/comparison.py ayla/constraints.py ayla/deadline.py ayla/dialogue.py
ayla/dialogue_ai.py ayla/event.py ayla/ingress.py ayla/knowledge.py ayla/openai_api.py ayla/pack_status.py ayla/payments.py
ayla/reconciliation.py ayla/roaming.py ayla/selection.py ayla/service_context.py ayla/service_help.py
ayla/shopping.py ayla/shield.py ayla/ocr.py ayla/state.py ayla/transport.py ayla/vector_store.py
"""
FILES = tuple(sorted(_MANIFEST.split()))
# Trust the reviewed checkout, never a pin supplied by a candidate --source.
SNAPSHOT = (ROOT / "data/knowledge.sha256").read_text(encoding="ascii").strip()
CREDENTIAL = re.compile(
    rb"sk-[\w-]{20,}|gh[pousr]_\w{30,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
    rb"(?:redis|rediss|https?)://[^/\s@]+:[^/\s@]+@|"
    rb"(?im:^\s*(?:export\s+)?(?:REDIS_URL|\w*(?:API_KEY|ACCOUNT_TOKEN|PASSWORD|ACCESS_TOKEN|PRIVATE_KEY|CLIENT_SECRET))\s*=\s*\S)"
)


def check_path(path):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f"Symlink in path: {path}")


def build(directory: Path, source: Path = ROOT) -> Path:
    directory, source = directory.absolute(), source.absolute()
    check_path(directory)
    check_path(source)
    if directory.exists():
        raise FileExistsError(directory)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in FILES:
            path = source / name
            check_path(path)
            if not path.is_file():
                raise ValueError(f"Missing regular file: {name}")
            data = path.read_bytes()
            if not data or CREDENTIAL.search(data):
                raise ValueError(f"Empty file or possible credential: {name}")
            if name == "data/knowledge.npz" and hashlib.sha256(data).hexdigest() != SNAPSHOT:
                raise ValueError("Unreviewed vector snapshot")
            if name == "data/knowledge.sha256" and data.strip() != SNAPSHOT.encode("ascii"):
                raise ValueError("Unreviewed vector digest")
            info = ZipInfo(name, (2026, 12, 19, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    directory.mkdir(mode=0o700)
    destination = directory / "T01.zip"
    with destination.open("xb") as stream:
        stream.write(buffer.getbuffer())
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "new_directory", type=Path, help="Must not exist. Parent must exist."
    )
    parser.add_argument(
        "--source", type=Path, default=ROOT, help="Reviewed project root"
    )
    args = parser.parse_args()
    print(build(args.new_directory, args.source))
