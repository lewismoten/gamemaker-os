# SPDX-License-Identifier: MIT
"""Exercise actual scanner publication requests while drawing 70 s of frames."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bench_list_stall', ROOT / 'tools/bench_list_stall.py')
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class ListStall(unittest.TestCase):
    def test_idle_publication_persists_and_validates_on_restart(self):
        with tempfile.TemporaryDirectory(prefix='list-stall-test-') as tmp:
            out = Path(tmp)
            results = bench.run(ROOT, out)
            for result in results:
                self.assertEqual(result['frames'], 4201)
                self.assertGreaterEqual(result['games'], 135)
                self.assertEqual(result['commits'], 1)
                # Synchronous SDK publication is still unbounded, even at idle.
                # Keep that limitation visible; do not certify a frame bound.
                self.assertEqual(result['stall_frames'], 1)
                self.assertGreater(result['max_modeled_work_ms'], 1000)
                for key in ('restart', 'restart_with_partial_temp'):
                    self.assertEqual(result[key]['cache_valid'], 1)
                    self.assertEqual(result[key]['rescan_count'], 0)
                    self.assertGreaterEqual(result[key]['cache_hits'], 135)
                for key in ('restart_with_invalid_index', 'restart_with_only_partial_temp'):
                    self.assertEqual(result[key]['cache_valid'], 0)
                    self.assertEqual(result[key]['rescan_count'], result['games'])
            self.assertTrue((out / 'card/OS/CACHE/GAMES.IDX').exists())
