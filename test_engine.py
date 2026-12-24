import itertools
import unittest
from types import SimpleNamespace

import numpy as np

from engine import RATE, speaker, windows


class Segments(unittest.TestCase):
    def test_dense(self):
        x = np.ones(RATE * 98 + 41, "f") * 0.08
        spans = list(windows(x, []))
        self.assertEqual(spans[0][0], 0)
        self.assertEqual(spans[-1][1], len(x))
        self.assertTrue(all(b[0] == a[1] for a, b in itertools.pairwise(spans)))
        self.assertTrue(all(r - l <= 30 * RATE for l, r, a, b in spans))

    def test_silence(self):
        self.assertEqual(list(windows(np.zeros(160000), [])), [])

    def test_overlap(self):
        a = SimpleNamespace(start=0, end=9, speaker="A")
        b = SimpleNamespace(start=4, end=12, speaker="B")
        self.assertIsNone(speaker([a, b], 3, 6))
        self.assertIsNone(speaker([a], 8, 11))
        self.assertEqual(speaker([a, b], 0, 3), "A")

    def test_offset(self):
        x = np.zeros(RATE * 70, "f")
        x[RATE * 65 : RATE * 66] = 0.1
        spans = list(windows(x, []))
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0][2:], (65, 66))
