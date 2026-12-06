import platform
from importlib.metadata import version

import devsim
import mpmath as mp

mp.mp.dps = 30
XS = [0.01, 1.0, 1e20 / 2.86e19, 2e20 / 2.86e19, 8.4629, 8.4630, 10.0, 20.0, 100.0]
KT_300K = 0.025852  # eV, only used to express the error in mV


def exact_inv_fermi(x):
    # normalized F_{1/2}(eta) = -Li_{3/2}(-exp(eta))
    def f(eta):
        return -mp.re(mp.polylog(1.5, -mp.exp(eta))) - x

    lo = mp.log(x) - 2
    hi = max(mp.log(x), (3 * mp.sqrt(mp.pi) * x / 4) ** (mp.mpf(2) / 3)) + 2
    return mp.findroot(f, (lo, hi), solver="anderson")


def devsim_eval(xs, exprs):
    n = len(xs)
    devsim.create_1d_mesh(mesh="m")
    devsim.add_1d_mesh_line(mesh="m", pos=0.0, ps=1.0, tag="a")
    devsim.add_1d_mesh_line(mesh="m", pos=float(n - 1), ps=1.0, tag="b")
    devsim.add_1d_contact(mesh="m", name="a", tag="a", material="metal")
    devsim.add_1d_contact(mesh="m", name="b", tag="b", material="metal")
    devsim.add_1d_region(mesh="m", material="Si", region="r", tag1="a", tag2="b")
    devsim.finalize_mesh(mesh="m")
    devsim.create_device(mesh="m", device="d")
    devsim.node_solution(device="d", region="r", name="xv")
    devsim.set_node_values(device="d", region="r", name="xv", values=list(xs))
    out = []
    for i, e in enumerate(exprs):
        devsim.node_model(device="d", region="r", name=f"m{i}", equation=e)
        out.append(devsim.get_node_model_values(device="d", region="r", name=f"m{i}"))
    return out


print(
    "devsim",
    version("devsim"),
    "|",
    platform.platform(),
    "| python",
    platform.python_version(),
)
inv, rt = devsim_eval(XS, ["InvFermi(xv)", "Fermi(InvFermi(xv))"])
print(
    f"{'x':>10} {'DEVSIM InvFermi':>16} {'exact eta':>12} {'diff':>10} {'diff[mV]':>9} {'Fermi(InvFermi(x))/x':>21}"
)
for x, d, r in zip(XS, inv, rt):
    ex = float(exact_inv_fermi(x))
    print(
        f"{x:10.5g} {d:16.6f} {ex:12.6f} {d - ex:10.5f} {1e3 * KT_300K * (d - ex):9.2f} {r / x:21.12f}"
    )
