#!/usr/bin/env bash
#
# Open the student download the way a student opens it, in a VS Code that has
# never seen it before.
#
# This exists because the obvious way to test "does the kernel get picked up"
# does not work. VS Code remembers the kernel you chose *per folder path*, and
# your extensions, settings and environment history live in your user profile.
# So the second time you test a folder it cannot fail, and it cannot fail on
# your machine at all once you have selected the kernel there once. Every
# ingredient of the test has to be new: a folder path that has never been
# opened, and a VS Code profile that has never been used.
#
# What it does:
#
#   1. builds the download from this repository
#   2. unzips it to a fresh temporary path
#   3. runs `pixi install` in it, like a student would
#   4. checks the environment exposes a kernel at all (scripts/check_env_kernel.py)
#   5. opens it in a VS Code with a throwaway user-data-dir and extensions-dir
#
# By default step 5 starts with no extensions installed, so you see what a
# student sees. Pass --with-extensions to install them first and go straight to
# the kernel question.
#
# Two things will look broken and are not. VS Code opens every new folder in
# Restricted Mode without asking (the default of
# security.workspace.trust.startupPrompt changed from "once" to "never" in
# 1.126), and while a folder is untrusted its extensions do not run, so the
# "install the recommended extensions" notification usually never appears
# either. Both are what a student gets. The checklist below is the order that
# works, and it is the same order the Getting Started chapter gives.
#
# Usage:
#
#     scripts/vscode_kernel_smoketest.sh
#     scripts/vscode_kernel_smoketest.sh --with-extensions
#     scripts/vscode_kernel_smoketest.sh --no-vscode     # steps 1-4 only
#
# With --uv it tests the next cohort's uv folder (student-folder-uv/) instead:
# the uv zip, `uv sync` by uv's full path as the chapter has it, ipykernel's
# python3 kernel inside .venv, and the uv extension list. --no-quarto then
# starts VS Code with every folder holding a `quarto` program taken off PATH,
# which is the closest this machine gets to a student's, who has no Quarto
# CLI: it is the test decision 6 of docs/planning/uv-migration-plan.md waits
# for (do callouts in a notebook's markdown still render without the CLI?).
# The Quarto extension may also look in its own default install locations, so
# a callout that renders here is strong evidence, not proof.
#
#     scripts/vscode_kernel_smoketest.sh --uv
#     scripts/vscode_kernel_smoketest.sh --uv --with-extensions --no-quarto
#
# It deliberately does not clean up after itself: the folder it made is the
# evidence. It prints the path and the command to remove it.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_EXTENSIONS=0
LAUNCH_VSCODE=1
UV_MODE=0
NO_QUARTO=0

for arg in "$@"; do
    case "$arg" in
        --with-extensions) WITH_EXTENSIONS=1 ;;
        --no-vscode)       LAUNCH_VSCODE=0 ;;
        --uv)              UV_MODE=1 ;;
        --no-quarto)       NO_QUARTO=1 ;;
        -h|--help)         awk 'NR>1 && /^#/ {sub(/^# ?/, ""); print; next} NR>1 {exit}' \
                               "${BASH_SOURCE[0]}"; exit 0 ;;
        *)                 echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

if [ "$UV_MODE" -eq 1 ]; then
    UV_BIN="$HOME/.local/bin/uv"
    [ -x "$UV_BIN" ] || UV_BIN="$(command -v uv || true)"
    [ -n "$UV_BIN" ] || { echo "error: uv is not installed" >&2; exit 1; }
else
    command -v pixi >/dev/null || { echo "error: pixi is not on PATH" >&2; exit 1; }
fi

# A fresh path every run. This is the part that makes the test mean anything:
# VS Code keys its remembered kernel on the folder path, so reusing a path
# tests nothing.
SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/im-smoketest.XXXXXXXX")"
echo "sandbox: $SANDBOX"
echo

echo "==> 1/5  building the download"
if [ "$UV_MODE" -eq 1 ]; then
    python3 "$REPO/scripts/build_student_folder.py" --env uv --out "$SANDBOX/site" >/dev/null
    ZIP="$SANDBOX/site/uv/instructing-machines.zip"
else
    python3 "$REPO/scripts/build_student_folder.py" --out "$SANDBOX/site" >/dev/null
    ZIP="$SANDBOX/site/instructing-machines.zip"
fi
echo "    $(du -h "$ZIP" | cut -f1) zip"

echo "==> 2/5  unzipping it, the way a student does"
unzip -q "$ZIP" -d "$SANDBOX"
FOLDER="$SANDBOX/instructing-machines"
test -f "$FOLDER/.vscode/settings.json" || { echo "    FAILED: no .vscode in the zip" >&2; exit 1; }
test -f "$FOLDER/week1/notebooks.ipynb" || { echo "    FAILED: no week1 notebook in the zip" >&2; exit 1; }
echo "    $FOLDER"

if [ "$UV_MODE" -eq 1 ]; then
    echo "==> 3/5  uv sync by its full path, as step 5 of the chapter has it"
    "$UV_BIN" sync --locked --directory "$FOLDER"
    echo "==> 4/5  checking the .venv's python3 kernel"
    (cd "$FOLDER" && "$UV_BIN" run --no-sync python "$REPO/scripts/check_env_kernel.py" \
        --kernel python3) | sed 's/^/    /'
else
echo "==> 3/5  pixi install (this is the slow one)"
pixi install --manifest-path "$FOLDER/pixi.toml"

echo "==> 4/5  doing what pixi run check does, and checking it took"
# `pixi run check` is what a student runs. It depends on both of these tasks:
# `kernel` registers the course kernelspec, and `vscode` writes the path to
# pixi into .vscode/settings.json so the pixi extension can find it however
# VS Code was started. Calling them directly does the same work without also
# running the folder's .check_env.py, whose answer this script does not need.
pixi run --manifest-path "$FOLDER/pixi.toml" kernel 2>&1 | sed 's/^/    /'
pixi run --manifest-path "$FOLDER/pixi.toml" vscode 2>&1 | sed 's/^/    /'
pixi run --manifest-path "$FOLDER/pixi.toml" \
    python "$REPO/scripts/check_env_kernel.py" | sed 's/^/    /'
fi

if [ "$LAUNCH_VSCODE" -eq 0 ]; then
    echo
    echo "Stopping before VS Code, as asked."
    echo "Remove the sandbox with:  rm -rf $SANDBOX"
    exit 0
fi

command -v code >/dev/null || {
    echo
    echo "error: the 'code' command is not on PATH, so VS Code cannot be started" >&2
    echo "       On a Mac: run 'Shell Command: Install code command in PATH' from" >&2
    echo "       the command palette in VS Code, then run this again." >&2
    echo "       The folder is ready at: $FOLDER" >&2
    exit 1
}

# By full path, because --no-quarto may take code's own folder off PATH below.
CODE_BIN="$(command -v code)"

USER_DATA="$SANDBOX/vscode-user"
EXTENSIONS="$SANDBOX/vscode-extensions"
mkdir -p "$USER_DATA" "$EXTENSIONS"

if [ "$WITH_EXTENSIONS" -eq 1 ]; then
    echo "==> 5/5  installing the extensions into the throwaway profile"
    # Same list as student-folder/vscode/extensions.json.
    # ms-python.vscode-python-envs is not installed on purpose: it arrives
    # anyway inside ms-python.python's extension pack, and the folder's
    # settings.json switches its environment handling back off.
    if [ "$UV_MODE" -eq 1 ]; then
        # Same list as student-folder-uv/vscode/extensions.json.
        EXTENSION_LIST="ms-python.python ms-toolsai.jupyter quarto.quarto"
    else
        EXTENSION_LIST="ms-python.python ms-toolsai.jupyter quarto.quarto munch-group.im-pixi-vscode"
    fi
    for extension in $EXTENSION_LIST; do
        code --user-data-dir "$USER_DATA" --extensions-dir "$EXTENSIONS" \
             --install-extension "$extension" --force 2>&1 | sed 's/^/    /'
    done
else
    echo "==> 5/5  opening with no extensions, so you see the prompt a student sees"
fi

if [ "$UV_MODE" -eq 0 ]; then
echo
echo "Opening VS Code. Do exactly what the chapter tells a student to do:"
echo
echo "  1. TRUST. Bottom left, click the blue 'Restricted Mode' button, then"
echo "     'Trust', then close the panel. Nothing asked you to. That is the"
echo "     current VS Code default, not a fault of this test, and until you do"
echo "     it every extension in this window is switched off."
if [ "$WITH_EXTENSIONS" -eq 0 ]; then
    echo "  2. INSTALL. Extensions panel on the left, search '@recommended',"
    echo "     install all four (Python, Jupyter, Quarto, Pixi). A notification"
    echo "     may offer to do it for you. It usually does not. Do not wait."
else
    echo "  2. INSTALL. Already done — the four are in this throwaway profile."
fi
echo "  3. RELOAD. Cmd/Ctrl+Shift+P, 'Developer: Reload Window'."
echo
echo "Then the things being tested:"
echo "  4. open week1/notebooks.ipynb"
echo "  5. top right: Select Kernel -> Jupyter Kernel. There should be exactly"
echo "     one entry, ours, with .pixi in its path. VS Code labels a kernel"
echo "     from the environment it lives in, not from our kernelspec, and it"
echo "     cannot name a pixi environment -- so expect a path, not a name."
echo "  6. run the first cell: does a widget render? And is a callout in a"
echo "     markdown cell a coloured box rather than raw text with colons?"
echo
echo "Remove the sandbox when you are done:  rm -rf $SANDBOX"
echo

else
echo
echo "Opening VS Code. Do exactly what getting_set_up_uv.qmd tells a student to do:"
echo
echo "  1. TRUST. When asked, 'Yes, I trust the authors', without ticking the"
echo "     parent-folder box. If nothing asks, use the 'Restricted Mode' button"
echo "     at the bottom left."
if [ "$WITH_EXTENSIONS" -eq 0 ]; then
    echo "  2. INSTALL. Accept the recommended extensions, or search '@recommended'"
    echo "     in the Extensions panel and install all three (Python, Jupyter,"
    echo "     Quarto). Close the walkthroughs; never click Create Environment."
else
    echo "  2. INSTALL. Already done: the three are in this throwaway profile."
fi
echo
echo "Then the things being tested:"
echo "  3. no 'Create environment' or 'select it for the workspace' popup, and"
echo "     the status bar names .venv once a .py or .ipynb is open"
echo "  4. open widget-check.ipynb and Run All: exactly two picks, 'Python"
echo "     Environments...' and then the starred .venv"
echo "  5. every widget draws, and the last cell says the front end drew one"
echo "  6. Terminal -> New Terminal: the prompt shows (instructing-machines) and"
echo "     'im doctor' ends with nothing wrong. (Do not run 'im update' here:"
echo "     it edits the real user settings, not this throwaway profile's.)"
if [ "$NO_QUARTO" -eq 1 ]; then
    echo "  7. DECISION 6: open week1/notebooks.ipynb. Is a callout in a markdown"
    echo "     cell a colored box, with no Quarto CLI on PATH?"
fi
echo
echo "Remove the sandbox when you are done:  rm -rf $SANDBOX"
echo

if [ "$NO_QUARTO" -eq 1 ]; then
    # Every PATH entry that holds a quarto program goes.
    STRIPPED=""
    IFS_SAVE=$IFS; IFS=:
    for dir in $PATH; do
        [ -x "$dir/quarto" ] && { echo "    (taking $dir off PATH)"; continue; }
        STRIPPED="${STRIPPED:+$STRIPPED:}$dir"
    done
    IFS=$IFS_SAVE
    export PATH="$STRIPPED"
    if command -v quarto >/dev/null; then
        echo "error: quarto is still on PATH at $(command -v quarto)" >&2
        exit 1
    fi
fi

fi

"$CODE_BIN" --user-data-dir "$USER_DATA" --extensions-dir "$EXTENSIONS" \
     --new-window "$FOLDER"
