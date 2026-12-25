#!/usr/bin/env python

# ARGUMENTS
# testexe with full path
# goldenresults directory with full path
# name of the test output file to create and to compare with the goldenresults

import argparse
import math
import os
import re
import subprocess

# Match standalone numeric tokens (including integer-printed zero like "0" when
# paired with a small float, while keeping alphanumeric identifiers like Region1
# or 2d intact). Integer-vs-integer pairs still require an exact match.
_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_.])[+-]?"
    r"(?:(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?)"
    r"(?![A-Za-z0-9_.])"
)
_BINARY_START_RE = re.compile(r"<DataArray\b[^>]*format\s*=\s*[\"']binary[\"']", re.I)
_BINARY_END_RE = re.compile(r"</DataArray\s*>", re.I)


def _is_float_token(token):
    return "." in token or "e" in token or "E" in token


def lines_match(line1, line2, rtol=2e-5, atol=1e-15):
    """Compare two lines, allowing small floating-point differences."""
    if line1 == line2:
        return True
    if rtol == 0.0 and atol == 0.0:
        return False
    if _NUM_RE.split(line1) != _NUM_RE.split(line2):
        return False
    nums1 = _NUM_RE.findall(line1)
    nums2 = _NUM_RE.findall(line2)
    if len(nums1) != len(nums2):
        return False
    for s1, s2 in zip(nums1, nums2):
        if s1 == s2:
            continue
        if not (_is_float_token(s1) or _is_float_token(s2)):
            return False
        v1 = float(s1)
        v2 = float(s2)
        if not (
            math.isfinite(v1)
            and math.isfinite(v2)
            and math.isclose(v1, v2, rel_tol=rtol, abs_tol=atol)
        ):
            return False
    return True


def compare_files(output_file, compare_file, rtol=2e-5, atol=1e-15):
    """Compare an output file against a golden file line by line."""
    in_binary = False
    with open(output_file) as f1:
        with open(compare_file) as f2:
            lineno = 0
            while True:
                lineno += 1
                a1 = next(f1, "SENTINELlkj")
                a2 = next(f2, "SENTINELlkj")
                if a1 == "SENTINELlkj" and a2 == "SENTINELlkj":
                    break
                if a1 == "SENTINELlkj" or a2 == "SENTINELlkj":
                    raise RuntimeError(
                        "%s differs from %s at line %d"
                        % (output_file, compare_file, lineno)
                    )
                if in_binary:
                    if a1 != a2:
                        raise RuntimeError(
                            "%s differs from %s at line %d"
                            % (output_file, compare_file, lineno)
                        )
                    if _BINARY_END_RE.search(a1) or _BINARY_END_RE.search(a2):
                        in_binary = False
                    continue
                if not lines_match(a1, a2, rtol=rtol, atol=atol):
                    raise RuntimeError(
                        "%s differs from %s at line %d"
                        % (output_file, compare_file, lineno)
                    )
                if _BINARY_START_RE.search(a1) and not _BINARY_END_RE.search(a1):
                    in_binary = True


def main(argv=None):
    parser = argparse.ArgumentParser()

    parser.add_argument("--testexe", help="binary to test", required=False)
    parser.add_argument("--goldendir", help="golden results directory", required=True)
    parser.add_argument(
        "--working", help="working directory", required=False, default=""
    )
    parser.add_argument(
        "--output", help="output filename to compare with goldenresult", required=True
    )
    parser.add_argument(
        "--args", help="list of input arguments", nargs="+", required=False
    )
    parser.add_argument(
        "--rtol",
        type=float,
        default=2e-5,
        help="relative tolerance for floating-point values (default: 2e-5)",
    )
    parser.add_argument(
        "--atol",
        type=float,
        default=1e-15,
        help="absolute tolerance for floating-point values (default: 1e-15)",
    )
    args = parser.parse_args(argv)

    if (
        not math.isfinite(args.rtol)
        or args.rtol < 0
        or not math.isfinite(args.atol)
        or args.atol < 0
    ):
        raise ValueError("rtol and atol must be finite and non-negative")

    if args.working:
        output_file = os.path.abspath(os.path.join(args.working, args.output))
        compare_file = os.path.abspath(os.path.join(args.goldendir, args.output))
    else:
        _, tail = os.path.split(args.output)
        output_file = os.path.abspath(args.output)
        compare_file = os.path.abspath(
            os.path.join(args.goldendir, tail or args.output)
        )

    if output_file == compare_file:
        raise RuntimeError(
            "output and golden file cannot be the same file " + output_file
        )

    if args.working:
        os.chdir(args.working)
    if args.testexe:
        arguments = [
            args.testexe,
        ]
        if args.args:
            arguments.extend(args.args)
        with open(output_file, "w") as ofile:
            process = subprocess.run(arguments, stdout=ofile, stderr=subprocess.STDOUT)
            if process.returncode != 0:
                raise RuntimeError(
                    "%s returned error code %d" % (args.testexe, process.returncode)
                )

    compare_files(output_file, compare_file, rtol=args.rtol, atol=args.atol)


if __name__ == "__main__":
    main()
