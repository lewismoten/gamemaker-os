# SPDX-License-Identifier: MIT
"""The thumbnail reader stops when a truncated FLI runs out of frames."""
import os
import pathlib
import subprocess
import unittest


class TruncatedThumbnail(unittest.TestCase):
    def test_stops_at_end_of_fli(self):
        host = pathlib.Path(os.environ.get('GMOS_HOST', 'build/host'))
        subprocess.run([str(host / 'thumb_truncated')], check=True)
