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
DigiCell_App/app.css
DigiCell_App/app.js
DigiCell_App/voice.js
DigiCell_App/sign-core.js
DigiCell_App/sign-avatar.js
DigiCell_App/signs.js
DigiCell_App/signs.css
DigiCell_App/assets/signs/azsl.json
DigiCell_App/assets/signs/ATTRIBUTION.txt
DigiCell_App/assets/Inter-OFL.txt
DigiCell_App/assets/favicon.svg
DigiCell_App/assets/font-inter-latin-ext.woff2
DigiCell_App/assets/font-inter-latin.woff2
DigiCell_App/assets/icon-192.png
DigiCell_App/assets/icon-512.png
DigiCell_App/assets/mascot.png
DigiCell_App/integration.css
DigiCell_App/index.html
DigiCell_App/manifest.webmanifest
DigiCell_App/motion.css
DigiCell_App/optimizer.js
DigiCell_App/start.js
DigiCell_App/style.css
DigiCell_App/sw.js
DigiCell_App/theme.css
DigiCell_App/theme.js
digicell/care.py digicell/operations.py digicell/tariffs.py digicell/recommendations.py digicell/staff/index.html digicell/staff/app.js
digicell/__init__.py digicell/config.py digicell/account_help.py digicell/amounts.py digicell/api.py digicell/cancellation.py
digicell/catalogue_context.py digicell/comparison.py digicell/constraints.py digicell/deadline.py digicell/dialogue.py
digicell/dialogue_ai.py digicell/event.py digicell/ingress.py digicell/knowledge.py digicell/openai_api.py digicell/pack_status.py digicell/payments.py
digicell/reconciliation.py digicell/roaming.py digicell/selection.py digicell/service_context.py digicell/service_help.py
digicell/shopping.py digicell/shield.py digicell/ocr.py digicell/audio.py digicell/state.py digicell/transport.py digicell/vector_store.py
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
