"""Plain-language explanations of backend refusals for the demonstration (presentation only).

The backend reason is always shown verbatim as well; these sentences only say what it means for the engineer. An
unrecognised reason is passed through unchanged, never reworded into something it does not say.
"""
from __future__ import annotations

RULES = (
    ('DEMO fault injection', 'A failure was injected deliberately after the first verified step. The whole '
                             'transaction was rolled back: no step is recorded as applied and the working drawing is '
                             'byte-identical to before.'),
    ('does not reproduce every stroke of the template',
     'The drawn symbol does not match any approved reference closely enough (for example a symbol variant, such as '
     'the ring-family butterfly, for which no independent approved reference exists). Ownership of its paths cannot '
     'be established automatically, so nothing is removed and the finding goes to engineer review.'),
    ('touches the symbol but does not correspond',
     'Other linework touches the symbol and cannot be attributed to it with certainty. Removing it could delete '
     'unrelated geometry, so the correction is refused and the finding goes to engineer review.'),
    ('draws both template body geometry and other geometry',
     'One filled path draws part of the symbol together with other geometry. It cannot be removed without '
     'damaging the other geometry, so the correction is refused.'),
    ('extending beyond the symbol', 'The symbol is joined to equipment or other linework, so its own paths cannot be '
                                    'separated safely. Correction stays manual.'),
    ('cross the symbol body', 'Paths of other objects cross the symbol body; they cannot be separated safely. '
                              'Correction stays manual.'),
    ('outside the approved template', 'The removal audit found removed ink outside the approved template band: '
                                      'removing these paths could delete unrelated geometry. Refused.'),
    ('fill_area_owned', 'The candidate paths cover more filled area than the reference allows (grid or reference '
                        'mismatch). Refused rather than relaxing the tolerance.'),
    ('no approved ownership template', 'No approved reference exists for this symbol type. Refused.'),
    ('competing', 'Two references explain different path sets: ownership is ambiguous. Refused.'),
    ('failed verification', 'The corrected copy failed independent verification, so it was discarded and nothing '
                            'was written.'),
    ('Stale or ambiguous detection', 'The symbol is no longer re-detected as reviewed on the working copy. Refused.'),
    ('Valve tag no longer reads', 'The valve tag at the symbol no longer reads the approved valve number. Refused.'),
    ('already corrected', 'This finding was already corrected; a duplicate correction is refused.'),
    ('selected more than once', 'The same finding was selected twice in one request; refused before any edit.'),
    ('READ-ONLY DEMONSTRATION MODE', 'Production correction is disabled.'),
)


def explain(reason):
    reason = str(reason or '')
    hits = [text for key, text in RULES if key in reason]
    return ' '.join(dict.fromkeys(hits)) if hits else (reason or 'No reason given by the backend.')


def short(reason):
    """A few words for tables."""
    reason = str(reason or '')
    for key, label in (('does not reproduce every stroke', 'no matching reference (variant)'),
                       ('touches the symbol but does not correspond', 'foreign linework touches symbol'),
                       ('draws both template body', 'shared fill'), ('extending beyond the symbol', 'equipment-joined'),
                       ('cross the symbol body', 'equipment-joined'),
                       ('outside the approved template', 'removal audit failed'),
                       ('fill_area_owned', 'grid/reference mismatch'), ('competing', 'ambiguous references')):
        if key in reason:
            return label
    return (reason[:60] + '…') if len(reason) > 60 else reason or 'refused'
