"""Pending reference construction from independently sampled, quantized geometry.

This does not change recognition, ownership or removal tolerances. A consensus is
new reference geometry: it remains pending until explicitly reviewed, and must
never be inferred from the instance being corrected.
"""
from __future__ import annotations
import copy
import numpy as np
from . import template_library as TL


def _align_subpath(a, b):
    A, B = np.asarray(a['points'], float), np.asarray(b['points'], float)
    if A.shape != B.shape or bool(a['closed']) != bool(b['closed']):
        return None
    choices = []
    for P in (B, B[::-1]):
        for shift in range(len(P) if a['closed'] else 1):
            Q = np.roll(P, shift, axis=0)
            choices.append((float(np.square(A-Q).sum()), Q))
    return min(choices, key=lambda q:q[0])


def _assign(reference, options, match):
    """Unique greedy correspondence; ties refuse rather than invent identity."""
    available = set(range(len(options)))
    if len(reference) != len(options):
        raise TL.TemplateError('reference path multiplicities differ')
    out, cost = [], 0.
    for a in reference:
        pairs = [(j, match(a, options[j])) for j in sorted(available)]
        pairs = [(j, x) for j,x in pairs if x is not None]
        pairs.sort(key=lambda x:x[1][0])
        if not pairs:
            raise TL.TemplateError('no structural reference correspondence')
        if len(pairs)>1 and abs(pairs[0][1][0]-pairs[1][1][0])<1e-12:
            # Identical repeated reference primitives have interchangeable
            # identities, but their multiplicity remains mandatory. Distinct
            # equally plausible geometries are still ambiguous.
            def points(q):
                return np.asarray(q).ravel() if isinstance(q, np.ndarray) else np.concatenate([points(x) for x in q])
            if not np.array_equal(points(pairs[0][1][1]), points(pairs[1][1][1])):
                raise TL.TemplateError('ambiguous reference correspondence')
        j,(d,Q)=pairs[0];available.remove(j);out.append(Q);cost+=d
    return cost,out


def _align_path(a, b):
    if (a['class'],a.get('rule')) != (b['class'],b.get('rule')):
        return None
    try:
        d,subs=_assign(a['subpaths'],b['subpaths'],_align_subpath)
    except TL.TemplateError:
        return None
    return d,subs


def consensus_template(template_id, references, grid_pt):
    """Construct a PENDING template from >=2 distinct independently selected sources.

    references: [{template, port_spacing_pt, identity: {document_sha256,
    instance, center}}]. Each source coordinate represents a grid cell of
    half-width grid_pt/2. Corresponding cells must intersect in both axes;
    their intersection midpoint is the reference estimate. No candidate
    geometry is accepted or used here. Ambiguous correspondence refuses.
    """
    if len(references)<2 or not np.isfinite(grid_pt) or grid_pt<=0:
        raise TL.TemplateError('consensus needs at least two sources and a positive grid')
    identities=[r['identity'] for r in references]
    keys=[(i.get('document_sha256'),i.get('instance')) for i in identities]
    if any(not a or not b for a,b in keys) or len(set(keys))!=len(keys):
        raise TL.TemplateError('consensus sources must have distinct document/instance identities')
    base=references[0]['template'];paths=copy.deepcopy(base['paths']);aligned=[];widths=[]
    for ref in references:
        t=ref['template'];w=float(ref['port_spacing_pt'])
        if t['component_type']!=base['component_type'] or not np.isfinite(w) or w<=0:
            raise TL.TemplateError('incompatible reference type or port spacing')
        candidates=[]
        for mirror in ([False,True] if t.get('mirror_allowed') else [False]):
            ps=copy.deepcopy(t['paths'])
            if mirror:
                for p in ps:
                    for s in p['subpaths']:
                        s['points']=(np.asarray(s['points'])*[1.,-1.]).tolist()
            try:
                candidates.append(_assign(paths,ps,_align_path))
            except TL.TemplateError:
                continue
        if not candidates:
            raise TL.TemplateError('sources do not have unique corresponding path structure')
        aligned.append(min(candidates,key=lambda x:x[0])[1]);widths.append(w)
    for ip,p in enumerate(paths):
        for isp,sp in enumerate(p['subpaths']):
            pts=np.array([a[ip][isp] for a in aligned])
            half=np.array([grid_pt/(2*w) for w in widths])[:,None,None]
            lo=(pts-half).max(axis=0);hi=(pts+half).min(axis=0)
            if np.any(lo>hi+1e-9):
                raise TL.TemplateError('corresponding reference coordinate grid cells do not intersect')
            sp['points']=((lo+hi)/2).tolist()
    provenance={'kind':'drawing_instance','document_sha256':identities[0]['document_sha256'],
                'created_by':'reference_consensus','reference_instances':copy.deepcopy(identities),
                'quantization':{'grid_pt':float(grid_pt),'model':'intersection of independently sampled coordinate cells',
                                'source_port_spacings_pt':widths},
                'selection':'independent source path correspondence; pending engineer review'}
    policies={r['template']['provenance'].get('fill_policy') for r in references}
    if len(policies)>1:
        raise TL.TemplateError('reference fill policies differ')
    if policies == {'reference_paths'}:
        provenance['fill_policy']='reference_paths'
    out=TL.new_template(template_id,base['component_type'],'independent quantized reference consensus',paths,
                        provenance,mirror_allowed=all(r['template'].get('mirror_allowed') for r in references))
    problems=TL.validate(out)
    if problems:
        raise TL.TemplateError('consensus reference invalid: '+'; '.join(problems))
    return out
