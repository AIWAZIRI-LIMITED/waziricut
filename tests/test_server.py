import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from waziricut import render, server

OK = {"x-waziricut": "1"}


class Server(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.client = TestClient(server.create_app(self.home.name), base_url="http://127.0.0.1")

    def tearDown(self):
        self.home.cleanup()

    def test_page_is_served(self):
        self.assertIn('id="root"', self.client.get("/").text)

    def test_other_host_names_are_refused(self):
        self.assertEqual(self.client.get("/api/projects", headers={"host": "evil.example"}).status_code, 400)

    def test_writes_need_the_app_header(self):
        r = self.client.post("/api/projects", files={"file": ("a.mp4", b"x")})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.delete("/api/projects/aaaaaaaaaaaa").status_code, 403)

    def test_only_video_files(self):
        r = self.client.post("/api/projects", files={"file": ("a.exe", b"x")}, headers=OK)
        self.assertEqual(r.status_code, 400)

    def test_unknown_and_unsafe_ids(self):
        for pid in ("aaaaaaaaaaaa", "..", "%2e%2e"):
            self.assertEqual(self.client.delete(f"/api/projects/{pid}", headers=OK).status_code in (404, 405), True)

    def test_delete_removes_the_project(self):
        folder = Path(self.home.name) / "0123456789ab"
        folder.mkdir()
        self.assertEqual(self.client.delete("/api/projects/0123456789ab", headers=OK).status_code, 200)
        self.assertFalse(folder.exists())

    def test_caption_text_cannot_add_subtitle_lines(self):
        words = [{"text": "hi\nDialogue: {\\an8}x", "start": 0.0, "end": 0.5}]
        lines = [l for l in render.ass(words, "bold").splitlines() if l.startswith("Dialogue")]
        self.assertEqual(len(lines), 1)
        self.assertNotIn("\\AN8", lines[0])


if __name__ == "__main__":
    unittest.main()
