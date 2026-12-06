#!/bin/sh
# Collect what a teaching assistant needs to see when the course environment
# will not build, into one file, diagnose-report.txt, beside this script.
#
# Run it from Terminal (not from VS Code) with:
#
#     sh ~/instructing-machines/diagnose.sh
#
# It needs nothing but the shell, so it works when uv, Python and the course
# environment are all missing. That is the point of it: it arrives in the zip,
# before anything else is installed. `im doctor` is the better tool once the
# environment exists; this is for when it does not.
#
# It changes nothing on your machine except one thing: it runs `uv sync` once,
# with its messages turned up, which is the same command that builds the
# environment in the first place. If that works, your problem may be solved.
#
# Mac and Linux. On Windows, use diagnose.ps1 instead.

set -u

FOLDER=$(cd "$(dirname "$0")" 2>/dev/null && pwd -P) || FOLDER=$(dirname "$0")
REPORT="$FOLDER/diagnose-report.txt"

section() {
    printf '\n===== %s =====\n' "$1"
}

# The uv the course installs, then any other one on PATH.
find_uv() {
    if [ -x "$HOME/.local/bin/uv" ]; then
        printf '%s' "$HOME/.local/bin/uv"
    elif command -v uv >/dev/null 2>&1; then
        command -v uv
    fi
}

# The certificate issuer a connection to a host actually sees. An antivirus or
# a proxy that inspects HTTPS shows up here under its own name (Bitdefender,
# Avast, ESET, Kaspersky, a company or university name) instead of the real
# certificate authority, and that is the most common reason the build fails.
issuer() {
    _host=$1
    _seen=$(curl -sv --max-time 15 -o /dev/null "https://$_host" 2>&1 | grep -i 'issuer:' | head -1)
    if [ -z "$_seen" ] && command -v openssl >/dev/null 2>&1; then
        _seen=$(printf '' | openssl s_client -connect "$_host:443" -servername "$_host" 2>/dev/null \
                | openssl x509 -noout -issuer 2>/dev/null)
    fi
    printf '%s: %s\n' "$_host" "${_seen:-(could not connect)}"
}

report() {
    printf 'Instructing Machines diagnostic report\n'
    printf 'written %s\n' "$(date)"

    section "machine"
    uname -a
    if command -v sw_vers >/dev/null 2>&1; then
        sw_vers
    fi
    printf 'shell: %s\n' "${SHELL:-unknown}"

    section "course folder"
    printf 'path: %s\n' "$FOLDER"
    case "$FOLDER" in
        *OneDrive*|*onedrive*) printf 'WARNING: the folder is inside OneDrive\n' ;;
    esac
    case "$FOLDER" in
        *" "*) printf 'WARNING: the path has a space in it\n' ;;
    esac
    if printf '%s' "$FOLDER" | LC_ALL=C grep -q '[^ -~]'; then
        printf 'WARNING: the path has letters that are not plain ASCII\n'
    fi
    if [ "${#FOLDER}" -gt 60 ]; then
        printf 'WARNING: the path is %s characters long\n' "${#FOLDER}"
    fi
    for name in pyproject.toml uv.lock .venv; do
        if [ -e "$FOLDER/$name" ]; then
            printf 'has %s\n' "$name"
        else
            printf 'MISSING %s\n' "$name"
        fi
    done

    section "free disk space"
    df -h "$FOLDER"

    section "uv"
    UV_BIN=$(find_uv)
    if [ -z "$UV_BIN" ]; then
        printf 'uv was not found, in ~/.local/bin or on PATH\n'
    else
        printf 'using: %s\n' "$UV_BIN"
        "$UV_BIN" --version
        printf 'on PATH: %s\n' "$(command -v uv 2>/dev/null || printf 'no')"
        printf '\ninstalled Pythons:\n'
        "$UV_BIN" python list --only-installed 2>&1
        printf '\nthe Python uv would use here:\n'
        (cd "$FOLDER" && "$UV_BIN" python find 2>&1)
    fi

    section "certificates"
    issuer pypi.org
    issuer files.pythonhosted.org
    issuer github.com

    section "antivirus"
    if [ -d /Applications ]; then
        _found=$(ls /Applications 2>/dev/null | grep -i -E 'bitdefender|avast|avg|eset|kaspersky|norton|mcafee|sophos|malwarebytes|trend micro|webroot|little snitch|lulu' || true)
        printf '%s\n' "${_found:-none of the usual ones found in /Applications}"
    fi

    section "environment variables that change what uv does"
    env | grep -E '^(UV_|SSL_CERT|REQUESTS_CA|CURL_CA|HTTPS?_PROXY|https?_proxy|NO_PROXY|VIRTUAL_ENV|CONDA_PREFIX|PIXI_)' || printf '(none)\n'

    if [ -n "$UV_BIN" ]; then
        section "uv sync, verbose"
        "$UV_BIN" sync --inexact --verbose --directory "$FOLDER" 2>&1
        printf '\nuv sync exited with %s\n' "$?"
    fi
}

report > "$REPORT" 2>&1

printf 'Wrote %s\n' "$REPORT"
printf 'Send that file to your teaching assistant, or show it to them in class.\n'
