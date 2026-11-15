# SPDX-License-Identifier: MIT
"""Exercise actual scanner publication requests while drawing 70 s of frames."""
import importlib.util
from pathlib import Path
import tempfile
import subprocess
import os
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bench_list_stall', ROOT / 'tools/bench_list_stall.py')
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class ListStall(unittest.TestCase):
    def test_idle_publication_persists_and_validates_on_restart(self):
        with tempfile.TemporaryDirectory(prefix='list-stall-test-') as tmp:
            out = Path(tmp)
            results = bench.run(ROOT, out / 'abi10', 10) + bench.run(ROOT, out / 'abi11', 11)
            for result in results:
                self.assertEqual(result['frames'], 4201)
                self.assertGreaterEqual(result['games'], 135)
                self.assertEqual(result['commits'], 1)
                if result['abi_minor'] == 10:
                    self.assertEqual(result['stall_frames'], 1)
                    self.assertEqual(result['max_modeled_work_ms'], 423 + result['rename_ms'])
                    self.assertEqual(result['max_heartbeat_gap_ms'], result['rename_ms'])
                else:
                    self.assertEqual(result['stall_frames'], 0)
                    self.assertLessEqual(result['max_modeled_work_ms'], 1)
                    self.assertLessEqual(result['max_frame_ms'], 16.667)
                    self.assertLessEqual(result['max_heartbeat_gap_ms'], 16.667)
                for key in ('restart', 'restart_with_partial_temp'):
                    self.assertEqual(result[key]['cache_valid'], 1)
                    self.assertEqual(result[key]['rescan_count'], 0)
                    self.assertGreaterEqual(result[key]['cache_hits'], 135)
                for key in ('restart_with_invalid_index', 'restart_with_only_partial_temp'):
                    self.assertEqual(result[key]['cache_valid'], 0)
                    self.assertEqual(result[key]['rescan_count'], result['games'])
            self.assertTrue((out / 'abi11/card/OS/CACHE/GAMES.IDX').exists())
            for abi in ('abi10', 'abi11'):
                card = out / abi / 'card'
                (card / 'OS/CACHE/GAMES.IDX').unlink()
                subprocess.run([str(out / abi / 'probe/scan-probe'), str(card), '809000000', 'checks'],
                               env=dict(os.environ, GMOS_SCAN_CACHE='1'), check=True)

    def test_board_save_transport_queues_snapshots_and_retries(self):
        with tempfile.TemporaryDirectory(prefix='save-sbx-') as tmp:
            binary = str(Path(tmp) / 'save-sbx')
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I' + str(ROOT / 'tests/host/storage'),
                            '-I' + str(ROOT / 'sdk/include'), '-I' + str(ROOT / 'src'),
                            str(ROOT / 'tests/host/storage.c'), str(ROOT / 'src/savefile_sbx.c'),
                            str(ROOT / 'src/savefile.c'), str(ROOT / 'src/hiscore.c'),
                            '-o', binary], check=True)
            for abi in ('legacy', '11'):
                subprocess.run([binary, abi], check=True)
