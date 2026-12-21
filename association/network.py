"""Process pipeline connectivity graph (pure geometry; no PDF access, so synthetic fixtures use it directly).

Nodes are pipe endpoints after snapping. Edges are
- 'pipe' edges: straight process-pipe pieces (segments split at T-junctions);
- 'inline' edges: a recognised valve between its two connection ports, or a gap between two collinear,
  facing pipe ends that holds an in-line component (valve, reducer, or something not classified).

Connectivity rules:
- an endpoint touching another segment's interior is a T-junction (the segment is split there); where two
  collinear pieces meet on another segment's interior (rendered identically to a crossing) the junction is
  kept but marked uncertain, and attribute propagation through it is not authoritative (P3A);
- two segments whose interiors cross, without an endpoint at the crossing, are NOT connected
  (recorded as a crossing);
- a free pipe end is classified as a terminal: off-page connector, equipment, instrument or open end;
- conditional layers (tables that also hold drain stubs) are kept only where connected to the process network.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .linenumber import REDUCER


@dataclass
class Scene:
    """Everything the association needs from a drawing, in page coordinates (y down)."""
    pipes: list            # [{'p0': (x, y), 'p1': (x, y), 'layer': str, 'conditional': bool}]
    texts: list            # [{'text': str, 'rect': (x0, y0, x1, y1), 'vertical': bool, 'source': str}]
    leaders: list = field(default_factory=list)      # [[(x, y), ...]] polylines
    connectors: list = field(default_factory=list)   # [{'polygon': [(x, y), ...], 'texts': [str]}]
    equipment: np.ndarray = field(default_factory=lambda: np.zeros((0, 4)))
    instruments: np.ndarray = field(default_factory=lambda: np.zeros((0, 4)))
    valves: list = field(default_factory=list)       # [{'id', 'type', 'status', 'center', 'ports', 'label'}]
    arrows: list = field(default_factory=list)       # filled flow-arrow polygons [[(x, y), ...]]


@dataclass
class Edge:
    id: int
    a: int
    b: int
    kind: str                 # 'pipe' | 'inline'
    p0: tuple
    p1: tuple
    layer: str = ''
    contents: list = field(default_factory=list)   # inline: [{'kind': 'valve'|'reducer'|'unclassified', ...}]
    tags: list = field(default_factory=list)       # line-tag ids attached (filled by associate)

    @property
    def length(self):
        return float(np.hypot(self.p1[0] - self.p0[0], self.p1[1] - self.p0[1]))

    def boundary(self):
        """In-line contents that stop authoritative propagation of line attributes."""
        return [c for c in self.contents if c['kind'] in ('reducer', 'unclassified')]


def _seg_point_dist(S, p):
    """Distance from point p to every segment in S (N,4) and the projection parameter t in [0, 1]."""
    a, b = S[:, :2], S[:, 2:]
    d = b - a
    L2 = (d ** 2).sum(1)
    t = np.where(L2 > 0, ((p - a) * d).sum(1) / np.where(L2 > 0, L2, 1), 0)
    tc = np.clip(t, 0, 1)
    q = a + d * tc[:, None]
    return np.hypot(*(q - p).T), t, np.sqrt(L2)


def point_to_segment(p, p0, p1):
    d, t, _ = _seg_point_dist(np.array([[*p0, *p1]], float), np.asarray(p, float))
    return float(d[0]), float(t[0])


class Network:
    def __init__(self, scene: Scene, cfg: dict):
        self.cfg, self.scene = cfg, scene
        tol = cfg['tolerances_pt']
        self.nodes: list = []
        self.edges: list[Edge] = []
        self.crossings: list = []
        self.terminals: dict = {}
        self.valve_edge: dict = {}
        self.valve_ports: dict = {}
        self.port_evidence: dict = {}
        self.uncertain_junctions: dict = {}
        self.dropped_conditional = 0
        self._build(tol)

    # ---------------------------------------------------------------- construction
    def _build(self, tol):
        pipes = [p for p in self.scene.pipes if np.hypot(p['p1'][0] - p['p0'][0], p['p1'][1] - p['p0'][1]) > 1e-6]
        S = np.array([[*p['p0'], *p['p1']] for p in pipes], float).reshape(-1, 4)
        pieces = self._split_t_junctions(S, tol['t_junction'])
        self._find_crossings(S, tol['node_snap'])
        split_crossings = self._split_crossings(S, tol['t_junction'])
        ends = np.array([pt for i, t0, t1 in pieces for pt in (self._at(S[i], t0), self._at(S[i], t1))]).reshape(-1, 2)
        ids = self._cluster(ends, tol['node_snap'])
        for q in split_crossings:
            k = int(np.argmin(np.hypot(*(ends - q).T)))
            self.uncertain_junctions[ids[k]] = {
                'point': (round(float(q[0]), 2), round(float(q[1]), 2)),
                'note': 'two collinear pipe pieces meet on another pipe: drawn identically to a crossing of a '
                        'continuous line; junction semantics not established'}
        for k, (i, t0, t1) in enumerate(pieces):
            a, b = ids[2 * k], ids[2 * k + 1]
            if a == b:
                continue
            self._add_edge(a, b, 'pipe', tuple(self.nodes[a]), tuple(self.nodes[b]), layer=pipes[i]['layer'],
                           conditional=pipes[i].get('conditional', False))
        self._drop_unconnected_conditional(tol['valve_port_snap'])
        self._attach_valves(tol['valve_port_snap'])
        self._bridge_arrows(tol['terminal_contact'])
        self._classify_free_ends(tol['terminal_contact'], pre=True)
        self._pair_gaps(tol)
        self._classify_free_ends(tol['terminal_contact'])

    @staticmethod
    def _at(s, t):
        return (s[0] + (s[2] - s[0]) * t, s[1] + (s[3] - s[1]) * t)

    def _split_t_junctions(self, S, tol):
        splits = {i: {0.0, 1.0} for i in range(len(S))}
        if len(S):
            for p in np.vstack([S[:, :2], S[:, 2:]]):
                d, t, L = _seg_point_dist(S, p)
                hit = (d <= tol) & (t * L > tol) & ((1 - t) * L > tol)
                for i in np.where(hit)[0]:
                    splits[i].add(float(t[i]))
        out = []
        for i, ts in splits.items():
            ts = sorted(ts)
            out += [(i, a, b) for a, b in zip(ts[:-1], ts[1:]) if b - a > 1e-9]
        return out

    @staticmethod
    def _split_crossings(S, tol):
        """Points where two collinear, opposite pipe pieces both end on the interior of another pipe. Rendered,
        this is identical to a line crossing that pipe; only the segmentation makes it a 4-way junction
        (independent review: segmentation-dependent topology). Returned so the junction is marked uncertain."""
        out = []
        if not len(S):
            return out
        E = np.vstack([S[:, :2], S[:, 2:]])
        other = np.vstack([S[:, 2:], S[:, :2]])
        owner = np.concatenate([np.arange(len(S)), np.arange(len(S))])
        for k, p in enumerate(E):
            d, t, L = _seg_point_dist(S, p)
            hosts = np.where((d <= tol) & (t * L > tol) & ((1 - t) * L > tol))[0]
            if not len(hosts):
                continue
            u = other[k] - p
            u = u / (np.hypot(*u) or 1)
            for j in np.where(np.hypot(*(E - p).T) <= tol)[0]:
                if owner[j] == owner[k] or j <= k:
                    continue
                w = other[j] - p
                w = w / (np.hypot(*w) or 1)
                if float(np.dot(u, w)) <= -0.98:
                    out.append(p)
        return out

    def _find_crossings(self, S, tol):
        n = len(S)
        for i in range(n):
            p, r = S[i, :2], S[i, 2:] - S[i, :2]
            q, s = S[i + 1:, :2], S[i + 1:, 2:] - S[i + 1:, :2]
            den = r[0] * s[:, 1] - r[1] * s[:, 0]
            ok = np.abs(den) > 1e-9
            qp = q - p
            t = np.where(ok, (qp[:, 0] * s[:, 1] - qp[:, 1] * s[:, 0]) / np.where(ok, den, 1), -1)
            u = np.where(ok, (qp[:, 0] * r[1] - qp[:, 1] * r[0]) / np.where(ok, den, 1), -1)
            Li, Lj = np.hypot(*r), np.hypot(s[:, 0], s[:, 1])
            proper = ok & (t * Li > tol) & ((1 - t) * Li > tol) & (u * Lj > tol) & ((1 - u) * Lj > tol)
            for j in np.where(proper)[0]:
                x = p + r * t[j]
                self.crossings.append({'point': (round(float(x[0]), 2), round(float(x[1]), 2)),
                                       'note': 'segments cross without a junction: not connected'})

    def _cluster(self, pts, tol):
        parent = list(range(len(pts)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i in range(len(pts)):
            close = np.where(np.hypot(*(pts[i + 1:] - pts[i]).T) <= tol)[0] + i + 1
            for j in close:
                parent[find(j)] = find(i)
        roots, ids = {}, []
        for i in range(len(pts)):
            r = find(i)
            if r not in roots:
                roots[r] = len(self.nodes)
                self.nodes.append(tuple(map(float, pts[r])))
            ids.append(roots[r])
        return ids

    def _add_edge(self, a, b, kind, p0, p1, **kw):
        e = Edge(len(self.edges), a, b, kind, p0, p1, layer=kw.get('layer', ''), contents=kw.get('contents', []))
        e.conditional = kw.get('conditional', False)
        self.edges.append(e)
        return e

    def adjacency(self):
        adj = {i: [] for i in range(len(self.nodes))}
        for e in self.edges:
            if e is None:
                continue
            adj[e.a].append(e.id)
            adj[e.b].append(e.id)
        return adj

    def _drop_unconnected_conditional(self, port_tol):
        adj = self.adjacency()
        ports = np.array([p for v in self.scene.valves for p in v['ports']], float).reshape(-1, 2)
        seen = set()
        for start in range(len(self.nodes)):
            if start in seen or not adj[start]:
                continue
            comp, stack = [], [start]
            seen.add(start)
            while stack:
                n = stack.pop()
                comp.append(n)
                for eid in adj[n]:
                    e = self.edges[eid]
                    m = e.b if e.a == n else e.a
                    if m not in seen:
                        seen.add(m)
                        stack.append(m)
            eids = {eid for n in comp for eid in adj[n]}
            if all(self.edges[i].conditional for i in eids):
                near_port = len(ports) and any(np.hypot(*(ports - self.nodes[n]).T).min() <= port_tol for n in comp)
                if not near_port:
                    for i in eids:
                        self.edges[i] = None
                    self.dropped_conditional += len(eids)

    def degree(self, n, adj=None):
        return len((adj or self.adjacency())[n])

    def _attach_valves(self, tol):
        """Attach each valve's two ports to the pipe network (P3A, finding H-01).

        A port contact must be direction-compatible: a pipe at the contact node leaves the port outward along
        the valve axis. Among compatible contacts an exact one (within `valve_port_exact`) is taken; nearby
        free pipe ends are no longer preferred over it. Without an exact contact a single compatible contact
        within `valve_port_snap` is accepted and recorded as a gap; two or more competing ones leave the port
        unattached and the valve AMBIGUOUS (port_evidence). No inline edge is made unless both ports attach."""
        exact = self.cfg['tolerances_pt'].get('valve_port_exact', 0.5)
        cos_min = self.cfg['walk'].get('port_direction_cos', 0.8)
        adj = self.adjacency()
        live = [n for n in range(len(self.nodes)) if adj[n]]
        P = np.array([self.nodes[n] for n in live], float).reshape(-1, 2)
        for v in self.scene.valves:
            centre = np.asarray(v['center'], float)
            snapped, evidence = [], []
            for port in v['ports']:
                port = np.asarray(port, float)
                out = port - centre
                out = out / (np.hypot(*out) or 1)
                info = []
                if len(P):
                    d = np.hypot(*(P - port).T)
                    for k in np.argsort(d):
                        if d[k] > tol:
                            break
                        n = live[k]
                        cos = max(float(np.dot(self.direction(e, n), out)) for e in adj[n])
                        info.append({'node': n, 'distance': round(float(d[k]), 3), 'degree': len(adj[n]),
                                     'direction_cos': round(cos, 3), 'compatible': cos >= cos_min})
                viable = [i for i in info if i['compatible']]
                exact_hits = [i for i in viable if i['distance'] <= exact]
                if len(exact_hits) == 1:
                    pick, how = exact_hits[0], 'exact'
                elif exact_hits:   # two distinct exact, compatible contacts: competing, not resolved by distance
                    pick, how = None, 'ambiguous'
                elif len(viable) == 1:
                    pick, how = viable[0], 'gap'
                elif viable:
                    pick, how = None, 'ambiguous'
                else:
                    pick, how = None, 'none'
                snapped.append(pick['node'] if pick else None)
                evidence.append({'contact': how, 'chosen': pick, 'candidates': info})
            self.valve_ports[v['id']] = snapped
            self.port_evidence[v['id']] = evidence
            if snapped[0] is not None and snapped[1] is not None and snapped[0] != snapped[1]:
                e = self._add_edge(snapped[0], snapped[1], 'inline', self.nodes[snapped[0]], self.nodes[snapped[1]],
                                   contents=[{'kind': 'valve', 'valve_id': v['id'], 'type': v['type'],
                                              'status': v['status']}])
                self.valve_edge[v['id']] = e.id
                adj = self.adjacency()

    def _split_edge(self, eid, point):
        e = self.edges[eid]
        n = len(self.nodes)
        self.nodes.append(tuple(map(float, point)))
        self.edges[eid] = None
        for a, b, p0, p1 in ((e.a, n, e.p0, self.nodes[n]), (n, e.b, self.nodes[n], e.p1)):
            self._add_edge(a, b, e.kind, p0, p1, layer=e.layer, conditional=getattr(e, 'conditional', False))
        return n

    def _bridge_arrows(self, tol):
        """Flow arrows sit in the pipe: the pipe stops at the arrow base and continues from its tip (straight on,
        round a corner, or into another pipe). Link base end -> tip contact; arrows are not boundaries."""
        polys = [np.asarray(a, float) for a in self.scene.arrows if len(a) >= 3]
        groups = []
        for P in polys:   # arrowheads are often drawn as two filled halves
            box = np.r_[P.min(0) - 0.5, P.max(0) + 0.5]
            for g in groups:
                if box[0] <= g['box'][2] and box[2] >= g['box'][0] and box[1] <= g['box'][3] and box[3] >= g['box'][1]:
                    g['pts'] = np.vstack([g['pts'], P])
                    g['box'] = np.r_[np.minimum(g['box'][:2], box[:2]), np.maximum(g['box'][2:], box[2:])]
                    break
            else:
                groups.append({'pts': P, 'box': box})
        self.arrow_links = 0
        for g in groups:
            free = self._free_ends()
            box = g['box']
            for n, _ in free:
                p = np.asarray(self.nodes[n])
                dx = max(box[0] - p[0], 0, p[0] - box[2])
                dy = max(box[1] - p[1], 0, p[1] - box[3])
                if np.hypot(dx, dy) > tol:
                    continue
                d = np.hypot(*(g['pts'] - p).T)
                tip = g['pts'][int(np.argmax(d))]
                if d.max() < 3:
                    continue
                target = None
                for m, _ in self._free_ends():
                    if m != n and np.hypot(*(np.asarray(self.nodes[m]) - tip)) <= tol:
                        target = m
                        break
                if target is None:
                    for e in self.edges:
                        if e is None or e.kind != 'pipe' or n in (e.a, e.b):
                            continue
                        dist, t = point_to_segment(tip, e.p0, e.p1)
                        if dist <= tol:
                            if 0.02 < t < 0.98:
                                q = np.asarray(e.p0) + (np.asarray(e.p1) - np.asarray(e.p0)) * t
                                target = self._split_edge(e.id, q)
                            else:
                                target = e.a if t <= 0.02 else e.b
                            break
                if target is not None and target != n:
                    self._add_edge(n, target, 'inline', self.nodes[n], self.nodes[target],
                                   contents=[{'kind': 'flow_arrow'}])
                    self.arrow_links += 1
                break

    def _free_ends(self):
        adj = self.adjacency()
        out = []
        for n, eids in adj.items():
            if len(eids) == 1 and n not in self.terminals:
                e = self.edges[eids[0]]
                other = e.b if e.a == n else e.a
                u = np.subtract(self.nodes[n], self.nodes[other])
                L = np.hypot(*u)
                if L > 0:
                    out.append((n, u / L))
        return out

    def _classify_free_ends(self, tol, pre=False):
        """Free ends touching a connector, equipment or instrument become terminals. pre=True runs before
        gap pairing so connector and equipment ends are never paired across; instrument contacts and open
        ends are assigned afterwards (an in-line instrument between two collinear pipe ends is a gap)."""
        conn_segs = []
        for ci, c in enumerate(self.scene.connectors):
            poly = c['polygon']
            conn_segs += [(ci, *poly[k], *poly[(k + 1) % len(poly)]) for k in range(len(poly))]
        C = np.array([s[1:] for s in conn_segs], float).reshape(-1, 4)
        for n, _ in self._free_ends():
            p = np.asarray(self.nodes[n])
            kind, ref = None, None
            if len(C):
                d, _, _ = _seg_point_dist(C, p)
                k = int(np.argmin(d))
                if d[k] <= tol:
                    ci = conn_segs[k][0]
                    kind, ref = 'off_page_connector', {'connector': ci, 'texts': self.scene.connectors[ci]['texts']}
            checks = (('equipment', self.scene.equipment),) + (() if pre else (('instrument', self.scene.instruments),))
            for name, segs in checks:   # in-line instruments are bridged as gaps first; only leftovers terminate
                if kind is None and len(segs) and _seg_point_dist(np.asarray(segs, float), p)[0].min() <= tol:
                    kind = name
            if kind is None and not pre:
                kind = 'open_end'
            if kind:
                self.terminals[n] = {'kind': kind, 'point': tuple(round(c, 2) for c in self.nodes[n]), 'ref': ref}

    def _pair_gaps(self, tol):
        free = self._free_ends()
        best = {}
        for i, (a, u) in enumerate(free):
            pa = np.asarray(self.nodes[a])
            for j, (b, w) in enumerate(free):
                if i == j or float(np.dot(u, w)) > -0.98:
                    continue
                v = np.asarray(self.nodes[b]) - pa
                along, lateral = float(np.dot(v, u)), abs(float(u[0] * v[1] - u[1] * v[0]))
                if 0 < along <= tol['inline_gap_max'] and lateral <= tol['inline_gap_lateral']:
                    if a not in best or along < best[a][1]:
                        best[a] = (b, along)
        made = set()
        for a, (b, along) in best.items():
            if best.get(b, (None,))[0] != a or (b, a) in made or self._gap_blocked(a, b):
                continue
            made.add((a, b))
            self._add_edge(a, b, 'inline', self.nodes[a], self.nodes[b], contents=self._gap_contents(a, b, tol))

    def _gap_blocked(self, a, b):
        """A gap is not an in-line component if another pipe crosses it."""
        p0, p1 = np.asarray(self.nodes[a]), np.asarray(self.nodes[b])
        mid = (p0 + p1) / 2
        for e in self.edges:
            if e is None or e.kind != 'pipe' or a in (e.a, e.b) or b in (e.a, e.b):
                continue
            d, t = point_to_segment(mid, e.p0, e.p1)
            if d < 0.5 and 0 < t < 1:
                return True
        return False

    def _gap_contents(self, a, b, tol):
        p0, p1 = np.asarray(self.nodes[a]), np.asarray(self.nodes[b])
        L = float(np.hypot(*(p1 - p0)))
        u = (p1 - p0) / L
        contents, used = [], 0.0
        for v in self.scene.valves:
            if v['id'] in self.valve_edge:
                continue
            c = np.asarray(v['center'], float) - p0
            along, lat = float(np.dot(c, u)), abs(float(u[0] * c[1] - u[1] * c[0]))
            if 0 < along < L and lat <= 3.0:
                contents.append({'kind': 'valve', 'valve_id': v['id'], 'type': v['type'], 'status': v['status']})
                self.valve_edge[v['id']] = len(self.edges)
                ports = np.asarray(v['ports'], float)
                used += float(np.hypot(*(ports[1] - ports[0])))
        if L - used > 4.0:
            mid = (p0 + p1) / 2
            labels = [t for t in self.scene.texts if REDUCER.match(t['text'].strip())
                      and np.hypot(*(np.asarray(_centre(t['rect'])) - mid)) <= tol['reducer_label_radius']]
            if labels:
                lab = min(labels, key=lambda t: np.hypot(*(np.asarray(_centre(t['rect'])) - mid)))
                contents.append({'kind': 'reducer', 'label': lab['text'], 'evidence': 'reducer size label near gap'})
            else:
                contents.append({'kind': 'unclassified', 'length_pt': round(L - used, 1),
                                 'evidence': 'in-line gap not explained by a recognised valve'})
        return contents

    # ---------------------------------------------------------------- traversal
    def direction(self, eid, node):
        e = self.edges[eid]
        other = e.p1 if e.a == node else e.p0
        here = e.p0 if e.a == node else e.p1
        u = np.subtract(other, here)
        L = np.hypot(*u)
        return u / L if L else u

    def walk(self, start, came_from, adj=None):
        """Follow the line away from `start` (leaving edge `came_from` behind): elbows and straight-through
        tees are followed; at a tee entered from the branch, or at a terminal, the walk stops.
        Yields ('edge', eid, crossed_so_far) and finally ('stop', reason, crossed)."""
        adj = adj or self.adjacency()
        cos = self.cfg['walk']['straight_cos']
        cur, prev, crossed, seen = start, came_from, [], {came_from}
        d = -self.direction(came_from, start)
        for _ in range(self.cfg['walk']['max_steps']):
            opts = [e for e in adj[cur] if e != prev]
            if not opts:
                yield 'stop', self.terminals.get(cur, {'kind': 'open_end'})['kind'], crossed
                return
            if len(adj[cur]) == 2:
                nxt = opts[0]
            else:
                straight = [e for e in opts if float(np.dot(self.direction(e, cur), d)) >= cos]
                if not straight:
                    yield 'stop', 'branch point (entered from the branch; no straight continuation)', crossed
                    return
                nxt = straight[0]
                crossed = crossed + [{'kind': 'tee', 'point': tuple(round(c, 1) for c in self.nodes[cur])}]
            if cur in self.uncertain_junctions:
                crossed = crossed + [{'kind': 'uncertain_junction', 'point': self.uncertain_junctions[cur]['point']}]
            if nxt in seen:
                yield 'stop', 'loop', crossed
                return
            seen.add(nxt)
            e = self.edges[nxt]
            if e.kind == 'inline':
                crossed = crossed + [{'kind': c['kind'], 'edge': e.id, **{k: c[k] for k in ('valve_id', 'label')
                                                                           if k in c}} for c in e.contents]
            yield 'edge', nxt, crossed
            d = self.direction(nxt, cur)
            cur, prev = (e.b if e.a == cur else e.a), nxt
        yield 'stop', 'max steps', crossed

    def summary(self):
        live = [e for e in self.edges if e is not None]
        kinds = {}
        for t in self.terminals.values():
            kinds[t['kind']] = kinds.get(t['kind'], 0) + 1
        inline = [e for e in live if e.kind == 'inline']
        cont = {}
        for e in inline:
            for c in e.contents:
                cont[c['kind']] = cont.get(c['kind'], 0) + 1
        adj = self.adjacency()
        return {'pipe_edges': sum(e.kind == 'pipe' for e in live), 'inline_edges': len(inline),
                'inline_contents': cont, 'junctions': sum(len(v) >= 3 for v in adj.values()),
                'crossings_not_connected': len(self.crossings), 'terminals': kinds,
                'uncertain_junctions': len(self.uncertain_junctions),
                'conditional_edges_dropped': self.dropped_conditional,
                'flow_arrow_links': getattr(self, 'arrow_links', 0)}


def _centre(r):
    return ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
