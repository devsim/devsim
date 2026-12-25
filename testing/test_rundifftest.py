# SPDX-License-Identifier: Apache-2.0

import pathlib
import subprocess
import sys

import pytest

RUNDIFTEST = pathlib.Path(__file__).resolve().parent / "rundifftest.py"


def _run_diff(tmp_path, actual_text, golden_text, extra_args=()):
    work_dir = tmp_path / "work"
    gold_dir = tmp_path / "golden"
    work_dir.mkdir(exist_ok=True)
    gold_dir.mkdir(exist_ok=True)
    (work_dir / "case.out").write_text(actual_text, encoding="utf-8")
    (gold_dir / "case.out").write_text(golden_text, encoding="utf-8")
    return subprocess.run(
        [
            sys.executable,
            str(RUNDIFTEST),
            "--goldendir",
            str(gold_dir),
            "--working",
            str(work_dir),
            "--output",
            "case.out",
            *extra_args,
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_allows_small_floating_point_differences(tmp_path):
    golden = (
        "Iteration: 1\n"
        '  Device: "MyDevice"\tRelError: 8.89779e-16\tAbsError: 3.19466e-16\n'
        '  Device: "MyDevice"\tRelError: 1.00000e-05\tAbsError: 1.00000e-06\n'
        "5.108220000000004e-13\n"
        "-0.0\n"
        "0 5e-16\n"
        "Region1 1.234567890123e+05\n"
    )
    actual = (
        "Iteration: 1\n"
        '  Device: "MyDevice"\tRelError: 8.89780e-16\tAbsError: 3.19467e-16\n'
        '  Device: "MyDevice"\tRelError: 1.00001e-05\tAbsError: 1.00001e-06\n'
        "5.10822e-13\n"
        "0.0\n"
        "0.0 0\n"
        "Region1 1.234567890124e+05\n"
    )
    res = _run_diff(tmp_path, actual, golden)
    assert res.returncode == 0, res.stderr


@pytest.mark.parametrize(
    ("actual", "golden"),
    [
        ("1.00000e-05\n", "2.00000e-05\n"),
        (
            "contact: contact1 charge: 0.00000e+00\n",
            "contact: contact1 charge: 3.45150e-13\n",
        ),
        (
            "contact: contact1 charge: -3.45150e-13\n",
            "contact: contact1 charge: 3.45150e-13\n",
        ),
        ("Iteration: 1\n", "Iteration: 2\n"),
        ("Region1 1.0\n", "Region2 1.0\n"),
        ("1.0\n", "1.0\n2.0\n"),
        ("nan\n", "0.0\n"),
        (
            '<DataArray type="Float64" format="binary">\nAA/1e2/BB\n</DataArray>\n',
            '<DataArray type="Float64" format="binary">\nAA/1E2/BB\n</DataArray>\n',
        ),
    ],
)
def test_rejects_non_trivial_differences(tmp_path, actual, golden):
    res = _run_diff(tmp_path, actual, golden)
    assert res.returncode != 0
    assert "differs from" in (res.stderr + res.stdout)


@pytest.mark.parametrize("bad_flag", ["--rtol", "--atol"])
@pytest.mark.parametrize("bad_val", ["inf", "-1", "nan"])
def test_rejects_invalid_tolerances(tmp_path, bad_flag, bad_val):
    res = _run_diff(tmp_path, "1.0\n", "1.0\n", extra_args=(bad_flag, bad_val))
    assert res.returncode != 0


def test_strict_zero_tolerance_rejects_tiny_diff(tmp_path):
    res = _run_diff(
        tmp_path,
        "1.000000000001\n",
        "1.000000000000\n",
        extra_args=("--rtol", "0", "--atol", "0"),
    )
    assert res.returncode != 0


def test_bare_output_without_working_dir(tmp_path):
    gold_dir = tmp_path / "golden"
    gold_dir.mkdir()
    (tmp_path / "bare.out").write_text("1.0\n", encoding="utf-8")
    (gold_dir / "bare.out").write_text("1.0\n", encoding="utf-8")
    res = subprocess.run(
        [
            sys.executable,
            str(RUNDIFTEST),
            "--goldendir",
            str(gold_dir),
            "--output",
            "bare.out",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr


def test_testexe_subprocess_mode(tmp_path):
    work_dir = tmp_path / "work"
    gold_dir = tmp_path / "golden"
    work_dir.mkdir()
    gold_dir.mkdir()
    script = work_dir / "emit.py"
    script.write_text('print("5.108220000000004e-13")\n', encoding="utf-8")
    (gold_dir / "emit.out").write_text("5.10822e-13\n", encoding="utf-8")
    res = subprocess.run(
        [
            sys.executable,
            str(RUNDIFTEST),
            "--testexe",
            sys.executable,
            "--args",
            "emit.py",
            "--goldendir",
            str(gold_dir),
            "--working",
            str(work_dir),
            "--output",
            "emit.out",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
