"""Independent stage 3 review probes; reports behavior, not a regression gate.

Written for the review in problems_stage3.md, which reproduced three defects
with it. Since the fixes each probe is expected to print a refusal or the
current answer where it used to print a silently wrong one; the tests that
assert that are in tests/test_mesh_fields.py, section 5.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from g4meshfield import Mesh, MeshField
from g4system import RANKS
import g4mapping
from test_mesh_fields import NearestPoint, heated


def cloud(measures, points=None):
    return Mesh('Box', 'body', points or [(0, 0, 0), (1, 0, 0)],
                cell_type='vertex', measures=measures)


def attempt(probe):
    try:
        return probe()
    except Exception as refused:
        return f"refused: {type(refused).__name__}: {str(refused)[:160]}"


if __name__ == '__main__':
    a, b = cloud([1, 1]), cloud([1, 9])
    old = MeshField(a, [300, 600], 'local')
    new = MeshField(b, [300, 600], 'local')
    print('F1 same mesh:', a.same(b), 'means:', old.reduce(), new.reduce(),
          'residual:', attempt(lambda: RANKS['mesh_field'].change(old, new)))

    def wire():
        system, sink = heated(MeshField(a, [10, 20], 'total', 'point'), holds=b)
        system.run(t_end=1, dt=1)
        return f"received measures {sink.seen.mesh.measures}"
    print('F1 sink expected measures:', b.measures, '->', attempt(wire))

    target = cloud([1, 1], [(0.1, 0, 0), (.9, 0, 0)])
    field = MeshField(a, [10, 20], 'total', 'point')
    with g4mapping.use_backend(NearestPoint()):
        first = g4mapping.map_field(field, target, 'conservative:nearest-neighbor')

        def mutate():
            field.values[:] = [100, 200]
        print('F2 changing a field in place:', attempt(mutate))
        changed = MeshField(a, [100, 200], 'total', 'point')
        second = g4mapping.map_field(changed, target, 'conservative:nearest-neighbor')
        print('F2 changed source:', changed.reduce(), 'received:', second.reduce(),
              'same cached result:', first is second, 'reported residual:',
              second.transfer['residual'])

    signed = MeshField(a, [-1, 1], 'total', 'point')
    other = cloud([1, 1], [(.8, 0, 0), (.9, 0, 0)])
    with g4mapping.use_backend(NearestPoint()):
        print('F3 signed zero-integral mapping:', attempt(
            lambda: g4mapping.map_field(signed, other,
                                        'scaled-consistent:nearest-neighbor').values))
