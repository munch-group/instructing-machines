#!/usr/bin/env python3
"""Swap the course from pixi to uv: the scripted commit for swap day.

Until the swap, the uv course folder lives beside the pixi one (revision 6 of
docs/planning/uv-migration-plan.md): student-folder-uv/, published under uv/,
read by nothing a current student has. This script makes the uv one the
course's, in one go, so that none of it has to be carried as a diff against
chapters that change every week:

- student-folder-uv/ becomes student-folder/, and the pixi template goes;
- getting_set_up_uv.qmd becomes getting_set_up.qmd;
- `pixi run get X` becomes `im get X` in the project chapters, and the pixi
  steps in hello-world.qmd, intro/notebooks.ipynb and the week-1 slides become
  the uv ones; the flashcards' environment section is replaced;
- the build publishes the uv folder by default, and post-render puts the frozen
  pixi files (the `pixi-final` release) back at their old paths;
- quarto-publish.yml builds the book with uv, and the pixi env-check
  workflow goes;
- the kernelspec rule flips to `absent` and every published notebook loses its
  kernelspec.

Every edit is anchored on text that must occur exactly once. When a file has
changed since this was written, the dry run says which anchor is missing,
rather than the swap half happening.

Run, from the repository root:

    python3 scripts/uv_swap.py                    # dry run: preconditions and anchors
    uv run --project student-folder-uv python scripts/uv_swap.py --rehearse
    python3 scripts/uv_swap.py --make-pixi-final  # BEFORE the swap: freeze the pixi files
    uv run --project student-folder-uv python scripts/uv_swap.py --apply

`--apply` needs nbformat (hence `uv run`) and changes files only: review
`git diff --stat` and the pixi mentions it lists at the end, then commit.

`--make-pixi-final` builds the pixi folder as the site publishes it today and
attaches it to a `pixi-final` release of this repository with `gh`. Run it once,
on swap day, before `--apply`, while student-folder/ is still the pixi one.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PREPARED = Path("scripts") / "uv-swap"        # relative to the repository root
RELEASE = "pixi-final"


# --- the edits ---------------------------------------------------------------- #

class Edit:
    """Replace `old` with `new` in one file; `old` must occur exactly `count` times."""

    def __init__(self, path: str, old: str, new: str, count: int = 1):
        self.path, self.old, self.new, self.count = path, old, new, count

    def problem(self, root: Path) -> str | None:
        file = root / self.path
        if not file.is_file():
            return f"{self.path}: missing"
        found = file.read_text(encoding="utf-8").count(self.old)
        if found != self.count:
            first = self.old.strip().splitlines()[0][:70]
            return f"{self.path}: expected {self.count}, found {found}: {first!r}"
        return None

    def apply(self, root: Path) -> None:
        file = root / self.path
        text = file.read_text(encoding="utf-8")
        file.write_text(text.replace(self.old, self.new), encoding="utf-8")


PROJECTS = ["alignment", "assembly", "codonbias", "curration", "folding", "hiv",
            "orf", "plasmid", "seqdist", "translation"]

EDITS = [
    *[Edit(f"docs/projects/{name}-project.qmd", f"pixi run get {name}project",
           f"im get {name}project") for name in PROJECTS],

    Edit("docs/python/hello-world.qmd",
         "1. Open the terminal and navigate to the folder (directory) where you saved "
         "`hello.py`. Use the `cd` command. If you do not remember how, reread the "
         "previous chapter.\n"
         "2. Type `pixi shell` to activate your pixi environment. You can tell your "
         "environment is active if it shows `(instructing-machines)` in the prompt.\n",
         "1. Open the terminal inside VS Code (`Terminal → New Terminal`). It shows "
         "`(instructing-machines)` at the start of the prompt, which tells you the "
         "course environment is active. VS Code only switches it on once a Python "
         "file is open, which is one more reason to make `hello.py` first.\n"
         "2. Navigate to the folder (directory) where you saved `hello.py`. Use the "
         "`cd` command. If you do not remember how, reread the previous chapter.\n"),

    Edit("docs/slides/index.qmd", "## Pixi/Python installation", "## uv/Python installation"),
    Edit("docs/slides/index.qmd", "- Pixi\n- Python\n", "- uv\n- Python\n"),
    Edit("docs/slides/index.qmd", "  - Pixi environment\n", "  - The course environment (`.venv`)\n"),
    Edit("docs/slides/week1_mon.qmd", "## Pixi/Python installation", "## uv/Python installation"),
    Edit("docs/slides/week1_mon.qmd", "- Pixi\n- Python\n", "- uv\n- Python\n"),
    Edit("docs/slides/week1_mon.qmd", "  - Pixi environment\n", "  - The course environment (`.venv`)\n"),
    Edit("docs/slides/all_slides.qmd", "## Pixi/Python installation", "## uv/Python installation"),

    Edit("docs/_quarto.yml",
         "    # CLAUDE: verify the Windows install path end to end on a clean Windows\n"
         "    #   machine — install pixi from the .msi, unpack the course folder, open\n"
         "    #   VS Code, run a widget. The .msi route is the documented one and nobody\n"
         "    #   has confirmed the full sequence.\n",
         "    # CLAUDE: verify the Windows install path end to end on a clean Windows\n"
         "    #   machine — install uv, unpack the course folder, uv sync, open VS\n"
         "    #   Code, run widget-check.ipynb — following getting_set_up.qmd.\n"),

    Edit("docs/_quarto-default.yml",
         "    - python3 ../scripts/build_student_folder.py\n"
         "    # The next cohort's uv course folder, published under uv/ beside the pixi\n"
         "    # one and read by nothing a current student has. --soft: a problem in it\n"
         "    # is reported and never stops the render that publishes the pixi folder.\n"
         "    - python3 ../scripts/build_student_folder.py --env uv --soft\n",
         "    - python3 ../scripts/build_student_folder.py\n"
         "    # The frozen pixi course folder, at its old paths, for pixi-era folders.\n"
         "    - python3 ../scripts/restore_pixi_final.py\n"),

    # The build: the uv folder is now student-folder/, it publishes the chapter
    # notebooks too, and it is the default. The pixi entry goes, since its
    # template is gone and a build of it would now write uv files at the old
    # paths.
    Edit("scripts/build_student_folder.py",
         '        "uv", REPO / "student-folder-uv", "uv", ["pyproject.toml", "uv.lock"],\n'
         '        "projects", False,\n'
         '        "uv lock --directory student-folder-uv",\n',
         '        "uv", REPO / "student-folder", "uv", ["pyproject.toml", "uv.lock"],\n'
         '        "projects", True,\n'
         '        "uv lock --directory student-folder",\n'),
    Edit("scripts/build_student_folder.py",
         '    "pixi": Env(\n'
         '        "pixi", TEMPLATE, "", PUBLISH_LOOSE, PROJECT_DIR, True,\n'
         '        "pixi lock --manifest-path student-folder/pixi.toml",\n'
         '        required=[], forbidden=[],\n'
         '    ),\n', ''),
    Edit("scripts/build_student_folder.py", 'env: Env = ENVS["pixi"]', 'env: Env = ENVS["uv"]', count=2),
    Edit("scripts/build_student_folder.py",
         '        default="pixi",\n        help="which course folder to build',
         '        default="uv",\n        help="which course folder to build'),

    Edit("scripts/check_notebook_kernels.py",
         'DEFAULT_KERNELSPEC_MODE = "named"', 'DEFAULT_KERNELSPEC_MODE = "absent"'),

    Edit("scripts/vscode_kernel_smoketest.sh", "\nUV_MODE=0\n", "\nUV_MODE=1\n"),

    Edit(".github/workflows/student-env-check-uv.yml",
         '      - "student-folder-uv/**"', '      - "student-folder/**"'),
    Edit(".github/workflows/student-env-check-uv.yml",
         "# It publishes nothing. The pixi workflow, student-env-check.yml, goes on\n"
         "# testing the folder students use today until the swap retires it.\n",
         "# It publishes nothing.\n"),
    Edit("scripts/build_student_folder.py",
         "That is the pixi course folder, which students use today. With `--env uv` it\n"
         "builds the uv course folder for the next cohort instead, from\n"
         "student-folder-uv/, under a uv/ folder of its own, so that nothing an existing\n"
         "pixi folder or a 0.1.x `im` reads is touched:\n",
         "That was the pixi course folder, until the swap to uv. Now the build is the uv\n"
         "course folder, from student-folder/, under a uv/ folder of its own, and the\n"
         "frozen pixi files are put back at the paths above by restore_pixi_final.py, for\n"
         "folders from before the swap:\n"),
    Edit("scripts/build_student_folder.py",
         "The chapter notebooks are the same for both and are published once, by the\n"
         "pixi build, at notebooks/, which is where im-course-tools 0.2 also reads them.\n"
         "`--soft` reports a failed uv build without failing, which is how post-render\n"
         "runs it: until the swap, the uv folder is a preview, and a problem in it must\n"
         "never stop the pixi site from being published.\n",
         "The chapter notebooks are published at notebooks/, where every `im` reads them.\n"
         "`--soft` reports a failed build without failing the render.\n"),

]

NOTEBOOK = "docs/intro/notebooks.ipynb"
NOTEBOOK_EDITS = [
    ("(activate the pixi environment with pixi shell)",
     "(the terminal inside VS Code, where the course environment is already active)"),
    ("If it says `Select Kernel`, click it. In the dropdown it should be the only one "
     "listed under `Jupyter Kernel...`. If there is no `Jupyter Kernel...`, pick the one "
     "recommended under `Python Environments...`. As a last resort, you can type this in "
     "`.pixi/envs/default/bin/python`. Do **not** pick",
     "If it says `Select Kernel`, click it, choose `Python Environments...`, and then the "
     "starred `.venv`. That is the course environment, which `uv sync` built inside your "
     "course folder. Do **not** pick"),
]

FLASHCARDS = "docs/slides/flashcards.qmd"
FLASHCARDS_FROM = "<!-- Week 1 :: pixi and the course environment"
FLASHCARDS_TO = "<!-- Week 1 :: scripts and hello world"

SETUP_NEW = "docs/python/getting_set_up_uv.qmd"
SETUP_OLD = "docs/python/getting_set_up.qmd"


# --- checks ------------------------------------------------------------------- #

def anchor_problems(root: Path) -> list[str]:
    problems = []
    for edit in EDITS:
        problem = edit.problem(root)
        if problem:
            problems.append(problem)

    notebook = root / NOTEBOOK
    text = "\n".join("".join(cell["source"]) for cell in
                     json.loads(notebook.read_text(encoding="utf-8"))["cells"])
    for old, _ in NOTEBOOK_EDITS:
        if text.count(old) != 1:
            problems.append(f"{NOTEBOOK}: expected 1, found {text.count(old)}: {old[:60]!r}")

    cards = (root / FLASHCARDS).read_text(encoding="utf-8")
    for marker in (FLASHCARDS_FROM, FLASHCARDS_TO):
        if cards.count(marker) != 1:
            problems.append(f"{FLASHCARDS}: marker {marker!r} found {cards.count(marker)} times")
    if cards.find(FLASHCARDS_FROM) > cards.find(FLASHCARDS_TO):
        problems.append(f"{FLASHCARDS}: the markers are in the wrong order")

    for path in [SETUP_NEW, SETUP_OLD, "student-folder/pixi.toml",
                 "student-folder-uv/pyproject.toml",
                 ".github/workflows/student-env-check.yml",
                 "scripts/uv-swap/quarto-publish.yml",
                 "scripts/uv-swap/restore_pixi_final.py",
                 "scripts/uv-swap/flashcards-environment.qmd"]:
        if not (root / path).is_file():
            problems.append(f"{path}: missing")
    return problems


def precondition_problems(root: Path) -> list[str]:
    problems = []

    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                            cwd=root, capture_output=True, text=True).stdout
    if status.strip():
        problems.append("the working tree has uncommitted changes to tracked files")

    manifest = root / "student-folder-uv" / "pyproject.toml"
    if manifest.is_file() and "[tool.uv.sources]" in manifest.read_text(encoding="utf-8"):
        problems.append("student-folder-uv/pyproject.toml still takes im-course-tools from "
                        "outside PyPI ([tool.uv.sources]); remove it once 0.2.0 is on PyPI and run "
                        "`uv lock --refresh-package im-course-tools`")
    lock = root / "student-folder-uv" / "uv.lock"
    if not lock.is_file():
        problems.append("student-folder-uv/uv.lock is missing")
    elif any(mark in lock.read_text(encoding="utf-8")
             for mark in ("im-course-tools?branch", "releases/download/uv-preview")):
        problems.append("student-folder-uv/uv.lock still pins im-course-tools to a "
                        "preview (git or a uv-preview wheel), not PyPI")

    try:
        with urllib.request.urlopen("https://pypi.org/pypi/im-course-tools/json",
                                    timeout=20) as response:
            releases = json.load(response)["releases"]
        finals = [v for v in releases if re.fullmatch(r"\d+\.\d+\.\d+", v)
                  and tuple(map(int, v.split("."))) >= (0, 2, 0)]
        if not finals:
            problems.append("im-course-tools 0.2.0 or later is not on PyPI yet")
    except Exception as error:                      # noqa: BLE001
        problems.append(f"could not ask PyPI about im-course-tools: {error}")

    release = subprocess.run(["gh", "release", "view", RELEASE], cwd=root,
                             capture_output=True, text=True)
    if release.returncode != 0:
        problems.append(f"there is no `{RELEASE}` release yet: run --make-pixi-final first")

    try:
        import nbformat  # noqa: F401
    except ImportError:
        problems.append("nbformat is not importable: run --apply with "
                        "`uv run --project student-folder-uv python scripts/uv_swap.py --apply`")
    return problems


# --- doing it ------------------------------------------------------------------ #

def git(*args: str, root: Path = REPO) -> None:
    subprocess.run(["git", *args], cwd=root, check=True)


def edit_notebook(root: Path) -> None:
    import nbformat
    path = root / NOTEBOOK
    notebook = nbformat.read(path, as_version=4)
    for old, new in NOTEBOOK_EDITS:
        for cell in notebook.cells:
            if old in cell.source:
                cell.source = cell.source.replace(old, new)
                break
    nbformat.write(notebook, path)


def splice_flashcards(root: Path) -> None:
    path = root / FLASHCARDS
    text = path.read_text(encoding="utf-8")
    start, end = text.index(FLASHCARDS_FROM), text.index(FLASHCARDS_TO)
    replacement = (root / PREPARED / "flashcards-environment.qmd").read_text(encoding="utf-8")
    path.write_text(text[:start] + replacement + text[end:], encoding="utf-8")


def strip_kernelspecs(root: Path) -> int:
    """Strip every published notebook's kernelspec, by the now-default `absent` rule."""
    sys.path.insert(0, str(root / "scripts"))
    import os
    os.environ["IM_KERNELSPEC"] = "absent"
    import check_notebook_kernels as kernels
    changed = 0
    for path in kernels.published_notebooks():
        if kernels.fix(path):
            changed += 1
    return changed


def apply_all(root: Path) -> None:
    # The template and the setup chapter. What is left of student-folder/
    # after `git rm` is untracked (a local .pixi/, __pycache__/), and would
    # stop the rename, so it is moved aside rather than deleted.
    git("rm", "-r", "-q", "student-folder", root=root)
    leftover = root / "student-folder"
    if leftover.exists():
        aside = root / "student-folder-pixi-leftovers"
        shutil.move(str(leftover), str(aside))
        print(f"moved the untracked rest of the pixi template to {aside.name}/; "
              "delete it when you like")
    git("mv", "student-folder-uv", "student-folder", root=root)
    git("rm", "-q", SETUP_OLD, root=root)
    setup = (root / SETUP_NEW).read_text(encoding="utf-8")
    setup = re.sub(r"\A\s*<!--.*?-->\s*", "\n", setup, count=1, flags=re.S)
    (root / SETUP_NEW).write_text(setup, encoding="utf-8")
    git("mv", SETUP_NEW, SETUP_OLD, root=root)

    # Workflows and the frozen pixi files.
    git("rm", "-q", ".github/workflows/student-env-check.yml", root=root)
    shutil.copy2(root / PREPARED / "quarto-publish.yml",
                 root / ".github/workflows/quarto-publish.yml")
    git("mv", "scripts/uv-swap/restore_pixi_final.py", "scripts/restore_pixi_final.py", root=root)

    # Text.
    for edit in EDITS:
        edit.apply(root)
    gitignore = root / ".gitignore"
    gitignore.write_text(gitignore.read_text(encoding="utf-8").rstrip("\n") +
                         "\n\n# The frozen pixi course files, fetched by the publish workflow.\n"
                         "docs/_pixi-final/\n", encoding="utf-8")
    edit_notebook(root)
    splice_flashcards(root)

    stripped = strip_kernelspecs(root)
    print(f"stripped the kernelspec from {stripped} published notebook(s)")
    git("add", "-A", ".", root=root)


def report_pixi(root: Path) -> None:
    """What still says pixi, for a person to look over before committing."""
    found = subprocess.run(["git", "grep", "-c", "-i", "pixi", "--", ".",
                            ":!docs/neural_networks", ":!docs/jupyterlite"],
                           cwd=root, capture_output=True, text=True).stdout
    print("\nStill mentioning pixi (most on purpose: the author's root pixi.toml, the")
    print("BSF appendix, retire-pixi, the frozen files, the planning documents):")
    for line in found.splitlines():
        print(f"    {line}")


def make_pixi_final(root: Path) -> int:
    if not (root / "student-folder" / "pixi.toml").is_file():
        print("error: student-folder/ is not the pixi template any more", file=sys.stderr)
        return 1
    if subprocess.run(["gh", "release", "view", RELEASE], cwd=root,
                      capture_output=True).returncode == 0:
        print(f"error: the `{RELEASE}` release already exists", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="pixi-final-") as tmp:
        site = Path(tmp) / "site"
        subprocess.run([sys.executable, str(root / "scripts" / "build_student_folder.py"),
                        "--env", "pixi", "--out", str(site)], check=True)
        assets = Path(tmp) / "assets"
        assets.mkdir()
        for name in ("instructing-machines.zip", "pixi.toml", "pixi.lock"):
            shutil.copy2(site / name, assets / name)
        for project in sorted((site / "project-files").iterdir()):
            shutil.copy2(project, assets / f"project-files-{project.name}")
        files = sorted(str(p) for p in assets.iterdir())
        print(f"attaching {len(files)} files to a new `{RELEASE}` release")
        subprocess.run(["gh", "release", "create", RELEASE, *files,
                        "--title", "The last pixi course folder",
                        "--notes", "The pixi course folder and projects as published on "
                        "the last day before the uv swap. The publish workflow copies "
                        "them back to their old paths on the site, for students whose "
                        "course folder is a pixi one. See scripts/restore_pixi_final.py."],
                       cwd=root, check=True)
    return 0


def rehearse() -> int:
    """Do the whole swap in a throwaway worktree of HEAD, and check the result.

    The preconditions that only swap day can meet (0.2.0 on PyPI, no git
    source, the pixi-final release, a clean tree) are not asked for; the
    anchors, the file moves, the edits and what the swapped repository then
    builds and checks, are.
    """
    problems = anchor_problems(REPO)
    if problems:
        print("anchors:", *problems, sep="\n    ")
        return 1
    try:
        import nbformat  # noqa: F401
    except ImportError:
        print("error: run with `uv run --project student-folder-uv python "
              "scripts/uv_swap.py --rehearse` (nbformat is needed)", file=sys.stderr)
        return 1
    tree = Path(tempfile.mkdtemp(prefix="uv-swap-rehearsal-"))
    git("worktree", "add", "-q", "--detach", str(tree), "HEAD")
    print(f"rehearsing in {tree}")
    apply_all(tree)

    checks = [
        ("build", [sys.executable, "scripts/build_student_folder.py", "--out",
                   str(tree / "_rehearsal_site")]),
        ("kernel metadata", [sys.executable, "scripts/check_notebook_kernels.py"]),
        ("badge order", [sys.executable, "scripts/check-badge-order.py"]),
    ]
    failed = 0
    for name, command in checks:
        result = subprocess.run(command, cwd=tree, capture_output=True, text=True)
        tail = (result.stdout + result.stderr).strip().splitlines()[-1:] or [""]
        print(f"  {name:16} {'ok' if result.returncode == 0 else 'FAILED'}  {tail[0]}")
        failed += result.returncode != 0
    site = tree / "_rehearsal_site"
    for path in ["uv/instructing-machines.zip", "uv/uv.lock", "uv/projects/index.txt",
                 "notebooks/index.txt"]:
        present = (site / path).is_file()
        print(f"  {'published':16} {'ok' if present else 'MISSING'}  {path}")
        failed += not present
    subprocess.run(["git", "diff", "--cached", "--stat"], cwd=tree)
    report_pixi(tree)
    print(f"\nThe rehearsal is left in {tree} to look at. Remove it with:")
    print(f"    git worktree remove --force {tree}")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--apply", action="store_true", help="do the swap")
    group.add_argument("--rehearse", action="store_true",
                       help="do the swap in a throwaway worktree and check the result")
    group.add_argument("--make-pixi-final", action="store_true",
                       help="freeze today's pixi files into the pixi-final release")
    args = parser.parse_args()

    if args.make_pixi_final:
        return make_pixi_final(REPO)
    if args.rehearse:
        return rehearse()

    anchors = anchor_problems(REPO)
    preconditions = precondition_problems(REPO)
    print(f"{len(EDITS)} text edits, {len(NOTEBOOK_EDITS)} notebook edits, "
          "the flashcards splice, and the file moves.")
    for heading, problems in (("anchors", anchors), ("preconditions", preconditions)):
        print(f"\n{heading}: {'all fine' if not problems else ''}")
        for problem in problems:
            print(f"    {problem}")

    if not args.apply:
        print("\nDry run. Nothing was changed."
              + ("" if anchors else " The anchors all hold, so the swap would apply."))
        return 1 if anchors else 0
    if anchors or preconditions:
        print("\nNot applying: fix the above first.", file=sys.stderr)
        return 1

    apply_all(REPO)
    report_pixi(REPO)
    print("\nDone, not committed. Review `git diff --cached --stat`, then commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
