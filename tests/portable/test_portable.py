import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from setuptools.config.pyprojecttoml import read_configuration

from tests.support import sample


ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
APP = "chatgpt-to-ob-canvas"
ZIP = DIST / f"{APP}-x64.zip"


class PortableTests(unittest.TestCase):
    def test_zip_contains_the_complete_application_directory(self):
        with ZipFile(ZIP) as archive:
            files = {item.filename for item in archive.infolist() if not item.is_dir()}
            self.assertEqual(files, {p.relative_to(DIST).as_posix() for p in (DIST / APP).rglob("*") if p.is_file()})
            self.assertIn(f"{APP}/{APP}.exe", files)
            self.assertTrue(any(name.startswith(f"{APP}/_internal/") for name in files))
            self.assertEqual(archive.read(f"{APP}/README.md"), (ROOT / "README.md").read_bytes())
            self.assertFalse(any(Path(name).name.lower() == "plan.md" for name in files))

    def test_extracted_exe_converts_and_reports_unicode_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            install = work / "便携工具 📦"
            with ZipFile(ZIP) as archive:
                archive.extractall(install)
            exe = install / APP / f"{APP}.exe"
            env = {
                **os.environ,
                "PATH": str(Path(os.environ["SystemRoot"]) / "System32"),
                "PYTHONPATH": "",
                "PYTHONUTF8": "0",
                "PYTHONIOENCODING": "ascii:strict",
            }

            def run(*args, stderr=subprocess.PIPE):
                return subprocess.run([exe, *args], cwd=work, env=env, stdout=subprocess.PIPE,
                                      stderr=stderr, encoding="utf-8", timeout=60)

            version = read_configuration(str(ROOT / "pyproject.toml"))["project"]["version"]
            result = run("--version")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), f"{APP} {version}")
            result = run("--help")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--vault-prefix", result.stdout)
            self.assertIn("--write-log", result.stdout)

            source = work / "聊天 图片 🐈.zip"
            output = work / "导出 结果 📁"
            shutil.copyfile(sample(7), source)
            result = run(source, "-o", output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(result.stderr.splitlines()), 3)
            self.assertFalse((output / f"{APP}.log").exists())
            canvas = json.loads((output / f"{APP}.canvas").read_text(encoding="utf-8"))
            self.assertTrue(any("[R07-Q1]" in card["text"] for card in canvas["nodes"]))
            with ZipFile(source) as archive:
                for name in archive.namelist():
                    if name.startswith("assets/") and not name.endswith("/"):
                        self.assertEqual((output / name).read_bytes(), archive.read(name))

            logged_output = work / "with-log"
            logged = run(source, "-o", logged_output, "--write-log")
            self.assertEqual(logged.returncode, 0, logged.stderr)
            self.assertEqual(logged.stderr, result.stderr)
            self.assertEqual((logged_output / f"{APP}.log").read_text(encoding="utf-8"), logged.stderr)

            error_log = work / "stderr.txt"
            with error_log.open("wb") as log:
                result = run(source, "-o", output, stderr=log)
            self.assertEqual(result.returncode, 1)
            self.assertIn(f"Output directory is not empty: {output}", error_log.read_text(encoding="utf-8"))
