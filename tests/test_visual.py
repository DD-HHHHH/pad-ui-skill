import tempfile
import unittest
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    Image = None


@unittest.skipIf(Image is None, "Pillow is optional for pixel comparisons")
class Compare(unittest.TestCase):
    def setUp(self):
        from validation.compare import compare

        self.compare = compare
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.a = Path(d.name) / "a.png"
        self.b = Path(d.name) / "b.png"
        original = Image.new("RGBA", (2, 2), (50, 50, 50, 255))
        original.save(self.a)
        original.putpixel((1, 0), (62, 50, 50, 255))
        original.putpixel((0, 1), (50, 50, 50, 242))
        original.save(self.b)

    def test_inclusive_delta_threshold_and_alpha(self):
        r = self.compare(self.a, self.b, 12)
        self.assertEqual(
            (r["changed"], r["compared"], r["maxChannelDelta"]), (1, 4, 13)
        )
        self.assertEqual(r["meanAbsoluteRGBA"], 25 / 16)
        self.assertFalse(r["pass"])
        self.assertTrue(self.compare(self.a, self.b, 12, 0.25)["pass"])

    def test_masks_are_explicit_and_do_not_hide_all_pixels(self):
        r = self.compare(self.a, self.b, 12, masks=[[0, 1, 0, 1]])
        self.assertEqual((r["changed"], r["compared"], r["masked"]), (0, 3, 1))
        for mask in [[0, 0, 1, 1], [1, 1, 0, 0], [1, 0, 2, 1], [-1, 0, 1, 1]]:
            with self.assertRaises(ValueError):
                self.compare(self.a, self.b, masks=[mask])

    def test_size_mismatch_and_overwrite_are_blocked(self):
        with self.assertRaises(FileExistsError):
            self.compare(self.a, self.b, diff=self.a)
        Image.new("RGB", (3, 3)).save(self.b)
        with self.assertRaises(ValueError):
            self.compare(self.a, self.b)
