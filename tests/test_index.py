import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]

class IndexTests(unittest.TestCase):
    def test_reproducible_index(self):
        subprocess.run([sys.executable, "scripts/build_index.py", "--check"], cwd=ROOT, check=True)

    def test_relative_hashed_catalog_assets(self):
        index = json.loads((ROOT / "extera-plugins.json").read_text(encoding="utf-8"))
        self.assertEqual(index["schema"], 1)
        self.assertEqual(len(index["plugins"]), 6)
        self.assertEqual({entry["id"] for entry in index["plugins"]},
                         {"ayu_batch_download", "media_organizer", "ayu_cache_first_playback",
                          "ayu_forward_guard", "ayu_traffic_monitor", "ayu_video_cover_info"})
        for entry in index["plugins"]:
            rel = Path(entry["file"])
            self.assertFalse(rel.is_absolute())
            self.assertEqual(rel.parent, Path("plugins"))
            self.assertEqual(rel.suffix, ".plugin")
            contents = (ROOT / rel).read_bytes()
            self.assertEqual(entry["size"], len(contents))
            self.assertEqual(entry["sha256"], hashlib.sha256(contents).hexdigest())
