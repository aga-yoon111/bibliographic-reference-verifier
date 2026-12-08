from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
import unittest
from uuid import uuid4

from jobs import AnalysisJobs, QueueFull
from parser.bibtex_parser import BibtexReadError
from tests.fixtures import SECOND_BIB, SINGLE_BIB


def copy_bibliography(source, output):
    output.write_bytes(source.read_bytes())
    output.with_suffix(".json").write_text(json.dumps({"summary": {"total": 1}}))


class TestAnalysisJobs(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.jobs = AnalysisJobs(self.root, processor=copy_bibliography)
        self.addCleanup(self.jobs.shutdown)

    def test_uploads_with_the_same_name_have_isolated_files_and_owners(self):
        first = self.jobs.submit(BytesIO(SINGLE_BIB), "references.bib", "alice")
        second = self.jobs.submit(BytesIO(SINGLE_BIB), "references.bib", "bob")
        self.jobs.shutdown()
        self.assertNotEqual(first, second)
        self.assertEqual((self.root / first / "original.bib").read_bytes(), SINGLE_BIB)
        self.assertEqual((self.root / second / "original.bib").read_bytes(), SINGLE_BIB)
        self.assertEqual(self.jobs.get(first, "alice")["status"], "completed")
        self.assertIsNone(self.jobs.get(first, "bob"))
        self.assertIsNone(self.jobs.get("../outside", "alice"))
        self.assertEqual(self.jobs.result(self.jobs.get(first, "alice"))["summary"]["total"], 1)

    def test_invalid_uploads_leave_no_job_folders(self):
        for content, filename in [(b"", "empty.bib"), (SINGLE_BIB, "file.txt"),
                                  (b"not a bibliography", "invalid.bib")]:
            with self.subTest(filename=filename), self.assertRaises((ValueError, BibtexReadError)):
                self.jobs.submit(BytesIO(content), filename, "alice")
        self.assertEqual([path for path in self.root.iterdir() if path.is_dir()], [])

    def test_size_and_reference_limits_are_enforced_before_processing(self):
        self.jobs.max_bytes = 8
        with self.assertRaisesRegex(ValueError, "size limit"):
            self.jobs.submit(BytesIO(SINGLE_BIB), "large.bib", "alice")
        self.jobs.max_bytes = 10000
        self.jobs.max_references = 1
        with self.assertRaisesRegex(ValueError, "at most 1"):
            self.jobs.submit(BytesIO(SINGLE_BIB + SECOND_BIB), "many.bib", "alice")
        self.assertEqual([path for path in self.root.iterdir() if path.is_dir()], [])

    def test_queue_is_bounded_and_waiting_work_starts_after_the_first_job(self):
        started, release = Event(), Event()
        def blocked_processor(source, output):
            started.set()
            if not release.wait(timeout=5):
                raise RuntimeError("Test did not release the processor")
            copy_bibliography(source, output)
        self.jobs.processor = blocked_processor
        first = self.jobs.submit(BytesIO(SINGLE_BIB), "first.bib", "alice")
        self.assertTrue(started.wait(timeout=2))
        self.addCleanup(release.set)
        second = self.jobs.submit(BytesIO(SINGLE_BIB), "second.bib", "alice")
        third = self.jobs.submit(BytesIO(SINGLE_BIB), "third.bib", "alice")
        self.assertEqual(self.jobs.get(first, "alice")["status"], "running")
        self.assertEqual(self.jobs.get(second, "alice")["status"], "queued")
        with self.assertRaises(QueueFull):
            self.jobs.submit(BytesIO(SINGLE_BIB), "fourth.bib", "alice")
        release.set()
        self.jobs.shutdown()
        self.assertEqual(self.jobs.get(third, "alice")["status"], "completed")

    def test_input_modification_marks_the_job_as_failed(self):
        def modifying_processor(source, output):
            source.write_text("changed")
        self.jobs.processor = modifying_processor
        job_id = self.jobs.submit(BytesIO(SINGLE_BIB), "original.bib", "alice")
        self.jobs.shutdown()
        job = self.jobs.get(job_id, "alice")
        self.assertEqual(job["status"], "failed")
        self.assertIn("changed during processing", job["error"])
        self.assertIsNone(self.jobs.result(job))

    def test_expired_completed_jobs_are_removed(self):
        job_id = self.jobs.submit(BytesIO(SINGLE_BIB), "old.bib", "alice")
        self.jobs.shutdown()
        metadata = self.root / job_id / "job.json"
        job = json.loads(metadata.read_text())
        job["finished_at"] = time.time() - 90000
        metadata.write_text(json.dumps(job))
        self.jobs.cleanup()
        self.assertFalse(metadata.parent.exists())

    def test_restart_marks_unfinished_jobs_as_failed(self):
        self.jobs.shutdown()
        job_id = uuid4().hex
        folder = self.root / job_id
        folder.mkdir()
        (folder / "job.json").write_text(json.dumps({
            "id": job_id, "owner": "alice", "status": "running", "created_at": time.time(),
        }))
        recovered = AnalysisJobs(self.root, processor=copy_bibliography)
        self.addCleanup(recovered.shutdown)
        job = recovered.get(job_id, "alice")
        self.assertEqual(job["status"], "failed")
        self.assertIn("server restarted", job["error"])

    def test_a_second_server_cannot_take_over_live_jobs(self):
        with self.assertRaisesRegex(RuntimeError, "Another server owns"):
            AnalysisJobs(self.root)


if __name__ == "__main__":
    unittest.main()
