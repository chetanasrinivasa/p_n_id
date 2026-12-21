"""Generate the SYNTHETIC multi-rule valve selection specifications used for the P2C demonstration.

These are NOT Tenova or customer requirements. They exist to exercise the validation engine:
multiple independent rules, compliant and non-compliant valves, valves without applicable rules,
conflicting rules, missing engineering context (duty), exceptions, and a revision change (A -> B).
Run: python -m evaluation.make_synthetic_specs   (writes specs/synthetic/*.pdf)
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parents[1] / 'specs' / 'synthetic'
HEADER = ['Rule ID', 'Valve ID', 'Line number', 'Fluid', 'Piping class', 'Size (in)', 'Duty', 'Required valve type',
          'Priority', 'Exceptions']

REV_A = {
    '4.1 Explicit valve requirements': [
        ['SYN-R01', '4300', 'QCW-24"-AD01JS-FA00.3695', '-', '-', '-', '-', 'Ball valve', '100', '-'],
        ['SYN-R05', '4305', '-', '-', '-', '-', '-', 'Gate valve', '90', '-'],
        ['SYN-R06', '4305', '-', '-', '-', '-', '-', 'Globe valve', '90', '-'],
    ],
    '4.2 Service-based requirements': [
        ['SYN-R02', '-', 'QCW-20"-AD01JS-FA00.3690', '-', '-', '20', '-', 'Gate valve', '80', '-'],
        ['SYN-R03', '-', '-', 'QCR', 'AD01JR', '18-24', '-', 'Butterfly valve', '50', 'Valve 4089'],
        ['SYN-R04', '-', '-', 'QCW', 'AD01JS', '24', '-', 'Butterfly valve', '50', '-'],
    ],
    '4.3 Small-bore valves': [
        ['SYN-R07', '-', '-', '-', '-', '<=2', '-', 'Ball valve', '40', '-'],
    ],
    '4.4 Duty-dependent requirements': [
        ['SYN-R08', '-', '-', 'DR', 'AD01JR', '3', 'Double block', 'Gate valve', '60', '-'],
    ],
}


def rev_b():
    b = {k: [list(r) for r in v] for k, v in REV_A.items()}
    b['4.1 Explicit valve requirements'][0][7] = 'Butterfly valve'                       # R01 changed
    b['4.1 Explicit valve requirements'] = [r for r in b['4.1 Explicit valve requirements']
                                            if r[0] != 'SYN-R06']                        # R06 withdrawn
    b['4.2 Service-based requirements'][1][9] = '-'                                       # R03 exception removed
    return b


def build(path, revision, sections, changes):
    s = getSampleStyleSheet()
    small = s['BodyText'].clone('small', fontSize=7.2, leading=8.6)
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=30, rightMargin=30, topMargin=30,
                            bottomMargin=30, title=f'SYN-VSS-001 Rev {revision} (SYNTHETIC)')
    story = [Paragraph('<font color="#B00020"><b>SYNTHETIC SPECIFICATION - DEMONSTRATION ONLY - NOT A TENOVA OR '
                       'CUSTOMER REQUIREMENT</b></font>', s['Normal']),
             Paragraph('Manual Valve Selection Specification', s['Title']),
             Paragraph(f'Document: SYN-VSS-001 &nbsp;&nbsp; Revision: {revision} &nbsp;&nbsp; Drawing scope: '
                       '214THP1-DOINA-PSO-3005', s['Normal']),
             Paragraph('Invented rules to exercise the P&amp;ID validation demonstrator (multiple requirements, '
                       'conflicts, exceptions, missing context, revisions). They establish nothing about '
                       'engineering suitability.', s['Normal']),
             Paragraph('Columns: "-" means any. Size refers to the valve nominal size. Higher priority governs; '
                       'equal-priority rules requiring different types are a conflict.', s['Normal']),
             Spacer(1, 6)]
    if changes:
        story += [Paragraph('Revision changes: ' + '; '.join(changes), s['Normal']), Spacer(1, 6)]
    for title, rows in sections.items():
        story.append(Paragraph(title, s['Heading2']))
        t = Table([HEADER] + [[Paragraph(c.replace('"', '&quot;'), small) for c in r] for r in rows],
                  colWidths=[52, 45, 150, 38, 58, 45, 62, 85, 42, 70], repeatRows=1)
        t.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#5A6577')),
                               ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#142b45')),
                               ('TEXTCOLOR', (0, 0), (-1, 0), colors.white), ('FONTSIZE', (0, 0), (-1, 0), 7.2),
                               ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'), ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
        story += [t, Spacer(1, 8)]
    doc.build(story)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    build(OUT / 'SYN-VSS-001_revA.pdf', 'A', REV_A, [])
    build(OUT / 'SYN-VSS-001_revB.pdf', 'B', rev_b(),
          ['SYN-R01 required type Ball -> Butterfly', 'SYN-R06 withdrawn', 'SYN-R03 exception for valve 4089 removed'])
    print('written', sorted(p.name for p in OUT.glob('*.pdf')))


if __name__ == '__main__':
    main()
