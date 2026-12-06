#!/usr/bin/env python3
"""Check that the installed course environment exposes a usable notebook kernel.

Run it *inside* the student environment, which is where it can see what a
student's VS Code will see::

    pixi run --manifest-path student-folder/pixi.toml python scripts/check_env_kernel.py

The course registers a kernel named ``instructing-machines`` so that a student
can recognise it in VS Code's picker among all the other Pythons on their
machine, and so that a notebook can name it and have VS Code suggest it. The
``kernel`` task in ``student-folder/pixi.toml`` writes it, ``pixi run check``
runs that task on day one, and ``--sys-prefix`` keeps the kernelspec inside
``.pixi`` so nothing lands outside the course folder. Everything downstream
depends on that file existing and pointing somewhere real.

Three things can go wrong, and all three have:

- The registration never ran, or ran and wrote nothing, which is a
  per-platform failure and the reason this runs on all four in CI rather than
  on the machine that happened to build the zip.
- The kernelspec resolves to a Python outside the environment, which means a
  student would be running the book on some other interpreter with none of the
  widgets.
- The folder was moved after ``pixi install``. A pixi environment is not
  relocatable: the kernelspec stores an absolute path, so moving the folder
  leaves a kernel that VS Code still lists and that dies the moment it starts.

The uv course folder registers no kernel of its own: notebooks run on
ipykernel's ``python3`` kernelspec inside the folder's ``.venv``. Check that
one with::

    uv run --directory student-folder-uv python scripts/check_env_kernel.py --kernel python3

Its ``argv`` starts with a bare ``python``, which jupyter replaces with its own
interpreter at launch, so the interpreter checked is this one. In a uv venv
that is a symlink into uv's store of Pythons, so "inside this environment" is
judged by the folder the link sits in, not by where it points.

Exit status is 0 when the kernel is present, inside this environment, and
runnable, and 1 with an explanation otherwise.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import sysconfig
from pathlib import Path

# The kernel the course registers for itself, via the `kernel` task in
# student-folder/pixi.toml. The book's notebooks name it in their metadata
# too (see scripts/check_notebook_kernels.py), so all three have to agree.
KERNEL_NAME = "instructing-machines"


def fail(message: str, *details: str) -> int:
    print(f"FAILED: {message}", file=sys.stderr)
    for line in details:
        print(f"        {line}", file=sys.stderr)
    return 1


# What jupyter_client replaces with its own interpreter when a kernelspec's
# argv starts with it (KernelManager.format_kernel_cmd).
BARE_PYTHONS = {"python", f"python{sys.version_info[0]}",
                f"python{sys.version_info[0]}.{sys.version_info[1]}"}


def inside(path: Path, prefix: Path) -> bool:
    """Whether an interpreter belongs to the environment at prefix.

    Judged by the folder it sits in, resolved, rather than by the file itself
    resolved: a venv's python is a symlink to the base interpreter, and
    following it would always land outside the venv.
    """
    return path.parent.resolve().is_relative_to(prefix)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--kernel", default=KERNEL_NAME,
                        help=f"the kernelspec to check (default {KERNEL_NAME!r}, "
                             "the pixi course's; the uv course's is 'python3')")
    args = parser.parse_args()
    kernel = args.kernel
    uv = kernel != KERNEL_NAME

    prefix = Path(sys.prefix).resolve()
    print(f"environment: {prefix}")
    print(f"python:      {sys.version.split()[0]}")

    try:
        from jupyter_client.kernelspec import KernelSpecManager
    except ImportError as error:
        return fail("jupyter_client is not importable in this environment", str(error))

    specs = KernelSpecManager().get_all_specs()
    if kernel not in specs:
        how = (["ipykernel installs it; rebuild the environment with `uv sync`"]
               if uv else
               ["register it by running, in the course folder:",
                "    pixi run kernel        (or `pixi run check`, which does it too)"])
        return fail(
            f"the environment exposes no kernelspec named {kernel!r}",
            f"it has: {', '.join(sorted(specs)) or '(nothing)'}",
            *how,
            "it should land in",
            f"{prefix / 'share' / 'jupyter' / 'kernels' / kernel}",
        )

    spec = specs[kernel]["spec"]
    resource_dir = Path(specs[kernel]["resource_dir"]).resolve()
    interpreter = Path(spec["argv"][0])
    if spec["argv"][0] in BARE_PYTHONS:
        interpreter = Path(sys.executable)
    print(f"kernelspec:  {resource_dir}")
    print(f"argv[0]:     {interpreter}")

    # A kernelspec found through some *other* interpreter's data directory is
    # not this environment's, and would start the book on the wrong Python.
    if not resource_dir.is_relative_to(prefix):
        return fail(
            "the kernelspec found is not this environment's",
            f"it lives in {resource_dir}, outside {prefix}",
            "a student would be running the notebooks on a different Python,",
            "with none of the course widgets installed",
        )

    # The symptom of a folder moved after `pixi install`: VS Code still lists
    # the kernel, and it dies on start.
    if not interpreter.exists():
        again = (["a venv is not relocatable: if this folder was moved or renamed,",
                  "delete .venv and run `uv sync` again"] if uv else
                 ["a pixi environment is not relocatable — if this folder was moved",
                  "or renamed after `pixi install`, run `pixi install` again"])
        return fail(
            "the kernelspec points at an interpreter that does not exist",
            f"{interpreter}",
            *again,
        )

    # Same trap, one step subtler: the path exists but belongs to a different
    # environment that happens to sit where this one used to.
    if not inside(interpreter, prefix):
        return fail(
            "the kernelspec points outside this environment",
            f"{interpreter.parent.resolve()} is not under {prefix}",
        )

    # Everything above is a file on disk saying the kernel should work. This is
    # the only step that finds out whether it does.
    probe = subprocess.run(
        [str(interpreter), "-c",
         "import ipykernel_launcher, ipywidgets, anywidget; print('ok')"],
        capture_output=True, text=True, timeout=120,
    )
    if probe.returncode != 0:
        return fail(
            "the kernel's interpreter cannot start a kernel",
            *(probe.stderr.strip().splitlines()[-6:] or ["(no output)"]),
        )

    print(f"platform:    {sysconfig.get_platform()}")
    print(f"\nOK: {kernel!r} is registered in this environment and starts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
