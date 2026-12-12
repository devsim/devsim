"""DEVSIM 2D: built-in |cot| couples/volumes vs signed ones on unfolded, non-Delaunay and Delaunay meshes.

Needs numpy, scipy, devsim. Run: python repro_signed_couples_2d.py  (prints two Markdown tables).
Added from: https://github.com/devsim/devsim/issues/182
"""

import contextlib
import io
import itertools
from importlib.metadata import version

import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import Delaunay

with contextlib.redirect_stdout(io.StringIO()):
    import devsim
    from devsim.python_packages import model_create as mc
    from devsim.python_packages import simple_physics as sp

devsim.set_parameter(name="signed_element_edge_couple", value=True)
is_signed_devsim = devsim.get_parameter(name="signed_element_edge_couple")

UM = 1e-4  # cm per micron
LENGTH, HEIGHT, NX, NY = 0.8, 0.08, 80, 4  # um
DOPING = 1e17
JUNCTION = LENGTH / 2 + LENGTH / NX / 2
BIASES = (0.0, -1.0, -2.0)
AREA = LENGTH * HEIGHT * UM**2
CELL = LENGTH / NX * HEIGHT / NY
#print("devsim", version("devsim"), "numpy", version("numpy"), "scipy", version("scipy"))


def grid(jitter, seed):
    """Right-angle grid (jitter 0) or jittered grid with random diagonals (not Delaunay)."""
    rng = np.random.default_rng(seed)
    xs, ys = np.linspace(0, LENGTH, NX + 1), np.linspace(0, HEIGHT, NY + 1)
    pts = np.array([(x, y) for y in ys for x in xs])
    if jitter:
        for j in range(1, NY):
            for i in range(1, NX):
                pts[j * (NX + 1) + i] += rng.uniform(-jitter, jitter, 2) * (
                    xs[1],
                    ys[1],
                )
    tris = []
    for j in range(NY):
        for i in range(NX):
            a = j * (NX + 1) + i
            b, c, d = a + 1, a + NX + 1, a + NX + 2
            if not jitter or rng.random() < 0.5:
                tris += [(a, b, d), (a, d, c)]
            else:
                tris += [(a, b, c), (b, d, c)]
    return pts, np.array(tris)


def delaunay(pts):
    tris = Delaunay(pts).simplices
    cross = signed_cross(pts, tris)
    tris = tris[
        np.abs(cross) > 1e-12 * CELL
    ]  # drop zero-area slivers on collinear boundary points
    cross = signed_cross(pts, tris)
    tris[cross < 0] = tris[cross < 0][:, [0, 2, 1]]  # counter-clockwise
    return tris


def signed_cross(pts, tris):
    u, v = pts[tris[:, 1]] - pts[tris[:, 0]], pts[tris[:, 2]] - pts[tris[:, 0]]
    return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]


def check_mesh(pts, tris):
    row = NX + 1
    assert np.all(signed_cross(pts, tris) > 0), "folded or zero-area triangle"
    assert (
        abs(0.5 * signed_cross(pts, tris).sum() - LENGTH * HEIGHT)
        < 1e-12 * LENGTH * HEIGHT
    )
    edges = {
        tuple(sorted(e))
        for t in tris
        for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))
    }
    for j in range(NY):  # contact segments must be triangle edges
        assert (j * row, (j + 1) * row) in edges and (
            j * row + NX,
            (j + 1) * row + NX,
        ) in edges


def max_angle_and_obtuse(pts, tris):
    ang = []
    for k in range(3):
        p = pts[tris[:, k]]
        a, b = pts[tris[:, (k + 1) % 3]] - p, pts[tris[:, (k + 2) % 3]] - p
        c = np.einsum("ij,ij->i", a, b) / (
            np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1)
        )
        ang.append(np.degrees(np.arccos(np.clip(c, -1, 1))))
    ang = np.array(ang)
    return int(np.sum(ang.max(0) > 90)), float(ang.max())


def couples_and_volumes(xy, tris, ends, signed):
    """Per-edge couples (L/2)*cot(theta) and node volumes 0.25*couple*L; unsigned uses |cot|, as DEVSIM does."""
    n = len(xy)
    key = lambda a, b: np.minimum(a, b) * n + np.maximum(a, b)  # noqa: E731
    index = dict(zip(key(ends[:, 0], ends[:, 1]).tolist(), itertools.count()))
    couples, volumes, count = np.zeros(len(ends)), np.zeros(n), np.zeros(len(ends), int)
    for k in range(3):
        apex, a, b = tris[:, k], tris[:, (k + 1) % 3], tris[:, (k + 2) % 3]
        u, v = xy[a] - xy[apex], xy[b] - xy[apex]
        cross = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0])
        dot = np.einsum("ij,ij->i", u, v)
        half_cot = 0.5 * (dot if signed else np.abs(dot)) / cross
        length = np.hypot(*(xy[a] - xy[b]).T)
        e = np.array([index[q] for q in key(a, b).tolist()])
        np.add.at(couples, e, half_cot * length)
        np.add.at(count, e, 1)
        np.add.at(volumes, a, 0.25 * half_cot * length**2)
        np.add.at(volumes, b, 0.25 * half_cot * length**2)
    return couples, volumes, count


def build(name, pts, tris, signed):
    with contextlib.redirect_stdout(io.StringIO()):  # DEVSIM prints mesh statistics
        return _build(name, pts, tris, signed)


def _build(name, pts, tris, signed):
    row = NX + 1
    el = []
    for t in tris:
        el += [2, 0, *map(int, t)]
    for j in range(NY):
        el += [1, 1, j * row, (j + 1) * row, 1, 2, j * row + NX, (j + 1) * row + NX]
    coords = np.column_stack([pts * UM, np.zeros(len(pts))]).ravel()
    devsim.create_gmsh_mesh(
        mesh=name,
        coordinates=list(coords),
        elements=el,
        physical_names=["si", "left", "right"],
    )
    devsim.add_gmsh_region(mesh=name, gmsh_name="si", region="si", material="Silicon")
    for c in ("left", "right"):
        devsim.add_gmsh_contact(
            mesh=name, gmsh_name=c, region="si", material="metal", name=c
        )
    devsim.finalize_mesh(mesh=name)
    devsim.create_device(mesh=name, device=name)
    xy = np.column_stack(
        [
            np.asarray(devsim.get_node_model_values(device=name, region="si", name=a))
            for a in "xy"
        ]
    )
    t = np.asarray(
        devsim.get_element_node_list(device=name, region="si"), dtype=np.int64
    ).reshape(-1, 3)
    devsim.edge_from_node_model(device=name, region="si", node_model="node_index")
    ends = np.column_stack(
        [
            np.asarray(
                devsim.get_edge_model_values(
                    device=name, region="si", name=f"node_index@{e}"
                )
            )
            for e in ("n0", "n1")
        ]
    ).astype(np.int64)
    info = dict(xy=xy, tris=t, ends=ends)
    if signed:
        c, v, _ = couples_and_volumes(xy, t, ends, True)
        devsim.edge_solution(device=name, region="si", name="SignedEdgeCouple")
        devsim.set_edge_values(
            device=name, region="si", name="SignedEdgeCouple", values=list(c)
        )
        devsim.node_solution(device=name, region="si", name="SignedNodeVolume")
        devsim.set_node_values(
            device=name, region="si", name="SignedNodeVolume", values=list(v)
        )
        devsim.set_parameter(
            device=name, name="edge_couple_model", value="SignedEdgeCouple"
        )
        devsim.set_parameter(
            device=name, name="node_volume_model", value="SignedNodeVolume"
        )
    return info


def geometry(name, pts, tris):
    """Table A row from a device with built-in couples (nothing installed)."""
    g = build(name, pts, tris, False)
    xy, t, ends = g["xy"], g["tris"], g["ends"]
    ec = np.asarray(
        devsim.get_edge_model_values(device=name, region="si", name="EdgeCouple")
    )
    nv = np.asarray(
        devsim.get_node_model_values(device=name, region="si", name="NodeVolume")
    )
    c_abs, v_abs, _ = couples_and_volumes(xy, t, ends, False)
    if not is_signed_devsim:
        assert np.allclose(ec, c_abs, rtol=1e-10, atol=0) and np.allclose(
            nv, v_abs, rtol=1e-10, atol=0
        ), "DEVSIM != |cot| formula"
    c_sgn, v_sgn, count = couples_and_volumes(xy, t, ends, True)
    if is_signed_devsim:
        assert np.allclose(ec, c_sgn, rtol=1e-10, atol=0) and np.allclose(
            nv, v_sgn, rtol=1e-10, atol=0
        ), "DEVSIM != cot formula"
    interior = count == 2
    boundary_node = np.zeros(len(xy), bool)
    boundary_node[ends[~interior].ravel()] = True
    f = xy[:, 0] + 2 * xy[:, 1]  # same units as the edge lengths (cm)
    length = np.hypot(*(xy[ends[:, 0]] - xy[ends[:, 1]]).T)

    def residual(c):
        flux = c * (f[ends[:, 1]] - f[ends[:, 0]]) / length  # flux from n0 to n1 side
        net, absum = np.zeros(len(xy)), np.zeros(len(xy))
        np.add.at(net, ends[:, 0], flux), np.add.at(net, ends[:, 1], -flux)
        np.add.at(absum, ends[:, 0], np.abs(c)), np.add.at(absum, ends[:, 1], np.abs(c))
        ok = ~boundary_node
        return float(np.max(np.abs(net[ok]) / absum[ok]))

    obtuse, amax = max_angle_and_obtuse(pts, tris)
    return dict(
        n=len(tris),
        obtuse=obtuse,
        amax=amax,
        nci=int(np.sum((c_sgn < 0) & interior)),
        ncb=int(np.sum((c_sgn < 0) & ~interior)),
        nv=int(np.sum(v_sgn < 0)),
        vb=nv.sum() / AREA,
        vs=v_sgn.sum() / AREA,
        rb=residual(ec),
        rs=residual(c_sgn),
    )


def solve(log):
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            info = devsim.solve(
                type="dc",
                absolute_error=1e10,
                relative_error=1e-6,
                maximum_iterations=40,
                info=True,
            )
        except devsim.error:
            log.append((False, 40))
            return False
    its = len(info.get("iterations", [])) if isinstance(info, dict) else 0
    ok = bool(info.get("converged", True)) if isinstance(info, dict) else True
    log.append((ok, its))
    return ok


def width_um(dev):
    v = {
        k: np.asarray(devsim.get_node_model_values(device=dev, region="si", name=k))
        for k in ("x", "y", "Electrons", "Holes", "NetDoping")
    }
    xy = np.column_stack([v["x"], v["y"]]) / UM
    rho = v["Holes"] - v["Electrons"] + v["NetDoping"]
    xs = np.linspace(0, LENGTH, 4001)
    s = LinearNDInterpolator(xy, rho)(
        np.column_stack([xs, np.full_like(xs, HEIGHT / 2)])
    )
    return float(np.trapezoid(np.abs(s), xs) / DOPING)


def sweep(name, pts, tris, signed):
    build(name, pts, tris, signed)
    log, widths = [], []
    with contextlib.redirect_stdout(io.StringIO()):
        sp.SetSiliconParameters(name, "si", 300)
        mc.CreateNodeModel(name, "si", "Acceptors", f"{DOPING}*step({JUNCTION * UM}-x)")
        mc.CreateNodeModel(name, "si", "Donors", f"{DOPING}*step(x-{JUNCTION * UM})")
        mc.CreateNodeModel(name, "si", "NetDoping", "Donors-Acceptors")
        sp.CreateSolution(name, "si", "Potential")
        sp.CreateSiliconPotentialOnly(name, "si")
        for c in ("left", "right"):
            sp.CreateSiliconPotentialOnlyContact(name, "si", c)
            devsim.set_parameter(device=name, name=sp.GetContactBiasName(c), value=0.0)
    if solve(log):
        with contextlib.redirect_stdout(io.StringIO()):
            for carrier, init in (
                ("Electrons", "IntrinsicElectrons"),
                ("Holes", "IntrinsicHoles"),
            ):
                sp.CreateSolution(name, "si", carrier)
                devsim.set_node_values(
                    device=name, region="si", name=carrier, init_from=init
                )
            sp.CreateSiliconDriftDiffusion(name, "si")
            for c in ("left", "right"):
                sp.CreateSiliconDriftDiffusionAtContact(name, "si", c)
        ok, bias = solve(log), 0.0
        for target in BIASES:
            for step in np.linspace(bias, target, 5)[1:]:
                if not ok:
                    break
                devsim.set_parameter(
                    device=name, name=sp.GetContactBiasName("left"), value=float(step)
                )
                ok = solve(log)
            bias = target
            if ok:
                widths.append(width_um(name))
    return widths, all(o for o, _ in log) and len(widths) == 3, max(i for _, i in log)


CASES = [
    ("right-angle", 0.0, 3, False),
    ("jitter 0.05 s3", 0.05, 3, False),
    ("jitter 0.05 s3 Delaunay", 0.05, 3, True),
    ("jitter 0.35 s3", 0.35, 3, False),
    ("jitter 0.35 s3 Delaunay", 0.35, 3, True),
    ("jitter 0.35 s8", 0.35, 8, False),
    ("jitter 0.35 s8 Delaunay", 0.35, 8, True),
]
A, B, ref = [], [], None
for k, (label, jit, seed, dela) in enumerate(CASES):
    pts, tris = grid(jit, seed)
    if dela:
        tris = delaunay(pts)
    check_mesh(pts, tris)
    g = geometry(f"geo{k}", pts, tris)
    A.append(
        f"| {label} | {g['n']} | {g['obtuse']} | {g['amax']:.0f}° | {g['nci']}/{g['ncb']} | {g['nv']} | {g['vb']:.4f} | {g['vs']:.6f} | {g['rb']:.1e} | {g['rs']:.1e} |"
    )
    res = {
        kind: sweep(f"{kind}{k}", pts, tris, kind == "signed")
        for kind in ("builtin", "signed")
    }
    if ref is None:
        assert res["builtin"][1] and res["signed"][1]
        ref = res["builtin"][0]
        continue
    cell = {}
    for kind, (w, ok, its) in res.items():
        cell[kind] = (
            " / ".join(f"{100 * (a / b - 1):+.2f}" for a, b in zip(w, ref))
            if len(w) == 3
            else "n/a",
            its,
            ok,
        )
    B.append(
        f"| {label} | {cell['builtin'][0]} | {cell['signed'][0]} | {cell['builtin'][1]} / {cell['signed'][1]} | "
        f"{'yes' if cell['builtin'][2] else 'no'} / {'yes' if cell['signed'][2] else 'no'} |"
    )
print(
    "\nRight-angle depletion widths at 0 / -1 / -2 V (um):",
    " / ".join(f"{w:.4f}" for w in ref),
)
print(
    "\nTable A\n\n| mesh | triangles | obtuse | max angle | neg couples int/bnd | neg volumes | sum V/A built-in | sum V/A signed | lin. residual built-in | lin. residual signed |\n|---|---|---|---|---|---|---|---|---|---|"
)
print("\n".join(A))
print(
    "\nTable B: width error vs right-angle mesh at 0 / -1 / -2 V (%)\n\n| mesh | built-in err % | signed err % | max Newton its (built-in / signed) | converged (built-in / signed) |\n|---|---|---|---|---|"
)
print("\n".join(B))
