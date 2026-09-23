#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
repo_root="$(cd "${script_dir}/../../../.." && pwd -P)"

fail() {
    echo "[package-bootstrap-security] FAIL: $*" >&2
    exit 1
}

require_file() {
    [[ -f "$1" ]] || fail "missing required file: $1"
}

assert_absent_regex() {
    local file="$1"
    local pattern="$2"
    local description="$3"
    if grep -Eiq -- "${pattern}" "${file}"; then
        fail "${description}: ${file}"
    fi
}

cmd_entrypoint="${repo_root}/install_game_package_from_nuget_org.cmd"
ps_entrypoint="${repo_root}/install_game_package_from_nuget_org.ps1"
root_wrapper="${repo_root}/install_game_package_from_nuget_org.sh"
public_wrapper="${repo_root}/.nuget/install_game_package_from_nuget_org.sh"
local_wrapper="${repo_root}/.nuget/install_game_package_from_local.sh"
installer="${repo_root}/.nuget/install_game_package.sh"

maintained_entrypoints=(
    "${cmd_entrypoint}"
    "${ps_entrypoint}"
    "${root_wrapper}"
    "${public_wrapper}"
    "${local_wrapper}"
    "${installer}"
)
for required in "${maintained_entrypoints[@]}"; do
    require_file "${required}"
done

assert_absent_regex "${cmd_entrypoint}" \
    'RunAs|ExecutionPolicy[[:space:]]+Bypass|%PACKAGE_VERSION%|%~1|SET[[:space:]]+/P' \
    "CMD entrypoint must be a fixed launcher without elevation or input interpolation"
assert_absent_regex "${ps_entrypoint}" \
    'DownloadString|Invoke-WebRequest|Invoke-Expression|(^|[^[:alnum:]_])iex([^[:alnum:]_]|$)|Start-Process|Set-ExecutionPolicy|choco[[:space:]]+(install|upgrade)' \
    "PowerShell entrypoint must not download, evaluate, elevate, or mutate system tools"
for shell_entrypoint in \
    "${root_wrapper}" \
    "${public_wrapper}" \
    "${local_wrapper}" \
    "${installer}"; do
    assert_absent_regex "${shell_entrypoint}" '(^|[^[:alnum:]_])eval([^[:alnum:]_]|$)' \
        "shell entrypoint must not evaluate command strings"
    assert_absent_regex "${shell_entrypoint}" 'git[[:space:]]+(fetch|describe)|tail[[:space:]]+-n[[:space:]]+1' \
        "shell entrypoint must not fetch tags or select an implicit latest package"
done
assert_absent_regex "${installer}" 'cp[[:space:]].*(projectRoot|project_root)' \
    "installer must not recursively copy arbitrary package content to the project root"

grep -Fq -- '-NoCache' "${installer}" || fail "staging must bypass the global NuGet cache"
grep -Fq -- '-DirectDownload' "${installer}" || fail "staging must request a direct download"
grep -Fq -- 'https://api.nuget.org/v3/index.json' "${public_wrapper}" \
    || fail "public wrapper must pin the NuGet v3 source"

test_root="$(mktemp -d "${repo_root}/.package-bootstrap-test.XXXXXX")"
if command -v cygpath >/dev/null 2>&1; then
    test_root="$(cygpath -u "${test_root}")"
fi
created_links=()

remove_directory_link() {
    local link_path="$1"
    [[ -e "${link_path}" || -L "${link_path}" ]] || return 0

    if [[ -L "${link_path}" ]] && /usr/bin/unlink.exe "${link_path}" 2>/dev/null; then
        return 0
    fi

    if command -v powershell.exe >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
        local link_windows
        link_windows="$(cygpath -w "${link_path}")"
        if HORIZONUI_TEST_LINK="${link_windows}" \
            MSYS_NO_PATHCONV=1 powershell.exe -NoProfile -Command \
            '$ErrorActionPreference = "Stop"; $item = Get-Item -LiteralPath $env:HORIZONUI_TEST_LINK -Force; if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) { exit 3 }; Remove-Item -LiteralPath $env:HORIZONUI_TEST_LINK -Force -ErrorAction Stop' \
            >/dev/null 2>&1; then
            if [[ ! -e "${link_path}" && ! -L "${link_path}" ]]; then
                return 0
            fi
        fi
    fi
    if command -v cmd.exe >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
        local link_windows
        link_windows="$(cygpath -w "${link_path}")"
        if HORIZONUI_TEST_LINK="${link_windows}" \
            MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' \
            cmd.exe /d /s /c 'rmdir "%HORIZONUI_TEST_LINK%"' >/dev/null 2>&1; then
            if [[ ! -e "${link_path}" && ! -L "${link_path}" ]]; then
                return 0
            fi
        fi
    fi
    rm -f -- "${link_path}" 2>/dev/null || true
    [[ ! -e "${link_path}" && ! -L "${link_path}" ]] \
        || fail "unable to remove test directory link: ${link_path}"
}

cleanup() {
    local index
    for ((index=${#created_links[@]} - 1; index >= 0; index--)); do
        remove_directory_link "${created_links[index]}"
    done
    rm -rf -- "${test_root}"
}
trap cleanup EXIT

create_directory_link() {
    local link_path="$1"
    local target_path="$2"
    mkdir -p -- "$(dirname "${link_path}")" "${target_path}"

    if command -v powershell.exe >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
        create_directory_junction "${link_path}" "${target_path}"
        return
    fi

    if ln -s "${target_path}" "${link_path}" 2>/dev/null && [[ -L "${link_path}" ]]; then
        created_links+=("${link_path}")
        return
    fi

    fail "unable to create a directory link or junction for containment coverage"
}

create_directory_junction() {
    local link_path="$1"
    local target_path="$2"
    mkdir -p -- "$(dirname "${link_path}")" "${target_path}"

    if command -v powershell.exe >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
        local link_windows target_windows
        link_windows="$(cygpath -w "${link_path}")"
        target_windows="$(cygpath -w "${target_path}")"
        if HORIZONUI_TEST_LINK="${link_windows}" \
            HORIZONUI_TEST_TARGET="${target_windows}" \
            MSYS_NO_PATHCONV=1 powershell.exe -NoProfile -Command \
            '$ErrorActionPreference = "Stop"; New-Item -ItemType Junction -Path $env:HORIZONUI_TEST_LINK -Target $env:HORIZONUI_TEST_TARGET | Out-Null; $item = Get-Item -LiteralPath $env:HORIZONUI_TEST_LINK -Force; if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -eq 0) { throw "Junction is not a reparse point." }' \
            >/dev/null 2>&1; then
            [[ -L "${link_path}" ]] || fail "junction is not recognized as a directory link"
            created_links+=("${link_path}")
            return 0
        fi
        if [[ -L "${link_path}" ]]; then
            created_links+=("${link_path}")
        fi
        fail "unable to create a Windows junction for cache-containment coverage"
    fi

    create_directory_link "${link_path}" "${target_path}"
}

fake_bin="${test_root}/fake tools"
argv_log="${test_root}/nuget.argv"
invocation_log="${test_root}/nuget.invocations"
execution_sentinel="${test_root}/unexpected-command-ran"
bash_bin="$(command -v bash)"
bash_dir="$(cd "$(dirname "${bash_bin}")" && pwd -P)"
fixture_path="${fake_bin}:${bash_dir}:${PATH}"
mkdir -p "${fake_bin}"

cat > "${fake_bin}/nuget" <<'FAKE_NUGET'
#!/usr/bin/env bash
set -euo pipefail

: "${FAKE_NUGET_ARGV_LOG:?}"
: "${FAKE_NUGET_INVOCATION_LOG:?}"
printf '%s\n' "$@" > "${FAKE_NUGET_ARGV_LOG}"
printf '%s\n' invoked >> "${FAKE_NUGET_INVOCATION_LOG}"

[[ "${1:-}" == "install" ]] || exit 41
package_name="${2:-}"
shift 2

package_version=''
output_directory=''
while [[ $# -gt 0 ]]; do
    case "$1" in
        -Version)
            package_version="${2:-}"
            shift 2
            ;;
        -OutputDirectory)
            output_directory="${2:-}"
            shift 2
            ;;
        -Source|-PackageSaveMode)
            shift 2
            ;;
        -NoCache|-DirectDownload|-ForceEnglishOutput|-NonInteractive)
            shift
            ;;
        *)
            exit 42
            ;;
    esac
done

[[ -n "${package_name}" && -n "${package_version}" && -n "${output_directory}" ]] || exit 43
package_root="${output_directory}/${package_name}.${package_version}"
mkdir -p "${package_root}/Binaries/Win64" "${package_root}/Config"
printf '%s\n' 'root-editor-binary' > "${package_root}/Binaries/Win64/HorizonUIPluginDemoEditor.dll"
printf '%s\n' 'must-not-copy' > "${package_root}/Config/Unexpected.ini"
printf '%s\n' 'must-not-copy' > "${package_root}/unexpected-script.sh"

case "${FAKE_NUGET_MODE:-complete}" in
    missing-plugin)
        ;;
    empty-plugin)
        mkdir -p "${package_root}/Plugins/HorizonUIPlugin/Binaries/Win64"
        ;;
    complete)
        mkdir -p "${package_root}/Plugins/HorizonUIPlugin/Binaries/Win64"
        printf '%s\n' 'plugin-editor-binary' \
            > "${package_root}/Plugins/HorizonUIPlugin/Binaries/Win64/UnrealEditor-HorizonUI.dll"
        ;;
    *)
        exit 44
        ;;
esac
FAKE_NUGET
chmod +x "${fake_bin}/nuget"

cat > "${fake_bin}/nuget.cmd" <<'FAKE_NUGET_CMD'
@ECHO OFF
EXIT /B 0
FAKE_NUGET_CMD

create_fixture() {
    local fixture_root="$1"
    mkdir -p "${fixture_root}/.nuget"
    cp "${installer}" "${fixture_root}/.nuget/install_game_package.sh"
    cp "${public_wrapper}" "${fixture_root}/.nuget/install_game_package_from_nuget_org.sh"
    cp "${local_wrapper}" "${fixture_root}/.nuget/install_game_package_from_local.sh"
    cp "${root_wrapper}" "${fixture_root}/install_game_package_from_nuget_org.sh"
    cp "${cmd_entrypoint}" "${fixture_root}/install_game_package_from_nuget_org.cmd"
    cp "${ps_entrypoint}" "${fixture_root}/install_game_package_from_nuget_org.ps1"
    printf '%s\n' '{}' > "${fixture_root}/HorizonUIPluginDemo.uproject"
    printf '%s\n' 'preserve-user-work' > "${fixture_root}/UserWork.txt"
}

source_value="https://example.invalid/v3/index.json;touch ${execution_sentinel}"

run_core() {
    local fixture_root="$1"
    local version="$2"
    local mode="$3"
    shift 3
    env \
        PATH="${fixture_path}" \
        NUGET_BIN='nuget' \
        PACKAGE_NAME='HorizonUIPluginDemo' \
        PACKAGE_VERSION="${version}" \
        PACKAGE_SOURCE="${source_value}" \
        FAKE_NUGET_ARGV_LOG="${argv_log}" \
        FAKE_NUGET_INVOCATION_LOG="${invocation_log}" \
        FAKE_NUGET_MODE="${mode}" \
        "${bash_bin}" "${fixture_root}/.nuget/install_game_package.sh" "$@"
}

run_apply_without_nuget() {
    local fixture_root="$1"
    local version="$2"
    env -u PACKAGE_SOURCE -u FEED_NAME \
        PATH="${fixture_path}" \
        NUGET_BIN='definitely-not-a-real-nuget-command' \
        PACKAGE_NAME='HorizonUIPluginDemo' \
        PACKAGE_VERSION="${version}" \
        "${bash_bin}" "${fixture_root}/.nuget/install_game_package.sh" --apply
}

core_fixture="${test_root}/Core Project With Spaces"
create_fixture "${core_fixture}"

: > "${argv_log}"
: > "${invocation_log}"
if env -u PACKAGE_VERSION \
    PATH="${fixture_path}" \
    NUGET_BIN='nuget' \
    PACKAGE_NAME='HorizonUIPluginDemo' \
    PACKAGE_SOURCE="${source_value}" \
    FAKE_NUGET_ARGV_LOG="${argv_log}" \
    FAKE_NUGET_INVOCATION_LOG="${invocation_log}" \
    "${bash_bin}" "${core_fixture}/.nuget/install_game_package.sh" >/dev/null 2>&1; then
    fail "missing package version must fail"
fi
[[ ! -s "${invocation_log}" ]] || fail "missing version must fail before invoking NuGet"

: > "${invocation_log}"
if env -u PACKAGE_SOURCE -u FEED_NAME \
    PATH="${fixture_path}" \
    NUGET_BIN='nuget' \
    PACKAGE_NAME='HorizonUIPluginDemo' \
    PACKAGE_VERSION='5.8.0.700' \
    FAKE_NUGET_ARGV_LOG="${argv_log}" \
    FAKE_NUGET_INVOCATION_LOG="${invocation_log}" \
    "${bash_bin}" "${core_fixture}/.nuget/install_game_package.sh" >/dev/null 2>&1; then
    fail "missing package source must fail while staging"
fi
[[ ! -s "${invocation_log}" ]] || fail "missing source must fail before invoking NuGet"

linked_cache_fixture="${test_root}/Linked Cache Project"
linked_cache_outside="${test_root}/outside-cache"
create_fixture "${linked_cache_fixture}"
create_directory_junction "${linked_cache_fixture}/Intermediate" "${linked_cache_outside}"
: > "${invocation_log}"
if run_core "${linked_cache_fixture}" '5.8.0.700' 'complete' >/dev/null 2>&1; then
    fail "linked Intermediate ancestor must fail"
fi
[[ ! -s "${invocation_log}" ]] || fail "linked cache ancestor must fail before NuGet"
[[ -z "$(find "${linked_cache_outside}" -mindepth 1 -print -quit)" ]] \
    || fail "linked cache ancestor was mutated"
remove_directory_link "${linked_cache_fixture}/Intermediate"

: > "${invocation_log}"
if run_core "${core_fixture}" '5.8.0.701' 'missing-plugin' >/dev/null 2>&1; then
    fail "missing plugin binary root must fail staging validation"
fi
[[ ! -e "${core_fixture}/Intermediate/NuGetCache/HorizonUIPluginDemo.5.8.0.701" ]] \
    || fail "invalid package must not become an approved stage"
[[ ! -e "${core_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" ]] \
    || fail "failed staging validation must not mutate project binaries"

: > "${argv_log}"
: > "${invocation_log}"
run_core "${core_fixture}" '5.8.0.702' 'complete' >/dev/null
staged_core="${core_fixture}/Intermediate/NuGetCache/HorizonUIPluginDemo.5.8.0.702"
[[ -d "${staged_core}" ]] || fail "default execution must stage the exact package"
[[ -f "${staged_core}/.horizonui-bootstrap-stage-v1" ]] \
    || fail "verified stage marker is missing"
[[ ! -e "${core_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" ]] \
    || fail "default execution must not mutate project binaries"
grep -Fxq -- "${source_value}" "${argv_log}" \
    || fail "package source with metacharacters must remain one literal argument"
grep -Fxq -- '-NoCache' "${argv_log}" || fail "NuGet invocation must disable cache reuse"
grep -Fxq -- '-DirectDownload' "${argv_log}" || fail "NuGet invocation must download directly"
grep -Eq 'NuGetCache[/\\]+\.incoming\.[^/\\]+$' "${argv_log}" \
    || fail "NuGet must receive a unique staging directory"
[[ ! -e "${execution_sentinel}" ]] || fail "source metacharacters must not execute"

: > "${invocation_log}"
if run_core "${core_fixture}" '5.8.0.702' 'complete' >/dev/null 2>&1; then
    fail "pre-existing exact stage must fail instead of reusing stale content"
fi
[[ ! -s "${invocation_log}" ]] || fail "pre-existing exact stage must fail before NuGet"

: > "${invocation_log}"
run_apply_without_nuget "${core_fixture}" '5.8.0.702' >/dev/null
[[ ! -s "${invocation_log}" ]] || fail "apply must not invoke NuGet"
[[ "$(<"${core_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll")" == 'root-editor-binary' ]] \
    || fail "approved root binary was not installed"
[[ "$(<"${core_fixture}/Plugins/HorizonUIPlugin/Binaries/Win64/UnrealEditor-HorizonUI.dll")" == 'plugin-editor-binary' ]] \
    || fail "approved plugin binary was not installed"
[[ ! -e "${core_fixture}/Config/Unexpected.ini" ]] \
    || fail "unexpected package config reached the project"
[[ ! -e "${core_fixture}/unexpected-script.sh" ]] \
    || fail "unexpected package script reached the project"
[[ "$(<"${core_fixture}/UserWork.txt")" == 'preserve-user-work' ]] \
    || fail "unrelated user work changed"

partial_fixture="${test_root}/Empty Plugin Project"
create_fixture "${partial_fixture}"
run_core "${partial_fixture}" '5.8.0.703' 'complete' >/dev/null
rm -f -- \
    "${partial_fixture}/Intermediate/NuGetCache/HorizonUIPluginDemo.5.8.0.703/Plugins/HorizonUIPlugin/Binaries/Win64/UnrealEditor-HorizonUI.dll"
if run_apply_without_nuget "${partial_fixture}" '5.8.0.703' >/dev/null 2>&1; then
    fail "empty second approved root must fail before apply"
fi
[[ ! -e "${partial_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" ]] \
    || fail "empty second root caused a partial root-binary apply"
[[ ! -e "${partial_fixture}/Plugins/HorizonUIPlugin/Binaries/Win64" ]] \
    || fail "empty second root mutated the plugin destination"

linked_source_fixture="${test_root}/Linked Source Project"
linked_source_outside="${test_root}/outside-package-plugins"
create_fixture "${linked_source_fixture}"
run_core "${linked_source_fixture}" '5.8.0.704' 'complete' >/dev/null
linked_package_root="${linked_source_fixture}/Intermediate/NuGetCache/HorizonUIPluginDemo.5.8.0.704"
mv -- "${linked_package_root}/Plugins" "${linked_source_outside}"
create_directory_link "${linked_package_root}/Plugins" "${linked_source_outside}"
if run_apply_without_nuget "${linked_source_fixture}" '5.8.0.704' >/dev/null 2>&1; then
    fail "linked package ancestor must fail before apply"
fi
[[ ! -e "${linked_source_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" ]] \
    || fail "linked source ancestor caused a partial apply"
remove_directory_link "${linked_package_root}/Plugins"

hardlink_fixture="${test_root}/Hard Link Destination Project"
create_fixture "${hardlink_fixture}"
run_core "${hardlink_fixture}" '5.8.0.705' 'complete' >/dev/null
mkdir -p "${hardlink_fixture}/Binaries/Win64"
hardlink_outside="${test_root}/outside-hardlink-target.dll"
printf '%s\n' 'preserve-outside' > "${hardlink_outside}"
ln -- "${hardlink_outside}" \
    "${hardlink_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" \
    || fail "unable to create a hard link for destination containment coverage"
[[ "$(stat -c %h "${hardlink_outside}")" -gt 1 ]] \
    || fail "hard-link fixture did not create a multi-link destination file"
if run_apply_without_nuget "${hardlink_fixture}" '5.8.0.705' >/dev/null 2>&1; then
    fail "hard-linked project destination must fail before apply"
fi
[[ "$(<"${hardlink_outside}")" == 'preserve-outside' ]] \
    || fail "hard-linked destination overwrote a file outside the project"
[[ ! -e "${hardlink_fixture}/Plugins/HorizonUIPlugin/Binaries/Win64" ]] \
    || fail "hard-linked destination caused a partial plugin apply"

hardlink_plugin_fixture="${test_root}/Hard Link Plugin Destination Project"
create_fixture "${hardlink_plugin_fixture}"
run_core "${hardlink_plugin_fixture}" '5.8.0.706' 'complete' >/dev/null
mkdir -p "${hardlink_plugin_fixture}/Plugins/HorizonUIPlugin/Binaries/Win64"
hardlink_plugin_outside="${test_root}/outside-hardlink-plugin.dll"
printf '%s\n' 'preserve-plugin-outside' > "${hardlink_plugin_outside}"
ln -- "${hardlink_plugin_outside}" \
    "${hardlink_plugin_fixture}/Plugins/HorizonUIPlugin/Binaries/Win64/UnrealEditor-HorizonUI.dll" \
    || fail "unable to create a plugin hard link for destination containment coverage"
[[ "$(stat -c %h "${hardlink_plugin_outside}")" -gt 1 ]] \
    || fail "plugin hard-link fixture did not create a multi-link destination file"
if run_apply_without_nuget "${hardlink_plugin_fixture}" '5.8.0.706' >/dev/null 2>&1; then
    fail "hard-linked plugin destination must fail before apply"
fi
[[ "$(<"${hardlink_plugin_outside}")" == 'preserve-plugin-outside' ]] \
    || fail "hard-linked plugin destination overwrote a file outside the project"
[[ ! -e "${hardlink_plugin_fixture}/Binaries/Win64" ]] \
    || fail "hard-linked plugin destination caused a partial root-binary apply"

test_wrapper_stage_default() {
    local fixture_root="$1"
    local wrapper_path="$2"
    local version="$3"
    create_fixture "${fixture_root}"
    : > "${invocation_log}"
    env \
        PATH="${fixture_path}" \
        NUGET_BIN='nuget' \
        PACKAGE_SOURCE='https://local.example.invalid/v3/index.json' \
        FAKE_NUGET_ARGV_LOG="${argv_log}" \
        FAKE_NUGET_INVOCATION_LOG="${invocation_log}" \
        FAKE_NUGET_MODE='complete' \
        "${bash_bin}" "${fixture_root}/${wrapper_path}" "${version}" >/dev/null
    [[ -d "${fixture_root}/Intermediate/NuGetCache/HorizonUIPluginDemo.${version}" ]] \
        || fail "wrapper did not stage exact version: ${wrapper_path}"
    [[ ! -e "${fixture_root}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" ]] \
        || fail "wrapper applied without explicit --apply: ${wrapper_path}"
}

root_wrapper_fixture="${test_root}/Root Wrapper Project"
test_wrapper_stage_default "${root_wrapper_fixture}" \
    'install_game_package_from_nuget_org.sh' '5.8.0.710'
env \
    PATH="${fixture_path}" \
    NUGET_BIN='definitely-not-a-real-nuget-command' \
    FAKE_NUGET_ARGV_LOG="${argv_log}" \
    FAKE_NUGET_INVOCATION_LOG="${invocation_log}" \
    "${bash_bin}" "${root_wrapper_fixture}/install_game_package_from_nuget_org.sh" \
    '5.8.0.710' --apply >/dev/null
[[ -e "${root_wrapper_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" ]] \
    || fail "root wrapper did not propagate explicit --apply"

test_wrapper_stage_default "${test_root}/Public Wrapper Project" \
    '.nuget/install_game_package_from_nuget_org.sh' '5.8.0.711'
test_wrapper_stage_default "${test_root}/Local Wrapper Project" \
    '.nuget/install_game_package_from_local.sh' '5.8.0.712'

if command -v cmd.exe >/dev/null 2>&1 && command -v cygpath >/dev/null 2>&1; then
    # Permit local fixture scripts only in the CMD test process.
    cmd_fixture="${test_root}/CMD Wrapper Project"
    create_fixture "${cmd_fixture}"
    cmd_windows="$(cygpath -w "${cmd_fixture}/install_game_package_from_nuget_org.cmd")"
    : > "${invocation_log}"
    env \
        MSYS_NO_PATHCONV=1 \
        MSYS2_ARG_CONV_EXCL='*' \
        PSExecutionPolicyPreference='RemoteSigned' \
        PATH="${fixture_path}" \
        PACKAGE_VERSION='5.8.0.720' \
        NUGET_BIN='nuget' \
        FAKE_NUGET_ARGV_LOG="${argv_log}" \
        FAKE_NUGET_INVOCATION_LOG="${invocation_log}" \
        FAKE_NUGET_MODE='complete' \
        HORIZONUI_TEST_CMD="${cmd_windows}" \
        powershell.exe -NoProfile -Command \
        '& $env:HORIZONUI_TEST_CMD; exit $LASTEXITCODE' >/dev/null
    [[ -d "${cmd_fixture}/Intermediate/NuGetCache/HorizonUIPluginDemo.5.8.0.720" ]] \
        || fail "CMD entrypoint did not stage the exact package"
    [[ ! -e "${cmd_fixture}/Binaries/Win64/HorizonUIPluginDemoEditor.dll" ]] \
        || fail "CMD entrypoint applied without explicit intent"

    injection_sentinel="${test_root}/cmd-injection-sentinel"
    injection_sentinel_windows="$(cygpath -w "${injection_sentinel}")"
    malicious_version="5.8.0.721\" & echo compromised>\"${injection_sentinel_windows}\" & rem \""
    if env \
        MSYS_NO_PATHCONV=1 \
        MSYS2_ARG_CONV_EXCL='*' \
        PSExecutionPolicyPreference='RemoteSigned' \
        PATH="${fixture_path}" \
        PACKAGE_VERSION="${malicious_version}" \
        HORIZONUI_TEST_CMD="${cmd_windows}" \
        powershell.exe -NoProfile -Command \
        '& $env:HORIZONUI_TEST_CMD; exit $LASTEXITCODE' >/dev/null 2>&1; then
        fail "CMD entrypoint accepted a metacharacter-bearing package version"
    fi
    [[ ! -e "${injection_sentinel}" ]] \
        || fail "CMD entrypoint interpolated operator input into a command"
else
    fail "cmd.exe and cygpath are required for CMD injection coverage"
fi

unknown_fixture="${test_root}/Unknown Argument Project"
create_fixture "${unknown_fixture}"
if run_core "${unknown_fixture}" '5.8.0.730' 'complete' --unknown >/dev/null 2>&1; then
    fail "unknown arguments must fail"
fi

echo "[package-bootstrap-security] PASS"
