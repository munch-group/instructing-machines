#!/usr/bin/env python3
"""Assemble the downloadable student course folder and zip it into the book.

The zip that students download is built from three places:

    student-folder/     the hand-maintained template (pixi.toml, .vscode, ...)
    docs/python/data/   data files the lecture notes read
    docs/intro/         the two week-one notebooks, which ship pre-placed

The projects are *not* in it. Like the chapter notebooks, each one is published
as its own download and arrives in the week it is set — so a project can be
edited up to the morning it is handed out, and a student cannot be working from
a copy taken on day one.

Run it by hand from anywhere:

    python3 scripts/build_student_folder.py

It also runs automatically from Quarto's `post-render`, so the zip on the
website can never drift from the book that describes it. The zip, loose copies
of pixi.toml and pixi.lock (which `im update` fetches), and every chapter
notebook (which `im get` fetches) are written into the rendered book so they
are published as part of the site:

    docs/_book/instructing-machines.zip
    docs/_book/pixi.toml
    docs/_book/pixi.lock
    docs/_book/notebooks/*.ipynb
    docs/_book/notebooks/index.txt
    docs/_book/project-files/*.zip
    docs/_book/project-files/index.txt

That is the pixi course folder, which students use today. With `--env uv` it
builds the uv course folder for the next cohort instead, from
student-folder-uv/, under a uv/ folder of its own, so that nothing an existing
pixi folder or a 0.1.x `im` reads is touched:

    docs/_book/uv/instructing-machines.zip
    docs/_book/uv/pyproject.toml
    docs/_book/uv/uv.lock
    docs/_book/uv/projects/*.zip
    docs/_book/uv/projects/index.txt

The chapter notebooks are the same for both and are published once, by the
pixi build, at notebooks/, which is where im-course-tools 0.2 also reads them.
`--soft` reports a failed uv build without failing, which is how post-render
runs it: until the swap, the uv folder is a preview, and a problem in it must
never stop the pixi site from being published.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
import zipfile
from fnmatch import fnmatch
from pathlib import Path

# quarto_profile lives next to this script, so import it by the script's own
# location rather than trusting the working directory: build_student_folder.py
# runs from docs/ as Quarto's post-render hook, and todo.py loads
# check-badge-order.py by path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from quarto_profile import quarto_config  # noqa: E402

REPO = Path(__file__).resolve().parent.parent

# The name students see once they unzip. Also the VS Code window title, so
# keep it recognisable and free of spaces.
FOLDER_NAME = "instructing-machines"

TEMPLATE = REPO / "student-folder"
DEFAULT_OUT = REPO / "docs" / "_book"

# (source directory, destination inside the student folder)
#
# The vscode -> .vscode rename is deliberate. Kept undotted in the repository,
# the template is visible in a file listing and cannot be mistaken for settings
# that apply to this repository itself; it becomes .vscode only in the folder
# students actually open.
EXTRA_TREES = [
    (TEMPLATE / "vscode", ".vscode"),
    (REPO / "docs" / "python" / "data", "data"),
]

# Copied by EXTRA_TREES under a different name, so skip it in the plain pass.
TEMPLATE_SKIP = {"vscode"}

# The one exception to "download notebooks as you go". These ship inside
# the folder so that day one tests one thing only — whether the environment
# works. Students meet the downloading ritual in week two, when a failure can
# only mean one thing. The log book is here for the same reason: course-
# introduction.qmd has students write their first entry on day one, before
# the download ritual exists for them yet.
WEEK1_DESTINATION = "week1"
WEEK1_NOTEBOOKS = [
    REPO / "docs" / "intro" / "notebooks.ipynb",
    REPO / "docs" / "ai" / "logbook.ipynb",
]


# Every chapter notebook is published loose next to the zip so that
# `im get <chapter>` has something to fetch. The list comes from the
# book's own chapter list, so it cannot drift from what the website offers.
QUARTO_CONFIG = quarto_config(REPO / "docs")
NOTEBOOK_DIR = "notebooks"

# Matches `    - python/iteration.ipynb` but not a commented-out chapter and
# not the `- "!python/snippet-cast.ipynb"` exclusions in the render list.
CHAPTER_LINE = re.compile(r'^\s*-\s+"?(?!!)([A-Za-z0-9_./-]+\.ipynb)"?(?:\s+#.*)?\s*$')

# Never ship these. Directory names are matched exactly; file patterns are
# globs.
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache", ".ipynb_checkpoints", ".pixi", ".git",
                ".venv"}
EXCLUDE_FILES = [
    "*.pyc",
    ".DS_Store",
    "*_solution.py",
    "solution_walkthrough.ipynb",
]

# Held back from a project zip on top of the list above. The encrypted
# solutions used to travel inside the projects, which was harmless while the
# whole set shipped once on day one; now that each project is fetched in its
# own week they would be a file students carry around with no way to open and
# no reason to have. Publish them separately when a project is closed.
PROJECT_EXCLUDE_FILES = ["*_solution.py.encrypted"]

# Held back from one project's zip only, for a file that has no business in
# that project rather than in projects generally.
PROJECT_EXCLUDE = {
    # recap.py opens with `from project1_solution import *`, a module that
    # exists nowhere in this repository, so it raises the moment it is
    # imported. It is scratch left over from the old course's project
    # numbering: nothing in hivproject imports it, and the chapter never
    # mentions it. Shipping it puts a broken file in front of a student who
    # has been told the folder holds what the project needs.
    "hivproject": ["recap.py"],
}

# Where the per-project zips are published, and the folder name they unpack
# into on a student's machine. The published directory deliberately is not
# "projects": that is where the rendered project *chapters* land.
PROJECT_DIR = "project-files"
PROJECTS = REPO / "project-files"

# Files copied loose into the site root as well as into the zip, because
# `im update` downloads them individually.
PUBLISH_LOOSE = ["pixi.toml", "pixi.lock"]

# A fixed timestamp keeps the zip byte-identical between runs when nothing has
# changed, so republishing the site does not churn.
ZIP_TIMESTAMP = (2026, 1, 1, 0, 0, 0)


class Env:
    """What differs between the pixi course folder and the uv one."""

    def __init__(self, name: str, template: Path, subdir: str, loose: list[str],
                 project_dir: str, notebooks: bool, lock_hint: str,
                 required: list[str], forbidden: list[str]):
        self.name = name
        self.template = template
        self.subdir = subdir            # where under the site root it is published
        self.loose = loose              # copied loose beside the zip for `im update`
        self.project_dir = project_dir  # where under subdir the project zips go
        self.notebooks = notebooks      # whether this build publishes notebooks/
        self.lock_hint = lock_hint      # how to make the lock file when it is missing
        self.required = required        # must be in the zip, or the build fails
        self.forbidden = forbidden      # globs on any path part that must not be

    def site(self, out_dir: Path) -> Path:
        return out_dir / self.subdir if self.subdir else out_dir


ENVS = {
    "pixi": Env(
        "pixi", TEMPLATE, "", PUBLISH_LOOSE, PROJECT_DIR, True,
        "pixi lock --manifest-path student-folder/pixi.toml",
        required=[], forbidden=[],
    ),
    # The next cohort's folder. Everything a pixi-era folder needed and a uv one
    # must not carry is refused by name, so a file copied across from the pixi
    # template by mistake stops the build instead of reaching a student.
    "uv": Env(
        "uv", REPO / "student-folder-uv", "uv", ["pyproject.toml", "uv.lock"],
        "projects", False,
        "uv lock --directory student-folder-uv",
        required=["pyproject.toml", "uv.lock", "widget-check.ipynb", "diagnose.sh",
                  "diagnose.ps1", ".im-conflicts.json", ".gitignore",
                  ".vscode/settings.json", ".vscode/extensions.json"],
        forbidden=["pixi*", ".pixi", ".git", ".env", ".check_*", ".pin_pixi_path.py",
                   ".python-version", ".venv", "*.backup"],
    ),
}


class BuildProblem(Exception):
    """A course folder that must not be published as it is."""


def excluded_file(name: str, extra: list[str] | None = None) -> bool:
    patterns = EXCLUDE_FILES + (extra or [])
    return any(fnmatch(name, pattern) for pattern in patterns)


def copy_tree(source: Path, destination: Path, prune: set[str] | None = None) -> int:
    """Copy source into destination, honouring the exclusions. Returns a count."""
    copied = 0
    skip_dirs = EXCLUDE_DIRS | (prune or set())
    for dirpath, dirnames, filenames in os.walk(source):
        # Pruning dirnames in place stops os.walk descending into them at all.
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
        here = Path(dirpath)
        relative = here.relative_to(source)
        for filename in sorted(filenames):
            if excluded_file(filename):
                continue
            target = destination / relative / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(here / filename, target)
            copied += 1
    return copied


def write_zip(archive: Path, source: Path, root: str,
              extra_exclude: list[str] | None = None) -> int:
    """Zip `source` so that it unpacks as a single folder named `root`.

    Entries carry a fixed timestamp, so a rebuild with nothing changed produces
    a byte-identical archive and republishing the site does not churn.
    """
    written = 0
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(source):
            dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_DIRS)
            here = Path(dirpath)
            for filename in sorted(filenames):
                if excluded_file(filename, extra_exclude):
                    continue
                item = here / filename
                arcname = (Path(root) / item.relative_to(source)).as_posix()
                info = zipfile.ZipInfo(arcname, date_time=ZIP_TIMESTAMP)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                zf.writestr(info, item.read_bytes())
                written += 1
    return written


def project_dirs() -> list[Path]:
    """Every project folder, recognised by holding its own test file."""
    if not PROJECTS.is_dir():
        return []
    return sorted(
        d for d in PROJECTS.iterdir()
        if d.is_dir()
        and d.name not in EXCLUDE_DIRS
        and (d / f"test_{d.name}.py").is_file()
    )


def publish_projects(out_dir: Path, project_dir: str = PROJECT_DIR) -> int:
    """Write out_dir/<project_dir>/<project>.zip, one per project, with a manifest.

    The manifest is what `im get` reads to know what it may ask for,
    so a project that is not listed here is one no student can fetch.
    """
    projects = project_dirs()
    target = out_dir / project_dir
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)

    if not projects:
        print(
            f"warning: no project folders found in {PROJECTS}, so\n"
            "         `im get` will have no projects to offer",
            file=sys.stderr,
        )

    skipped = sorted(
        d.name for d in (PROJECTS.iterdir() if PROJECTS.is_dir() else [])
        if d.is_dir() and d not in projects and d.name not in EXCLUDE_DIRS
    )
    if skipped:
        print(
            f"warning: not published, no matching test_<name>.py: {', '.join(skipped)}",
            file=sys.stderr,
        )

    for project in projects:
        write_zip(target / f"{project.name}.zip", project, project.name,
                  PROJECT_EXCLUDE_FILES + PROJECT_EXCLUDE.get(project.name, []))

    (target / "index.txt").write_text(
        "\n".join(p.name for p in projects) + "\n", encoding="utf-8"
    )
    return len(projects)


def chapter_notebooks() -> list[Path]:
    """Every .ipynb listed as a chapter in the book, in book order."""
    if not QUARTO_CONFIG.exists():
        return []
    found: list[Path] = []
    seen: set[Path] = set()
    for line in QUARTO_CONFIG.read_text(encoding="utf-8").splitlines():
        match = CHAPTER_LINE.match(line)
        if not match:
            continue
        path = (QUARTO_CONFIG.parent / match.group(1)).resolve()
        if path.is_file() and path not in seen:
            seen.add(path)
            found.append(path)
    return found


def publish_notebooks(out_dir: Path) -> int:
    """Copy the chapter notebooks into out_dir/notebooks/ with a manifest."""
    notebooks = chapter_notebooks()
    if not notebooks:
        print(
            f"warning: found no chapter notebooks in {QUARTO_CONFIG}, so\n"
            "         `im get` will have nothing to fetch",
            file=sys.stderr,
        )
        return 0

    target = out_dir / NOTEBOOK_DIR
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)

    # Students name a chapter by its stem, so two chapters sharing one stem
    # would be indistinguishable from the command line.
    by_stem: dict[str, Path] = {}
    for notebook in notebooks:
        if notebook.stem in by_stem:
            print(
                f"warning: two chapters are both called {notebook.stem}\n"
                f"         ({by_stem[notebook.stem]} and {notebook});\n"
                f"         `im get {notebook.stem}` can only offer the first",
                file=sys.stderr,
            )
            continue
        by_stem[notebook.stem] = notebook
        shutil.copy2(notebook, target / notebook.name)

    (target / "index.txt").write_text(
        "\n".join(sorted(by_stem)) + "\n", encoding="utf-8"
    )
    return len(by_stem)


def build(out_dir: Path, env: Env = ENVS["pixi"]) -> int:
    if not env.template.is_dir():
        print(f"error: no template at {env.template}", file=sys.stderr)
        return 1

    # Staging happens in a temporary directory rather than inside the
    # repository: nothing to gitignore, and no half-built folder left behind to
    # confuse the next run.
    with tempfile.TemporaryDirectory(prefix="student-folder-") as staging_name:
        return assemble(Path(staging_name), out_dir, env)


def check_contents(folder: Path, env: Env) -> None:
    """Refuse a folder missing what it must have or carrying what it must not."""
    missing = [name for name in env.required if not (folder / name).is_file()]
    stray = sorted(
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if any(fnmatch(part, pattern)
               for part in path.relative_to(folder).parts
               for pattern in env.forbidden)
    )
    problems = []
    if missing:
        problems.append(f"missing from the {env.name} folder: {', '.join(missing)}")
    if stray:
        problems.append(f"must not be in the {env.name} folder: {', '.join(stray)}")
    if problems:
        raise BuildProblem("; ".join(problems))


def is_preview(folder: Path, env: Env) -> bool:
    """Whether the uv folder still takes im-course-tools from somewhere other than PyPI."""
    manifest = folder / "pyproject.toml"
    return (env.name == "uv" and manifest.is_file()
            and "[tool.uv.sources]" in manifest.read_text(encoding="utf-8"))


def assemble(staging: Path, out_dir: Path, env: Env = ENVS["pixi"]) -> int:
    folder = staging / FOLDER_NAME
    folder.mkdir(parents=True)

    template = env.template
    total = copy_tree(template, folder, prune=TEMPLATE_SKIP)

    # The template's own vscode/ becomes .vscode, whichever template it is.
    extra_trees = [(template / "vscode", ".vscode")] + [
        tree for tree in EXTRA_TREES if tree[1] != ".vscode"]
    for source, destination in extra_trees:
        if not source.is_dir():
            print(f"warning: {source} does not exist, skipping", file=sys.stderr)
            continue
        total += copy_tree(source, folder / destination)

    week1 = folder / WEEK1_DESTINATION
    for notebook in WEEK1_NOTEBOOKS:
        if not notebook.is_file():
            print(f"warning: {notebook} does not exist, skipping", file=sys.stderr)
            continue
        week1.mkdir(parents=True, exist_ok=True)
        shutil.copy2(notebook, week1 / notebook.name)
        total += 1

    lock_name = env.loose[1]
    lock = folder / lock_name
    if not lock.exists():
        print(
            f"warning: {template.name}/{lock_name} is missing, so students will each\n"
            "         solve the environment themselves (slow, and they may not all\n"
            "         get the same versions). Generate it with:\n"
            f"             {env.lock_hint}",
            file=sys.stderr,
        )

    check_contents(folder, env)
    if is_preview(folder, env):
        print(
            f"note: {template.name}/pyproject.toml takes im-course-tools from outside\n"
            "      PyPI ([tool.uv.sources]), so this uv folder is a preview for testing\n"
            "      and must not be given to students.",
            file=sys.stderr,
        )

    site = env.site(out_dir)
    site.mkdir(parents=True, exist_ok=True)
    archive = site / f"{FOLDER_NAME}.zip"
    write_zip(archive, folder, FOLDER_NAME)

    for name in env.loose:
        source = folder / name
        if source.exists():
            shutil.copy2(source, site / name)

    projects = publish_projects(site, env.project_dir)

    size = archive.stat().st_size / 1024
    print(f"Built {archive} ({total} files, {size:.0f} kB)")
    if env.notebooks:
        published = publish_notebooks(out_dir)
        print(f"Published {published} chapter notebooks to {out_dir / NOTEBOOK_DIR}")
    print(f"Published {projects} project zips to {site / env.project_dir}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"the site root to publish into (default: {DEFAULT_OUT})",
    )
    parser.add_argument(
        "--env",
        choices=sorted(ENVS),
        default="pixi",
        help="which course folder to build: pixi (today's, the default) or uv "
             "(the next cohort's, published under uv/)",
    )
    parser.add_argument(
        "--soft",
        action="store_true",
        help="report a failed build but exit 0, so that it cannot stop the rest "
             "of a render (post-render uses this for the uv preview)",
    )
    args = parser.parse_args()
    env = ENVS[args.env]
    try:
        code = build(args.out.resolve(), env)
    except BuildProblem as problem:
        print(f"error: {problem}", file=sys.stderr)
        code = 1
    except Exception as error:                      # noqa: BLE001
        # Under --soft nothing may escape, not even a bug in this script: the
        # render this runs inside also publishes the folder students use today.
        if not args.soft:
            raise
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        code = 1
    if code and args.soft:
        print(f"warning: the {env.name} course folder was not built; carrying on "
              "because of --soft", file=sys.stderr)
        return 0
    return code


if __name__ == "__main__":
    sys.exit(main())
