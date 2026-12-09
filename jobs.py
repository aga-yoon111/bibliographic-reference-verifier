"""A single background analysis worker with temporary, isolated files."""

import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
import time
from uuid import uuid4

from enrichment.bibtex_writer import BibtexWriteError
from parser.bibtex_parser import BibtexReadError, load_bibtex_file
from pipeline import process_bibtex

log = logging.getLogger(__name__)


class QueueFull(Exception):
    """All analysis slots are occupied."""


class AnalysisJobs:
    def __init__(self, root, *, processor=process_bibtex, max_pending=2,
                 retention_seconds=86400, max_bytes=5 * 1024 * 1024, max_references=500):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        if max_pending < 0 or min(retention_seconds, max_bytes, max_references) <= 0:
            raise ValueError("Analysis limits must be positive; the pending queue may be zero.")

        # Enforce the single-process design before recovering interrupted jobs.
        self._process_lock = (self.root / ".worker.lock").open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self._process_lock.seek(0)
                msvcrt.locking(self._process_lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._process_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self._process_lock.close()
            raise RuntimeError("Another server owns this analysis directory. Run one web process, or choose a different BIB_ANALYSIS_DIR.") from None
        self.processor = processor
        self.retention_seconds = retention_seconds
        self.max_bytes = max_bytes
        self.max_references = max_references
        self._slots = BoundedSemaphore(max_pending + 1)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bibtex-analysis")

        # This runner supports one application process; unfinished work cannot resume.
        for metadata in self.root.glob("*/job.json"):
            job = self._read(metadata.parent.name)
            if job and job["status"] in {"queued", "running"}:
                job.update(status="failed", finished_at=time.time(),
                           error="The server restarted during this analysis. Please upload the file again.")
                self._write(job)
        self.cleanup()

    def submit(self, stream, filename, owner):
        """Save and validate an upload before adding it to the bounded queue."""
        filename = filename.replace("\\", "/").rsplit("/", 1)[-1][:200]
        if Path(filename).suffix.lower() != ".bib":
            raise ValueError("Choose a file with the .bib extension.")
        self.cleanup()
        if not self._slots.acquire(blocking=False):
            raise QueueFull("The analysis queue is full. Please try again shortly.")

        job_id = uuid4().hex
        folder = self.root / job_id
        try:
            folder.mkdir(mode=0o700)
            size, digest = 0, hashlib.sha256()
            with (folder / "original.bib").open("xb") as destination:
                for chunk in iter(lambda: stream.read(65536), b""):
                    size += len(chunk)
                    if size > self.max_bytes:
                        raise ValueError("The file exceeds the upload size limit.")
                    digest.update(chunk)
                    destination.write(chunk)
            if not size:
                raise ValueError("The uploaded file is empty.")
            _, records = load_bibtex_file(folder / "original.bib")
            if len(records) > self.max_references:
                raise ValueError(f"Use a bibliography with at most {self.max_references} references.")

            job = {"id": job_id, "owner": owner, "filename": filename,
                   "status": "queued", "created_at": time.time(),
                   "references": len(records), "input_sha256": digest.hexdigest()}
            self._write(job)
            self._executor.submit(self._run, job_id)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            self._slots.release()
            raise
        return job_id

    def get(self, job_id, owner):
        self.cleanup()
        job = self._read(job_id)
        return job if job and job["owner"] == owner else None

    def result(self, job):
        if job["status"] != "completed":
            return None
        try:
            return json.loads((self.root / job["id"] / "processed.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def output_path(self, job):
        return self.root / job["id"] / "processed.bib"

    def cleanup(self):
        cutoff = time.time() - self.retention_seconds
        for folder in self.root.iterdir():
            if not folder.is_dir() or not re.fullmatch(r"[0-9a-f]{32}", folder.name):
                continue
            try:
                modified_at = folder.stat().st_mtime
            except FileNotFoundError:
                continue
            job = self._read(folder.name)
            if job:
                expired = job["status"] in {"completed", "failed"} and job.get("finished_at", 0) < cutoff
            else:
                expired = modified_at < cutoff
            if expired:
                shutil.rmtree(folder, ignore_errors=True)

    def shutdown(self):
        self._executor.shutdown(wait=True)
        self._process_lock.close()

    def _read(self, job_id):
        if not re.fullmatch(r"[0-9a-f]{32}", job_id):
            return None
        try:
            return json.loads((self.root / job_id / "job.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _write(self, job):
        metadata = self.root / job["id"] / "job.json"
        temporary = metadata.with_suffix(".tmp")
        temporary.write_text(json.dumps(job), encoding="utf-8")
        temporary.replace(metadata)

    def _run(self, job_id):
        job = self._read(job_id)
        try:
            job["status"] = "running"
            self._write(job)
            folder = self.root / job_id
            original = folder / "original.bib"
            if hashlib.sha256(original.read_bytes()).hexdigest() != job["input_sha256"]:
                raise ValueError("The uploaded file changed before processing. Please upload it again.")
            self.processor(original, folder / "processed.bib")
            if hashlib.sha256(original.read_bytes()).hexdigest() != job["input_sha256"]:
                raise ValueError("The uploaded file changed during processing. Please upload it again.")
            job["status"] = "completed"
        except (ValueError, BibtexReadError, BibtexWriteError) as error:
            job.update(status="failed", error=str(error))
        except Exception:
            log.exception("Analysis %s failed", job_id)
            job.update(status="failed", error="The analysis could not be completed. Please try again.")
        finally:
            try:
                job["finished_at"] = time.time()
                self._write(job)
            finally:
                self._slots.release()
