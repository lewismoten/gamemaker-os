# SPDX-License-Identifier: MIT
"""The thumbnail reader stops when a truncated FLI runs out of frames."""
import os
import pathlib
import subprocess
import unittest
import zlib


class TruncatedThumbnail(unittest.TestCase):
    def test_stops_at_end_of_fli(self):
        host = pathlib.Path(os.environ.get('GMOS_HOST', 'build/host'))
        subprocess.run([str(host / 'thumb_truncated')], check=True)


class PartialFrameThumbnail(unittest.TestCase):
    """A short read ending inside a frame record never puts that partial frame on the title card.

    Goes through gm_title_picture (the board's entry point) with a copy of the DICE fixture whose
    title is its STARTER.FLI, cut at points found from the file's own frame records."""

    @classmethod
    def setUpClass(cls):
        import shutil
        import struct
        import tempfile
        from gmos_page import Page, ROOT
        cls.temp = tempfile.TemporaryDirectory()
        cls.game = pathlib.Path(shutil.copytree(ROOT / 'tests/games/DICE', pathlib.Path(cls.temp.name) / 'DICE'))
        (cls.game / 'TITLE.LST').write_bytes(b'STARTER.FLI\r\n')
        cls.animation = cls.game / 'STARTER.FLI'
        cls.original = cls.animation.read_bytes()
        cls.first_end = 128 + struct.unpack_from('<I', cls.original, 128)[0]
        cls.second_end = cls.first_end + struct.unpack_from('<I', cls.original, cls.first_end)[0]
        cls.page = Page()
        assert cls.page.add_folder(cls.game)
        cls.page.finish()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def picture(self, length):
        self.animation.write_bytes(self.original[:length])
        found = self.page.title_picture(0)
        return None if found is None else format(zlib.crc32(bytes(found[0]) + bytes(found[1])), '08x')  # indices, then palette

    def test_truncated_first_record_falls_back_to_menu(self):
        menu = self.picture(128)  # header only: no frame, so the menu picture
        self.assertIsNotNone(menu)
        for length in (3000, self.first_end - 1):
            with self.subTest(length=length):
                self.assertEqual(self.picture(length), menu)

    def test_truncated_first_record_without_menu_is_no_picture(self):
        menu = self.game / 'MENU.GIF'
        saved = menu.read_bytes()
        menu.unlink()
        try:
            self.assertIsNone(self.picture(3000))
        finally:
            menu.write_bytes(saved)

    def test_truncated_second_record_keeps_first_complete_frame(self):
        first = self.picture(self.first_end)
        self.assertIsNotNone(first)
        self.assertNotEqual(first, self.picture(128))
        for length in (6000, self.second_end - 1):
            with self.subTest(length=length):
                self.assertEqual(self.picture(length), first)
        self.assertNotEqual(self.picture(self.second_end), first)  # a complete second frame is still scored
