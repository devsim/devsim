"""Minimal reproducer: devsim NodeVolume sums to more than the device volume when the
circumcenter of a tetrahedron lies outside the tetrahedron (3D).
See: https://github.com/devsim/devsim/issues/171
"""

import itertools
import math
import os
import tempfile
import devsim

devsim.set_parameter(name="signed_element_edge_couple", value=True)
is_signed_devsim = devsim.get_parameter(name="signed_element_edge_couple")


def det3(a, b, c):
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def exact_volume(p):
    a = [p[1][i] - p[0][i] for i in range(3)]
    b = [p[2][i] - p[0][i] for i in range(3)]
    c = [p[3][i] - p[0][i] for i in range(3)]
    return abs(det3(a, b, c)) / 6.0


def solve3(M, b):
    """Cramer's rule for a 3x3 system (no numpy needed)."""
    D = det3(*M)
    out = []
    for k in range(3):
        Mk = [list(r) for r in M]
        for i in range(3):
            Mk[i][k] = b[i]
        out.append(det3(*Mk) / D)
    return out


def circumcenter(p):
    # 2*(pi-p0).x = |pi|^2-|p0|^2, i = 1..3
    M = [[2 * (p[i][k] - p[0][k]) for k in range(3)] for i in (1, 2, 3)]
    b = [
        sum(p[i][k] ** 2 for k in range(3)) - sum(p[0][k] ** 2 for k in range(3))
        for i in (1, 2, 3)
    ]
    return solve3(M, b)


def inside(p, x):
    # barycentric coordinates of x
    M = [[p[i][k] - p[0][k] for i in (1, 2, 3)] for k in range(3)]
    lam = solve3(M, [x[k] - p[0][k] for k in range(3)])
    return min(lam) >= -1e-12 and sum(lam) <= 1 + 1e-12


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def add(a, b):
    return [a[i] + b[i] for i in range(3)]


def mul(a, k):
    return [a[i] * k for i in range(3)]


def dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def cross(a, b):
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def norm(a):
    return math.sqrt(dot(a, a))


def tri_circumcenter(a, b, c):
    ab, ac = sub(b, a), sub(c, a)
    n = cross(ab, ac)
    num = add(mul(cross(n, ab), dot(ac, ac)), mul(cross(ac, n), dot(ab, ab)))
    return add(a, mul(num, 1.0 / (2.0 * dot(n, n))))


def voronoi_sums(p):
    """Sum over the 6 edges of  L * A / 3, with A the area of the Voronoi face of the edge: the quadrilateral
    (edge midpoint m, circumcenter f1 of face (i,j,k), circumcenter c of the tet, circumcenter f2 of face (i,j,l)),
    which lies in the bisector plane of the edge.
    unsigned: 0.5*(|v0 x v1| + |v0 x v2|) as in TetrahedronEdgeCouple.cc;
    signed:   oriented polygon area projected on the edge direction (negative pieces reduce the sum)."""
    cc = circumcenter(p)
    uns = sig = 0.0
    for i, j in itertools.combinations(range(4), 2):
        k, l = [q for q in range(4) if q not in (i, j)]  # noqa: E741 Ambiguous variable name: `l`
        m = mul(add(p[i], p[j]), 0.5)
        e = sub(p[j], p[i])
        L = norm(e)
        eh = mul(e, 1.0 / L)
        f1 = tri_circumcenter(p[i], p[j], p[k])
        f2 = tri_circumcenter(p[i], p[j], p[l])
        v0 = sub(cc, m)
        v1 = sub(f1, cc)
        v2 = sub(f2, cc)
        uns += L * 0.5 * (norm(cross(v0, v1)) + norm(cross(v0, v2))) / 3.0
        sgn = 1.0 if dot(cross(sub(p[k], m), sub(p[l], m)), eh) > 0 else -1.0
        area = (
            sgn
            * 0.5
            * (
                dot(cross(sub(f1, m), sub(cc, m)), eh)
                + dot(cross(sub(cc, m), sub(f2, m)), eh)
            )
        )
        sig += L * area / 3.0
    return uns, sig


def run(points, label):
    d = tempfile.mkdtemp()
    msh = os.path.join(d, "t.msh")
    with open(msh, "w") as f:
        f.write("$MeshFormat\n2.2 0 8\n$EndMeshFormat\n")
        f.write('$PhysicalNames\n2\n2 1 "top"\n3 2 "bulk"\n$EndPhysicalNames\n')
        f.write("$Nodes\n4\n")
        for i, p in enumerate(points, 1):
            f.write("%d %r %r %r\n" % (i, *p))
        f.write(
            "$EndNodes\n$Elements\n2\n1 2 2 1 1 1 2 3\n2 4 2 2 1 1 2 3 4\n$EndElements\n"
        )
    devsim.create_gmsh_mesh(mesh="m", file=msh)
    devsim.add_gmsh_region(mesh="m", gmsh_name="bulk", region="r", material="Si")
    devsim.add_gmsh_contact(
        mesh="m", gmsh_name="top", region="r", name="c", material="metal"
    )
    devsim.finalize_mesh(mesh="m")
    devsim.create_device(mesh="m", device="d")
    nv = devsim.get_node_model_values(device="d", region="r", name="NodeVolume")
    cc = circumcenter(points)
    exact = exact_volume(points)
    uns, sig = voronoi_sums(points)
    print(
        "%-20s circumcenter inside: %-5s exact V=%.6g | devsim sum(NodeVolume)=%.6g (x%.2f) | "
        "unsigned model=%.6g | signed model=%.6g"
        % (label, inside(points, cc), exact, sum(nv), sum(nv) / exact, uns, sig)
    )
    devsim.delete_device(device="d")
    devsim.delete_mesh(mesh="m")


# regular-ish tetrahedron (circumcenter inside): sum(NodeVolume) must equal the volume
run(
    [
        (0, 0, 0),
        (1, 0, 0),
        (0.5, math.sqrt(3) / 2, 0),
        (0.5, math.sqrt(3) / 6, math.sqrt(2.0 / 3.0)),
    ],
    "regular tetrahedron",
)
# flat 'cap' tetrahedron: apex above the circumcenter of the base, circumcenter far below the base
run([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0.5, 0.5, 0.05)], "flat cap, h=0.05")
run([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0.5, 0.5, 0.2)], "cap, h=0.2")
