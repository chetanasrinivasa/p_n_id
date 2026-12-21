"""Render a hash-bound technical path reference without editing or approving a PDF.

The reference is an independently annotated, local JSON fixture. It is not an
ownership template, an approval, or an input to the production editing engine.
Usage: python tools/render_golden_reference.py DRAWING.pdf REFERENCE.json OUTDIR
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import sys
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from replacement import contentstream as cs

COLOURS = {'remove': '#d52d35', 'retain': '#158149', 'ambiguous': '#d18b00'}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve_roles(objs, reference):
    by_span = {(o.stream, o.start, o.end): o for o in objs if not o.clip and o.subpaths}
    roles = {}
    for role in COLOURS:
        for entry in reference['paths'].get(role, []):
            span = tuple(entry['span'])
            if span in roles:
                raise ValueError(f'path assigned more than one role: {span}')
            if span not in by_span:
                raise ValueError(f'reference path absent from source: {span}')
            obj = by_span[span]
            if entry.get('paint', obj.paint) != obj.paint:
                raise ValueError(f'path paint differs from reference: {span}')
            roles[span] = (role, entry, obj)
    return roles


def svg_path(obj):
    commands = []
    for op, pts in obj.items:
        if op in ('m', 'l'):
            commands.append(f'{op.upper()} {pts[0][0]:.9f} {pts[0][1]:.9f}')
        elif op == 'c':
            commands.append('C ' + ' '.join(f'{v:.9f}' for p in pts for v in p))
        elif op == 'h':
            commands.append('Z')
        else:
            raise ValueError(f'unsupported reference path item: {op}')
    if obj.paint in ('s', 'b', 'b*'):
        commands.append('Z')
    return ' '.join(commands)


def _image(page, clip, x, y, width, height):
    pix = page.get_pixmap(matrix=fitz.Matrix(8, 8), clip=fitz.Rect(clip), alpha=False)
    data = base64.b64encode(pix.tobytes('png')).decode('ascii')
    return (f'<image x="{x}" y="{y}" width="{width}" height="{height}" '
            f'preserveAspectRatio="none" xlink:href="data:image/png;base64,{data}"/>')


def render(drawing, reference_file, outdir):
    drawing, outdir = Path(drawing), Path(outdir)
    ref = json.loads(Path(reference_file).read_text())
    sources = {drawing.resolve(), Path(reference_file).resolve()}
    if ref.get('legend'):
        sources.add((drawing.parent.parent / ref['legend']['file']).resolve())
    if any((outdir / name).resolve() in sources for name in
           ('golden_reference.svg', 'golden_reference.png', 'render_manifest.json')):
        raise ValueError('evidence outputs must not overwrite a source or reference file')
    before = digest(drawing)
    if before != ref['document_sha256']:
        raise ValueError('source PDF hash differs from the reference')
    if ref.get('approval_status') != 'technical_proposal_unapproved':
        raise ValueError('this renderer accepts unapproved technical proposals only')
    esc = lambda v: html.escape(str(v), quote=True)
    with fitz.open(drawing) as doc:
        page = doc[ref.get('page_index', 0)]
        roles = resolve_roles(cs.page_paths(doc, page), ref)
        clip = ref['view_clip']
        scale = 680 / (clip[2] - clip[0])
        height = (clip[3] - clip[1]) * scale
        if height > 690:
            raise ValueError('reference crop is too tall for the evidence layout')
        svg = ['<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               'width="1920" height="1080" viewBox="0 0 1920 1080">',
               '<rect width="1920" height="1080" fill="white"/>',
               '<style>text {font-family: sans-serif; fill:#18304a} .small {font-size:17px}</style>',
               f'<text x="35" y="38" font-size="27">{esc(ref["label"])} — read-only golden reference</text>',
               '<text x="35" y="70" font-size="19" fill="#aa2830">TECHNICAL PROPOSAL — ENGINEER APPROVAL PENDING — NO PDF EDIT</text>',
               '<text x="35" y="109" font-size="21">Original drawing</text>',
               '<text x="750" y="109" font-size="21">Proposed path classification</text>',
               _image(page, clip, 35, 125, 680, height)]
        # Render the overlay in its own viewport before composing the page. This
        # also clips long retained pipes in SVG renderers with limited clipPath support.
        overlay = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
                   f'width="680" height="{height}" viewBox="{clip[0]} {clip[1]} '
                   f'{clip[2]-clip[0]} {clip[3]-clip[1]}">',
                   _image(page, clip, clip[0], clip[1], clip[2]-clip[0], clip[3]-clip[1])]
        for role in ('retain', 'ambiguous', 'remove'):
            for rr, entry, obj in roles.values():
                if rr != role:
                    continue
                rule = 'evenodd' if '*' in obj.paint else 'nonzero'
                fill = COLOURS[role] if obj.filled else 'none'
                overlay.append(f'<path d="{svg_path(obj)}" fill="{fill}" fill-opacity="0.30" '
                               f'fill-rule="{rule}" stroke="{COLOURS[role]}" stroke-width="0.16"/>')
        overlay.append('</svg>')
        with fitz.open(stream='\n'.join(overlay).encode(), filetype='svg') as ov:
            data = base64.b64encode(ov[0].get_pixmap(alpha=False).tobytes('png')).decode('ascii')
        svg.append(f'<image x="750" y="125" width="680" height="{height}" '
                   f'preserveAspectRatio="none" xlink:href="data:image/png;base64,{data}"/>')
        for port in ref['ports']:
            x, y = port['point']
            px, py = 750 + (x - clip[0]) * scale, 125 + (y - clip[1]) * scale
            svg.extend([f'<circle cx="{px}" cy="{py}" r="7" fill="white" stroke="#1662be" stroke-width="3"/>',
                        f'<text x="{px + 9}" y="{py - 9}" class="small">{esc(port["id"])}</text>'])
        svg.append('<text x="1490" y="109" font-size="21">Independent project legend</text>')
        if ref.get('legend'):
            legend = drawing.parent.parent / ref['legend']['file']
            if digest(legend) != ref['legend']['sha256']:
                raise ValueError('legend PDF hash differs from reference')
            with fitz.open(legend) as ld:
                svg.append(_image(ld[ref['legend'].get('page_index', 0)], ref['legend']['clip'], 1490, 130, 385, 255))
        for i, (role, caption) in enumerate((('remove', 'Red: proposed removal'), ('retain', 'Green: retain'),
                                            ('ambiguous', 'Amber: ambiguous paths'))):
            yy = 425 + i * 35
            svg.extend([f'<rect x="1490" y="{yy-15}" width="20" height="20" fill="{COLOURS[role]}"/>',
                        f'<text x="1520" y="{yy}" class="small">{caption}: {len(ref["paths"].get(role, []))}</text>'])
        lines = ref.get('display_notes', [])
        for i, line in enumerate(lines):
            svg.append(f'<text x="1490" y="{560 + i * 28}" class="small">{esc(line)}</text>')
        y0 = max(845, 150 + height)
        for i, line in enumerate(ref.get('footer_lines', [])):
            svg.append(f'<text x="35" y="{y0 + i * 27}" class="small">{esc(line)}</text>')
        svg.extend([f'<text x="35" y="1055" font-size="14">Source SHA-256: {before} — vector overlays are display only.</text>',
                    '</svg>'])
    if digest(drawing) != before:
        raise RuntimeError('source changed during rendering')
    outdir.mkdir(parents=True, exist_ok=True)
    svg_bytes = '\n'.join(svg).replace('class="small"', 'font-size="17"').replace(
        '<text ', '<text font-family="Helvetica" ').encode()
    (outdir / 'golden_reference.svg').write_bytes(svg_bytes)
    with fitz.open(stream=svg_bytes, filetype='svg') as view:
        view[0].get_pixmap(alpha=False).save(outdir / 'golden_reference.png')
    if digest(drawing) != before:
        raise RuntimeError('source changed during evidence export')
    if ref.get('legend') and digest(legend) != ref['legend']['sha256']:
        raise RuntimeError('legend changed during evidence export')
    result = {'document_sha256': before, 'reference_sha256': digest(reference_file),
              'source_unchanged': True, 'approval_status': ref['approval_status'],
              'roles': {role: len(ref['paths'].get(role, [])) for role in COLOURS},
              'artifacts': {p.name: digest(p) for p in outdir.glob('golden_reference.*')}}
    (outdir / 'render_manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    print(json.dumps(render(*sys.argv[1:4]), indent=2))
