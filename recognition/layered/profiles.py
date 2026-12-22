"""Layer roles for the layer-aware passes (layer_profiles.json).

This configuration is used by recognition only. The engine's own 'exclude_layers' (symbol_library.json) is shared with
geometry ownership and vector replacement and is neither read nor changed here.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DEFAULT = Path(__file__).with_name('layer_profiles.json')
UNASSIGNED = 'unassigned'


class ProfileError(ValueError):
    pass


@dataclass
class Profile:
    version: str
    roles: dict           # role -> [layer names]
    passes: dict          # pass -> {'search': [roles], 'connect': [roles]}
    known_mixed: dict

    def __post_init__(self):
        self._role = {}
        for role, layers in self.roles.items():
            for layer in layers:
                if layer in self._role:
                    raise ProfileError(f'layer {layer!r} has two roles: {self._role[layer]} and {role}')
                self._role[layer] = role
        for name, p in self.passes.items():
            unknown = [r for k in ('search', 'connect') for r in p.get(k, ()) if r not in self.roles]
            if unknown or not p.get('search'):
                raise ProfileError(f'pass {name!r}: unknown roles {unknown} or no search role')

    def role(self, layer):
        return self._role.get(layer or '', UNASSIGNED)

    def search(self, name):
        return tuple(self.passes[name]['search'])

    def connect(self, name):
        return tuple(self.passes[name].get('connect', ()))

    def coverage(self, layer_counts):
        """What the profile does with every layer of a document. Unassigned layers are reported, never ignored in
        silence; a pass whose search layers are all absent is reported as not applicable."""
        layers = [{'layer': name, 'paths': n, 'role': self.role(name), 'mixed': self.known_mixed.get(name)}
                  for name, n in sorted(layer_counts.items(), key=lambda kv: -kv[1])]
        present = {x['role'] for x in layers if x['paths']}
        return {'profile_version': self.version, 'layers': layers,
                'unassigned': [x for x in layers if x['role'] == UNASSIGNED and x['paths']],
                'passes': {k: {'applicable': any(r in present for r in p['search']),
                               'missing_roles': [r for r in p['search'] if r not in present]}
                           for k, p in self.passes.items()}}


def load(path=DEFAULT):
    d = json.loads(Path(path).read_text())
    return Profile(d['version'], d['roles'], d['passes'], d.get('known_mixed', {}))
