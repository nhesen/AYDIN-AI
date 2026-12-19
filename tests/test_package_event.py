"""Round-trip the handoff in isolation without any host account credentials."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from tools.package_event import FILES, ROOT, build


class PackageEventTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.source = self.base / "source"
        for name in FILES:
            dest = self.source / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
        self.out = self.base / "new"

    def test_reproducible_clean_and_launchable(self):
        for name in (
            ".env",
            "data/sessions.sqlite3",
            "tests/model_runs.json",
            "tests/hard/review.json",
            "tests/hard/plans.json",
            ".github/build.yml",
            "digicell/temp.py",
            "DigiCell_App/dev.log",
            "static/index.html",
        ):
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("excluded", encoding="utf-8")
        result = build(self.out, self.source)
        self.assertEqual(result.name, "T01.zip")
        self.assertEqual(
            result.read_bytes(), build(self.base / "again", self.source).read_bytes()
        )
        with self.assertRaises(FileExistsError):
            build(self.out, self.source)
        with ZipFile(result) as zipped:
            self.assertIsNone(zipped.testzip())
            for name in zipped.namelist():
                self.assertFalse(name.startswith(("tests/", ".github/", ".runtime/")))
                self.assertEqual(zipped.read(name), (ROOT / name).read_bytes())
            self.assertEqual(set(zipped.namelist()), set(FILES))
            self.assertEqual(
                set(ROOT.glob("digicell/*.py")) | {p for p in (ROOT / "digicell/staff").iterdir() if p.is_file()},
                {ROOT / n for n in FILES if n.startswith("digicell/")},
            )
            self.assertEqual(
                {p.relative_to(ROOT).as_posix() for p in (ROOT / "DigiCell_App").rglob("*") if p.is_file()},
                {name for name in zipped.namelist() if name.startswith("DigiCell_App/")},
            )
            self.assertNotIn("static/index.html", zipped.namelist())
            zipped.extractall(self.base / "app")
        env = {
            k: os.environ[k]
            for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP")
            if k in os.environ
        }
        env.update(DIGICELL_PROVIDER="openai", OPENAI_API_KEY="", DIGICELL_PRACTICE="1")
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                (
                    "from digicell.api import app, db, STATIC; assert STATIC.name == 'DigiCell_App'; from digicell import event; import run; "
                    "assert db.ready() and {'/chat','/ui/start','/ready'} <= {r.path for r in app.routes}"
                ),
            ],
            cwd=self.base / "app",
            env=env,
            check=True,
            timeout=25,
        )

    def test_missing_secret_or_unreviewed_snapshot_is_not_published(self):
        for name, payload in (
            ("DigiCell_App/index.html", None),
            ("DigiCell_App/integration.css", None),
            (".env.example", b"OPENAI_API_KEY=secret"),
            ("data/knowledge.npz", b"other vectors"),
            ("data/knowledge.sha256", b"0" * 64),
        ):
            with self.subTest(name=name):
                path = self.source / name
                if payload is None:
                    path.unlink()
                else:
                    path.write_bytes(payload)
                with self.assertRaises(ValueError):
                    build(self.out, self.source)
                self.assertFalse(self.out.exists())
                shutil.copyfile(ROOT / name, path)

    def test_rejects_symlinked_parent(self):
        shutil.rmtree(self.source / "kit")
        try:
            (self.source / "kit").symlink_to(ROOT / "kit", target_is_directory=True)
        except OSError:
            self.skipTest("Symlink creation is unavailable")
        with self.assertRaisesRegex(ValueError, "Symlink"):
            build(self.out, self.source)
        self.assertFalse(self.out.exists())
