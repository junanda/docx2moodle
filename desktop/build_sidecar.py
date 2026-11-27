"""Packs the Python server (webapp + engine) for the desktop app.

    desktop/.venv/bin/python desktop/build_sidecar.py

The result is a folder, src-tauri/server/, holding the docx2moodle-server executable
and its _internal/ files. Tauri ships the folder as a resource and starts the server
from it. A folder rather than one file: a one-file build unpacks itself on every
start, which took about 2.4 s here against 0.1 s for the folder.
PyInstaller cannot build for another OS, so run this on each OS (CI does that).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NAME = 'docx2moodle-server'


def main():
    sample = ROOT / 'engine' / 'examples' / 'sample-quiz.docx'
    if not sample.exists():
        subprocess.run([sys.executable, str(ROOT / 'engine' / 'examples' / 'make_sample.py')], check=True)
    out = HERE / 'src-tauri' / 'server'
    build = HERE / 'build'
    subprocess.run([
        sys.executable, '-m', 'PyInstaller', str(ROOT / 'webapp' / 'server.py'),
        '--onedir', '--noconfirm', '--clean', '--log-level', 'WARN', '--name', NAME,
        '--paths', str(ROOT / 'engine'), '--paths', str(ROOT / 'webapp'),
        '--add-data', f'{ROOT / "webapp" / "static"}{os.pathsep}static',
        '--add-data', f'{sample}{os.pathsep}.',
        '--distpath', str(build / 'dist'), '--workpath', str(build / 'work'), '--specpath', str(build),
    ], check=True)
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(build / 'dist' / NAME, out, symlinks=True)
    print(f'built {out.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
