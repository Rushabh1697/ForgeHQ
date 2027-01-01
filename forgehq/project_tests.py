"""Run an approved command against a copied proposal in a restricted container."""
from contextlib import closing
import io
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tarfile
import tempfile
import threading
import time
import uuid

EXCLUDED = {
    '.git', '.env', '.venv', 'node_modules', '__pycache__',
    '.aws', '.ssh', '.codex', 'secrets', 'credentials',
}
EXCLUDED_SUFFIXES = (
    '.pem', '.key', '.pfx',
    '.sqlite', '.sqlite3', '.sqlite3-wal', '.sqlite3-shm', '.sqlite3-journal',
)
DEFAULT_IMAGE = 'python:3.12-slim'
IMAGE_PATTERN = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._/-]*(?::[a-zA-Z0-9._-]+)?(?:@sha256:[0-9a-f]{64})?$')
MAX_OUTPUT_BYTES = 32_000
MAX_FILE_BYTES = 2_000_000
MAX_SNAPSHOT_BYTES = 20_000_000
MAX_SNAPSHOT_FILES = 2_000
TIMEOUT_SECONDS = 60


def _is_junction(path: Path) -> bool:
    return hasattr(path, 'is_junction') and path.is_junction()


def validate_command(command) -> list[str]:
    if (
        not isinstance(command, list)
        or not 1 <= len(command) <= 30
        or any(not isinstance(arg, str) or len(arg) > 1000 or '\x00' in arg for arg in command)
        or not command[0].strip()
    ):
        raise ValueError('Provide a JSON array of 1 to 30 command arguments')
    return command


def snapshot(folder: str | Path, changes: list[tuple[str, bytes | None, bytes | None]]) -> bytes:
    raw_root = Path(folder)
    if not raw_root.is_absolute() or not raw_root.is_dir():
        raise ValueError('Choose an existing absolute project folder')
    for ancestor in (raw_root, *raw_root.parents):
        if ancestor.is_symlink() or _is_junction(ancestor):
            raise ValueError('Linked project folders cannot be tested')
    root = raw_root.resolve()
    files: dict[str, bytes] = {}
    total = 0
    for directory, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [
            name for name in dirs
            if not name.startswith('.')
            and name.lower() not in EXCLUDED
            and not Path(directory, name).is_symlink()
            and not _is_junction(Path(directory, name))
        ]
        for name in names:
            path = Path(directory, name)
            lower = name.lower()
            if lower.startswith('.') or lower in EXCLUDED or lower.endswith(EXCLUDED_SUFFIXES):
                continue
            if path.is_symlink() or _is_junction(path) or path.stat().st_nlink != 1:
                raise ValueError('Linked files cannot be tested')
            if path.stat().st_size > MAX_FILE_BYTES:
                raise ValueError('Snapshot file exceeds 2 MB')
            content = path.read_bytes()
            total += len(content)
            if total > MAX_SNAPSHOT_BYTES or len(files) >= MAX_SNAPSHOT_FILES:
                raise ValueError('Project snapshot exceeds limits')
            files[path.relative_to(root).as_posix()] = content
    for name, before, after in changes:
        key = Path(name).as_posix()
        if files.get(key) != before:
            raise ValueError('Source changed or was excluded from the snapshot: ' + name)
        if after is None:
            files.pop(key, None)
        else:
            files[key] = after
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode='w') as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(content), 0o644
            tar.addfile(info, io.BytesIO(content))
    return archive.getvalue()


def validate_image(image: str | None) -> str:
    if image is None:
        return DEFAULT_IMAGE
    if not isinstance(image, str):
        raise ValueError('Provide a local Docker image name as text')
    cleaned = image.strip()
    if not cleaned or len(cleaned) > 200 or not IMAGE_PATTERN.fullmatch(cleaned):
        raise ValueError('Invalid local Docker image reference')
    return cleaned


def list_local_images() -> dict:
    try:
        completed = subprocess.run(
            ['docker', 'images', '--format', '{{.Repository}}:{{.Tag}}'],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {'available': False, 'default': DEFAULT_IMAGE, 'images': []}
    if completed.returncode != 0:
        return {'available': False, 'default': DEFAULT_IMAGE, 'images': []}
    seen = set()
    images = []
    for raw in completed.stdout.splitlines():
        candidate = raw.strip()
        if not candidate or '<none>' in candidate or candidate in seen:
            continue
        try:
            validated = validate_image(candidate)
        except ValueError:
            continue
        seen.add(validated)
        images.append(validated)
    images.sort(key=lambda name: (name != DEFAULT_IMAGE, name))
    return {'available': True, 'default': DEFAULT_IMAGE, 'images': images}


def run_tests(
    database: str | Path,
    review: str,
    command: list[str],
    cancel_event: threading.Event | None = None,
    image: str | None = None,
) -> dict:
    validate_command(command)
    selected_image = validate_image(image)
    if cancel_event is not None and cancel_event.is_set():
        return {
            'status': 'cancelled',
            'exit_code': None,
            'output': '',
            'command': command,
            'image': selected_image,
            'note': 'Cancelled before container started. Source remains unchanged.',
        }
    with closing(sqlite3.connect(database)) as db:
        row = db.execute('SELECT folder,name,before,after,status FROM coding_reviews WHERE id=?', (review,)).fetchone()
        if not row or row[4] != 'pending':
            raise ValueError('Tests require a pending proposal')
        folder, single_name, single_before, single_after, _ = row
        changes = db.execute('SELECT name,before,after FROM coding_files WHERE review=?', (review,)).fetchall()
        if not changes:
            changes = [(single_name, single_before, single_after)]
    archive = snapshot(folder, changes)
    if cancel_event is not None and cancel_event.is_set():
        return {
            'status': 'cancelled',
            'exit_code': None,
            'output': '',
            'command': command,
            'image': selected_image,
            'note': 'Cancelled before container started. Source remains unchanged.',
        }
    name = 'forgehq-test-' + uuid.uuid4().hex
    script = (
        "import tarfile,sys,subprocess; "
        "tarfile.open(fileobj=sys.stdin.buffer,mode='r|').extractall('/workspace',filter='data'); "
        "sys.exit(subprocess.call(" + repr(command) + ",cwd='/workspace'))"
    )
    args = [
        'docker', 'run', '--name', name, '--rm', '--pull=never', '--network=none',
        '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges',
        '--pids-limit=64', '--memory=512m', '--cpus=1', '--user=65534:65534',
        '--tmpfs=/workspace:rw,nosuid,size=64m,mode=1777',
        '--tmpfs=/tmp:rw,nosuid,size=32m,mode=1777',
        '-i', '--entrypoint=python', selected_image, '-c', script,
    ]
    started = False
    try:
        with tempfile.TemporaryFile() as source:
            source.write(archive)
            source.seek(0)
            process = subprocess.Popen(args, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            started = True
            chunks = bytearray()
            exceeded = threading.Event()

            def drain():
                while True:
                    block = process.stdout.read(4096)
                    if not block:
                        break
                    chunks.extend(block[:max(0, MAX_OUTPUT_BYTES - len(chunks))])
                    if len(chunks) >= MAX_OUTPUT_BYTES:
                        exceeded.set()
                        process.kill()
                        break

            reader = threading.Thread(target=drain, daemon=True)
            reader.start()
            cancelled = False
            timed_out = False
            deadline = time.monotonic() + TIMEOUT_SECONDS
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    process.kill()
                    process.wait()
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    process.kill()
                    process.wait()
                    break
                try:
                    process.wait(timeout=min(0.1, remaining))
                    if cancel_event is not None and cancel_event.is_set():
                        cancelled = True
                        process.kill()
                    break
                except subprocess.TimeoutExpired:
                    continue
            reader.join(timeout=5)
            process.stdout.close()
            if cancelled:
                status = 'cancelled'
            elif exceeded.is_set():
                status = 'output limit'
            elif timed_out:
                status = 'timed out'
            elif process.returncode == 0:
                status = 'passed'
            elif process.returncode == 125:
                status = 'unavailable'
            else:
                status = 'failed'
            return {
                'status': status,
                'exit_code': process.returncode,
                'output': chunks.decode('utf-8', errors='replace'),
                'command': command,
                'image': selected_image,
                'note': '32 KB output limit. No network or host mounts. Source remains unchanged.',
            }
    except OSError as error:
        return {'status': 'unavailable', 'exit_code': None, 'output': str(error), 'command': command, 'image': selected_image}
    finally:
        if started:
            try:
                subprocess.run(
                    ['docker', 'rm', '-f', name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
