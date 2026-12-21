"""Page annotations, read in linear time.

PyMuPDF's ``Page.annots()`` loads every annotation by xref, and each load walks the page's annotation list
from its start, so one pass over the 1,200 SHX text annotations of a TENOVA drawing costs O(n^2) (about 2 s,
far more on a loaded machine). ``page_annots`` walks the list once and then yields exactly what
``Page.annots()`` yields: the same annotations (links, popups and widgets excluded), in the same /Annots
order. An annotation the walk did not reach is loaded by xref as ``Page.annots()`` would load it, so the
result never differs. Read-only: nothing here modifies a document.
"""
from __future__ import annotations

import fitz

_SKIP = (fitz.PDF_ANNOT_LINK, fitz.PDF_ANNOT_POPUP, fitz.PDF_ANNOT_WIDGET)


def page_annots(page):
    """Generator over the page's annotations, identical in content and order to ``page.annots()``.

    Like ``Page.annots()`` it is a generator, so it keeps ``page`` alive while the annotations are used: an
    annotation only holds a weak reference to its page, and ``page_annots(doc[0])`` would otherwise let the
    temporary page be collected before the caller reads the annotations."""
    wanted = [xref for xref, kind, _ in page.annot_xrefs() if kind not in _SKIP]
    found = {}
    a = page.first_annot if wanted else None
    while a is not None:
        found[a.xref] = a
        a = a.next
    for x in wanted:
        yield found[x] if x in found else page.load_annot(x)
