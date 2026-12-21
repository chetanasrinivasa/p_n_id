"""Result-identical read speed-ups used by verification and re-detection.

page_annots must return exactly what PyMuPDF's Page.annots() returns (same annotations, same order, links,
popups and widgets excluded). The content-stream token cache must return exactly what an uncached
tokenisation returns, never share a mutable list with the caller, stay bounded, and never cache a failure.
"""
import sys
import unittest
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from replacement import contentstream as cs  # noqa: E402
from replacement.annotations import page_annots  # noqa: E402

DRAWINGS = [ROOT / 'inputs' / '214THP1-DOINA-PSO-3005-001-02.pdf', ROOT / 'inputs' / '214THP1-DOINA-PSO-0100-001-02-ISO.pdf']


def _sig(a):
    return a.xref, a.type, a.info, tuple(a.rect)


class PageAnnotsTest(unittest.TestCase):
    def test_synthetic_page_with_links_widgets_and_popups(self):
        d = fitz.open()
        p = d.new_page()
        p.add_text_annot((50, 50), 'note A')
        p.insert_link({'kind': fitz.LINK_URI, 'from': fitz.Rect(10, 10, 40, 20), 'uri': 'https://example.invalid'})
        w = fitz.Widget()
        w.field_type, w.field_name, w.rect = fitz.PDF_WIDGET_TYPE_TEXT, 'f', fitz.Rect(100, 100, 200, 120)
        p.add_widget(w)
        a = p.add_freetext_annot(fitz.Rect(200, 200, 300, 240), 'free')
        a.set_popup(fitz.Rect(300, 300, 400, 400))
        a.update()
        p.add_highlight_annot(fitz.Rect(60, 60, 90, 70))
        self.assertEqual([_sig(x) for x in page_annots(p)], [_sig(x) for x in p.annots()])
        self.assertEqual([x.type[1] for x in page_annots(p)], ['Text', 'FreeText', 'Highlight'])
        self.assertEqual(list(page_annots(d.new_page())), [])

    def test_real_drawings(self):
        for path in DRAWINGS:
            if not path.exists():
                self.skipTest(f'{path.name} not available')
            with fitz.open(path) as d:      # d[0] is a temporary page, as in replacement/apply.py
                fast, slow = [_sig(x) for x in page_annots(d[0])], [_sig(x) for x in d[0].annots()]
                xrefs = [x.xref for x in page_annots(d[0])]
            self.assertGreater(len(slow), 1000, path.name)
            self.assertEqual(fast, slow, path.name)
            self.assertEqual(xrefs, [s[0] for s in slow], path.name)


class TokenCacheTest(unittest.TestCase):
    def setUp(self):
        cs.clear_token_cache()

    def test_identical_to_uncached_and_never_shared(self):
        data = b'q 1 0 0 1 10 20 cm /OC /MC0 BDC 0 0 m 10 10 l S EMC (a\\)b) Tj <0A> Tj [1 2] 0 d Q'
        first = cs.tokenize(data)
        self.assertEqual(first, cs._tokenize(data))
        first.clear()                                    # a caller mutating its list must not affect the cache
        again = cs.tokenize(bytes(bytearray(data)))      # equal bytes, distinct object
        self.assertEqual(again, cs._tokenize(data))
        self.assertIsNot(again, cs.tokenize(data))

    def test_real_drawing_streams(self):
        path = DRAWINGS[0]
        if not path.exists():
            self.skipTest('PSO-3005 not available')
        with fitz.open(path) as d:
            for x in d[0].get_contents():
                data = d.xref_stream(x)
                self.assertEqual(cs.tokenize(data), cs._tokenize(data))
                self.assertEqual(cs.tokenize(data), cs._tokenize(data))     # from the cache

    def test_bounded_and_failures_not_cached(self):
        for k in range(cs.TOKEN_CACHE_SIZE + 5):
            cs.tokenize(f'{k} 0 m'.encode())
        self.assertLessEqual(len(cs._TOKENS), cs.TOKEN_CACHE_SIZE)
        for _ in range(2):
            with self.assertRaises(cs.ContentError):
                cs.tokenize(b'BI /W 1 ID xyz')           # unterminated inline image
        self.assertNotIn(b'BI /W 1 ID xyz', cs._TOKENS)


if __name__ == '__main__':
    unittest.main()
