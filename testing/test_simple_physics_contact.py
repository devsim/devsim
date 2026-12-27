# SPDX-License-Identifier: Apache-2.0

import math
import pathlib
import runpy
import sys

import devsim
from devsim.python_packages import simple_physics
from devsim.python_packages.model_create import CreateNodeModel, CreateSolution


def _equilibrium_carriers(net_doping, ni):
    maj = 0.5 * (abs(net_doping) + math.hypot(net_doping, 2.0 * ni))
    minor = (ni * ni) / maj
    if net_doping > 0.0:
        return maj, minor, maj, 1.0
    if net_doping < 0.0:
        return minor, maj, maj, -1.0
    return ni, ni, ni, -1.0


def _eval_contact_models(
    net_doping, ni, bias=0.0, extended=False, include_diode_offset=True
):
    devsim.reset_devsim()
    if extended:
        devsim.set_parameter(name="extended_solver", value=True)
        devsim.set_parameter(name="extended_model", value=True)
        devsim.set_parameter(name="extended_equation", value=True)

    devsim.create_1d_mesh(mesh="m")
    devsim.add_1d_mesh_line(mesh="m", pos=0.0, ps=1.0, tag="left")
    devsim.add_1d_mesh_line(mesh="m", pos=1.0, ps=1.0, tag="right")
    devsim.add_1d_contact(mesh="m", name="left", tag="left", material="metal")
    devsim.add_1d_contact(mesh="m", name="right", tag="right", material="metal")
    devsim.add_1d_region(mesh="m", material="Si", region="r", tag1="left", tag2="right")
    devsim.finalize_mesh(mesh="m")
    devsim.create_device(mesh="m", device="d")

    simple_physics.SetSiliconParameters("d", "r", 300.0)
    devsim.set_parameter(device="d", region="r", name="n_i", value=ni)
    vt = devsim.get_parameter(device="d", region="r", name="V_t")
    _, _, maj_expected, sign = _equilibrium_carriers(net_doping, ni)
    eq_potential = bias + sign * vt * math.log(maj_expected / ni)

    devsim.node_model(
        device="d", region="r", name="NetDoping", equation=repr(net_doping)
    )
    devsim.node_model(
        device="d", region="r", name="Potential", equation=repr(eq_potential)
    )
    devsim.node_model(device="d", region="r", name="Electrons", equation="0.0")
    devsim.node_model(device="d", region="r", name="Holes", equation="0.0")
    devsim.set_parameter(
        device="d", name=simple_physics.GetContactBiasName("left"), value=bias
    )
    devsim.set_parameter(
        device="d", name=simple_physics.GetContactBiasName("right"), value=bias
    )

    simple_physics.CreateSiliconPotentialOnlyContact("d", "r", "left")
    pot_res = devsim.get_node_model_values(
        device="d", region="r", name="leftnodemodel"
    )[0]

    result = {"pot_res": pot_res, "vt": vt, "eq_potential": eq_potential}
    if include_diode_offset:
        devsim.node_model(
            device="d",
            region="r",
            name="celec_val",
            equation=simple_physics.celec_model,
        )
        devsim.node_model(
            device="d",
            region="r",
            name="chole_val",
            equation=simple_physics.chole_model,
        )
        diode_eq = "ifelse(NetDoping > 0, -V_t*log({0}/n_i), V_t*log({1}/n_i))".format(
            simple_physics.celec_model, simple_physics.chole_model
        )
        devsim.node_model(
            device="d", region="r", name="diode_offset", equation=diode_eq
        )
        simple_physics.CreateSiliconDriftDiffusionAtContact("d", "r", "left")
        result["ce"] = devsim.get_node_model_values(
            device="d", region="r", name="celec_val"
        )[0]
        result["ch"] = devsim.get_node_model_values(
            device="d", region="r", name="chole_val"
        )[0]
        result["doff"] = devsim.get_node_model_values(
            device="d", region="r", name="diode_offset"
        )[0]
        result["n_eq"] = -devsim.get_node_model_values(
            device="d", region="r", name="leftnodeelectrons"
        )[0]
        result["p_eq"] = -devsim.get_node_model_values(
            device="d", region="r", name="leftnodeholes"
        )[0]
    return result


def test_contact_equilibrium_no_offset_or_cancellation():
    ni = 1e10
    for net_doping in (-1e20, -1e19, -1e17, -1e15, 0.0, 1e15, 1e17, 1e19, 1e20):
        n_exp, p_exp, maj_exp, sign = _equilibrium_carriers(net_doping, ni)
        res = _eval_contact_models(net_doping, ni, bias=0.0, extended=False)
        expected_doff = -sign * res["vt"] * math.log(maj_exp / ni)

        assert math.isclose(res["ce"], n_exp, rel_tol=1e-12, abs_tol=0.0), (
            f"celec_model mismatch at NetDoping={net_doping}, n_i={ni}: "
            f"got {res['ce']!r}, expected {n_exp!r}"
        )
        assert math.isclose(res["ch"], p_exp, rel_tol=1e-12, abs_tol=0.0), (
            f"chole_model mismatch at NetDoping={net_doping}, n_i={ni}: "
            f"got {res['ch']!r}, expected {p_exp!r}"
        )
        assert max(res["ce"], res["ch"]) >= ni
        assert math.isclose(res["ce"] * res["ch"], ni * ni, rel_tol=1e-12, abs_tol=0.0)
        assert math.isclose(res["n_eq"], n_exp, rel_tol=1e-12, abs_tol=0.0)
        assert math.isclose(res["p_eq"], p_exp, rel_tol=1e-12, abs_tol=0.0)
        assert math.isclose(
            res["n_eq"] * res["p_eq"], ni * ni, rel_tol=1e-12, abs_tol=0.0
        )
        assert abs(res["pot_res"]) <= 1e-14
        assert math.isclose(res["doff"], expected_doff, rel_tol=1e-12, abs_tol=1e-14)

    assert "1e-10" not in simple_physics.celec_model
    assert "1e-10" not in simple_physics.chole_model


def test_contact_equilibrium_extended_precision():
    import pytest

    if not devsim.get_parameter(name="info")["extended_precision"]:
        pytest.skip("DEVSIM build does not enable extended precision")

    ext_zero = _eval_contact_models(0.0, 1e10, bias=0.0, extended=True)
    assert abs(ext_zero["doff"]) <= 1e-24, (
        f"extended-precision bias offset at NetDoping=0, n_i=1e10: "
        f"got {ext_zero['doff']!r}"
    )
    assert abs(ext_zero["pot_res"]) <= 1e-24

    ni_small = 1e-10
    for net_doping in (-1e19, -1e-10, 0.0, 1e-10, 1e19):
        n_exp, p_exp, maj_exp, sign = _equilibrium_carriers(net_doping, ni_small)
        res = _eval_contact_models(net_doping, ni_small, bias=0.0, extended=True)
        expected_doff = -sign * res["vt"] * math.log(maj_exp / ni_small)

        assert math.isclose(res["ce"], n_exp, rel_tol=1e-12, abs_tol=0.0)
        assert math.isclose(res["ch"], p_exp, rel_tol=1e-12, abs_tol=0.0)
        assert math.isclose(
            res["ce"] * res["ch"], ni_small * ni_small, rel_tol=1e-12, abs_tol=0.0
        )
        assert math.isclose(res["n_eq"], n_exp, rel_tol=1e-12, abs_tol=0.0)
        assert math.isclose(res["p_eq"], p_exp, rel_tol=1e-12, abs_tol=0.0)
        assert math.isclose(
            res["n_eq"] * res["p_eq"],
            ni_small * ni_small,
            rel_tol=1e-12,
            abs_tol=0.0,
        )
        assert abs(res["pot_res"]) <= 1e-14
        assert math.isclose(res["doff"], expected_doff, rel_tol=1e-12, abs_tol=1e-24)


def test_contact_potential_cryogenic_small_ni():
    for net_doping in (-1e19, 1e19):
        for bias in (0.0, 0.25):
            res = _eval_contact_models(
                net_doping,
                ni=1e-160,
                bias=bias,
                extended=False,
                include_diode_offset=False,
            )
            assert math.isfinite(res["pot_res"])
            assert abs(res["pot_res"]) <= 1e-12


def _solve_pn_diode(is_circuit):
    devsim.reset_devsim()
    device = "MyDevice"
    region = "MyRegion"

    devsim.create_1d_mesh(mesh="dog")
    devsim.add_1d_mesh_line(mesh="dog", pos=0.0, ps=1e-6, tag="top")
    devsim.add_1d_mesh_line(mesh="dog", pos=0.5e-5, ps=1e-7, tag="mid")
    devsim.add_1d_mesh_line(mesh="dog", pos=1e-5, ps=1e-6, tag="bot")
    devsim.add_1d_contact(mesh="dog", name="top", tag="top", material="metal")
    devsim.add_1d_contact(mesh="dog", name="bot", tag="bot", material="metal")
    devsim.add_1d_region(
        mesh="dog", material="Si", region=region, tag1="top", tag2="bot"
    )
    devsim.finalize_mesh(mesh="dog")
    devsim.create_device(mesh="dog", device=device)

    simple_physics.SetSiliconParameters(device, region, 300.0)
    CreateSolution(device, region, "Potential")
    CreateNodeModel(device, region, "Acceptors", "1.0e17*step(0.5e-5-x)")
    CreateNodeModel(device, region, "Donors", "1.0e18*step(x-0.5e-5)")
    CreateNodeModel(device, region, "NetDoping", "Donors-Acceptors")
    simple_physics.CreateSiliconPotentialOnly(device, region)

    contacts = devsim.get_contact_list(device=device)
    if is_circuit:
        for c in contacts:
            devsim.circuit_element(
                name="V_{0}".format(c),
                n1=simple_physics.GetContactBiasName(c),
                n2=0,
                value=0.0,
            )
            simple_physics.CreateSiliconPotentialOnlyContact(
                device, region, c, is_circuit=True
            )
    else:
        for c in contacts:
            devsim.set_parameter(
                device=device, name=simple_physics.GetContactBiasName(c), value=0.0
            )
            simple_physics.CreateSiliconPotentialOnlyContact(
                device, region, c, is_circuit=False
            )

    devsim.solve(
        type="dc", absolute_error=1.0, relative_error=1e-14, maximum_iterations=30
    )

    CreateSolution(device, region, "Electrons")
    CreateSolution(device, region, "Holes")
    devsim.set_node_values(
        device=device, region=region, name="Electrons", init_from="IntrinsicElectrons"
    )
    devsim.set_node_values(
        device=device, region=region, name="Holes", init_from="IntrinsicHoles"
    )
    simple_physics.CreateSiliconDriftDiffusion(device, region)
    for c in contacts:
        simple_physics.CreateSiliconDriftDiffusionAtContact(
            device, region, c, is_circuit=is_circuit
        )

    devsim.solve(
        type="dc", absolute_error=1e10, relative_error=1e-12, maximum_iterations=30
    )
    if is_circuit:
        devsim.circuit_alter(name="V_top", value=0.5)
    else:
        devsim.set_parameter(
            device=device, name=simple_physics.GetContactBiasName("top"), value=0.5
        )
    devsim.solve(
        type="dc", absolute_error=1e10, relative_error=1e-12, maximum_iterations=30
    )

    currents = {}
    for c in ("top", "bot"):
        je = devsim.get_contact_current(
            device=device, contact=c, equation=simple_physics.ece_name
        )
        jh = devsim.get_contact_current(
            device=device, contact=c, equation=simple_physics.hce_name
        )
        currents[c] = je + jh
    return currents


def test_contact_drift_diffusion_circuit_and_noncircuit():
    noncircuit = _solve_pn_diode(is_circuit=False)
    circuit = _solve_pn_diode(is_circuit=True)

    # Continuity equations use absolute_error=1e10 (q * 1e10 ~= 1.6e-9 A/cm^2)
    # and relative_error=1e-12; leave headroom for cross-platform BLAS diffs.
    assert math.isclose(
        noncircuit["top"], -noncircuit["bot"], rel_tol=1e-6, abs_tol=1e-8
    )
    assert math.isclose(circuit["top"], -circuit["bot"], rel_tol=1e-6, abs_tol=1e-8)
    assert math.isclose(noncircuit["top"], circuit["top"], rel_tol=1e-10)


def test_ptest2_and_mos2d_run_cleanly(tmp_path, monkeypatch):
    testing_dir = pathlib.Path(__file__).resolve().parent
    monkeypatch.chdir(tmp_path)

    devsim.reset_devsim()
    runpy.run_path(str(testing_dir / "ptest2.py"), run_name="__main__")
    top_i = devsim.get_contact_current(
        device="MyDevice", contact="top", equation=simple_physics.ece_name
    ) + devsim.get_contact_current(
        device="MyDevice", contact="top", equation=simple_physics.hce_name
    )
    bot_i = devsim.get_contact_current(
        device="MyDevice", contact="bot", equation=simple_physics.ece_name
    ) + devsim.get_contact_current(
        device="MyDevice", contact="bot", equation=simple_physics.hce_name
    )
    assert math.isfinite(top_i) and top_i > 0.0
    assert math.isclose(top_i, -bot_i, rel_tol=1e-9)

    devsim.reset_devsim()
    added_path = False
    if str(testing_dir) not in sys.path:
        sys.path.insert(0, str(testing_dir))
        added_path = True
    prev_mos_create = sys.modules.pop("mos_2d_create", None)
    try:
        runpy.run_path(str(testing_dir / "mos_2d.py"), run_name="__main__")
    finally:
        sys.modules.pop("mos_2d_create", None)
        if prev_mos_create is not None:
            sys.modules["mos_2d_create"] = prev_mos_create
        if added_path:
            sys.path.remove(str(testing_dir))

    for c in ("body", "drain", "gate", "source"):
        je = devsim.get_contact_current(
            device="mymos", contact=c, equation=simple_physics.ece_name
        )
        jh = devsim.get_contact_current(
            device="mymos", contact=c, equation=simple_physics.hce_name
        )
        assert math.isfinite(je + jh)
        assert abs(je + jh) < 1e-9
    assert (tmp_path / "mos_2d_dd.msh").is_file()
    assert (tmp_path / "mos_2d_params.py").is_file()
