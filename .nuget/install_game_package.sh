#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: install_game_package.sh [--apply]

Required environment:
  PACKAGE_NAME       Exact NuGet package ID.
  PACKAGE_VERSION    Exact numeric package version.

Required only while staging:
  PACKAGE_SOURCE     Explicit NuGet source. FEED_NAME is accepted as a legacy name.

Optional environment:
  NUGET_BIN          NuGet executable name or path. Defaults to nuget.

The default mode downloads into a unique directory, validates the package, and
moves the exact package into Intermediate/NuGetCache. --apply performs no
download; it revalidates a previously staged package and copies only the two
documented Win64 binary directories.
USAGE
}

apply_package=false
case $# in
    0)
        ;;
    1)
        case "$1" in
            --apply)
                apply_package=true
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                echo "Unknown argument: $1" >&2
                usage >&2
                exit 2
                ;;
        esac
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
project_root="$(cd "${script_dir}/.." && pwd -P)"
project_root_physical="$(cd "${project_root}" && pwd -P)"
package_name="${PACKAGE_NAME:-}"
package_version="${PACKAGE_VERSION:-}"
package_source="${PACKAGE_SOURCE:-${FEED_NAME:-}}"
nuget_bin="${NUGET_BIN:-nuget}"
intermediate_directory="${project_root}/Intermediate"
output_directory="${intermediate_directory}/NuGetCache"
package_root="${output_directory}/${package_name}.${package_version}"
stage_marker_name='.horizonui-bootstrap-stage-v1'

fail() {
    echo "$*" >&2
    exit 1
}

canonical_directory() {
    (cd -- "$1" && pwd -P)
}

require_exact_directory() {
    local candidate="$1"
    local expected_physical="$2"
    local description="$3"

    [[ -d "${candidate}" && ! -L "${candidate}" ]] \
        || fail "${description} is missing, linked, or not a directory: ${candidate}"

    local physical
    physical="$(canonical_directory "${candidate}")"
    [[ "${physical}" == "${expected_physical}" ]] \
        || fail "${description} resolves outside its approved location: ${candidate}"
}

require_contained_tree() {
    local tree_root="$1"
    local containment_root="$2"
    local description="$3"

    local linked_path
    linked_path="$(find "${tree_root}" -type l -print -quit)"
    [[ -z "${linked_path}" ]] \
        || fail "Linked ${description} is not allowed: ${linked_path}"

    local special_path
    special_path="$(find "${tree_root}" ! -type f ! -type d ! -type l -print -quit)"
    [[ -z "${special_path}" ]] \
        || fail "Special ${description} is not allowed: ${special_path}"

    local directory physical
    while IFS= read -r -d '' directory; do
        physical="$(canonical_directory "${directory}")"
        case "${physical}/" in
            "${containment_root}/"*)
                ;;
            *)
                fail "${description} resolves outside its approved root: ${directory}"
                ;;
        esac
    done < <(find "${tree_root}" -type d -print0)
}

[[ -n "${package_name}" ]] || { echo "PACKAGE_NAME is required." >&2; exit 2; }
[[ -n "${package_version}" ]] || { echo "PACKAGE_VERSION is required." >&2; exit 2; }

if [[ ! "${package_name}" =~ ^[A-Za-z0-9_.-]+$ ]]; then
    echo "PACKAGE_NAME contains unsupported characters." >&2
    exit 2
fi
if [[ ! "${package_version}" =~ ^[0-9]+([.][0-9]+){2,3}([.-][0-9A-Za-z]+)*$ ]]; then
    echo "PACKAGE_VERSION must be an exact numeric NuGet version." >&2
    exit 2
fi

if [[ -L "${intermediate_directory}" ]]; then
    fail "Linked staging ancestor is not allowed: ${intermediate_directory}"
fi
if [[ -e "${intermediate_directory}" && ! -d "${intermediate_directory}" ]]; then
    fail "Staging ancestor is not a directory: ${intermediate_directory}"
fi
if [[ ! -d "${intermediate_directory}" ]]; then
    mkdir "${intermediate_directory}"
fi
require_exact_directory \
    "${intermediate_directory}" \
    "${project_root_physical}/Intermediate" \
    "staging ancestor"

if [[ -L "${output_directory}" ]]; then
    fail "Linked package cache is not allowed: ${output_directory}"
fi
if [[ -e "${output_directory}" && ! -d "${output_directory}" ]]; then
    fail "Package cache is not a directory: ${output_directory}"
fi
if [[ ! -d "${output_directory}" ]]; then
    mkdir "${output_directory}"
fi
require_exact_directory \
    "${output_directory}" \
    "${project_root_physical}/Intermediate/NuGetCache" \
    "package cache"
output_directory_physical="$(canonical_directory "${output_directory}")"

if [[ "${apply_package}" != true ]]; then
    [[ -n "${package_source}" ]] \
        || { echo "PACKAGE_SOURCE or FEED_NAME is required while staging." >&2; exit 2; }
    if [[ "${package_source}" == *$'\n'* || "${package_source}" == *$'\r'* ]]; then
        echo "PACKAGE_SOURCE must be a single-line value." >&2
        exit 2
    fi
    if ! command -v "${nuget_bin}" >/dev/null 2>&1; then
        echo "NuGet executable not found: ${nuget_bin}" >&2
        exit 1
    fi
    if [[ -e "${package_root}" || -L "${package_root}" ]]; then
        fail "Exact package version is already staged; review it or choose a different version: ${package_root}"
    fi

    incoming_directory="$(mktemp -d "${output_directory}/.incoming.XXXXXX")"
    incoming_directory="$(canonical_directory "${incoming_directory}")"
    cleanup_incoming() {
        if [[ -n "${incoming_directory:-}" && -d "${incoming_directory}" ]]; then
            if rmdir -- "${incoming_directory}" 2>/dev/null; then
                return
            fi
            echo "Retained non-empty failed stage for review: ${incoming_directory}" >&2
        fi
    }
    trap cleanup_incoming EXIT

    incoming_physical="${incoming_directory}"
    case "${incoming_physical}/" in
        "${output_directory_physical}/.incoming."*)
            ;;
        *)
            fail "Unique staging directory resolved outside the package cache."
            ;;
    esac

    nuget_args=(
        install "${package_name}"
        -Version "${package_version}"
        -OutputDirectory "${incoming_directory}"
        -PackageSaveMode nuspec
        -Source "${package_source}"
        -NoCache
        -DirectDownload
        -ForceEnglishOutput
        -NonInteractive
    )
    "${nuget_bin}" "${nuget_args[@]}"

    incoming_package_root="${incoming_directory}/${package_name}.${package_version}"
    incoming_package_physical="${incoming_physical}/${package_name}.${package_version}"
    require_exact_directory \
        "${incoming_package_root}" \
        "${incoming_package_physical}" \
        "downloaded package"
    package_root="${incoming_package_root}"
else
    expected_package_physical="${output_directory_physical}/${package_name}.${package_version}"
    require_exact_directory \
        "${package_root}" \
        "${expected_package_physical}" \
        "staged package"

    stage_marker="${package_root}/${stage_marker_name}"
    expected_marker="$(
        printf 'HORIZONUI_PACKAGE_STAGE_V1\npackage_name=%s\npackage_version=%s' \
            "${package_name}" "${package_version}"
    )"
    if [[ ! -f "${stage_marker}" || -L "${stage_marker}" ]]; then
        fail "Package is not a verified HorizonUI bootstrap stage: ${package_root}"
    fi
    actual_marker="$(<"${stage_marker}")"
    [[ "${actual_marker}" == "${expected_marker}" ]] \
        || fail "Staged package marker does not match the requested identity."
fi

package_root_physical="$(canonical_directory "${package_root}")"
root_source="${package_root}/Binaries/Win64"
plugin_source="${package_root}/Plugins/HorizonUIPlugin/Binaries/Win64"
root_target="${project_root}/Binaries/Win64"
plugin_target="${project_root}/Plugins/HorizonUIPlugin/Binaries/Win64"

for source_path in "${root_source}" "${plugin_source}"; do
    [[ -d "${source_path}" && ! -L "${source_path}" ]] \
        || fail "Required package payload is missing or linked: ${source_path#${package_root}/}"

    source_physical="$(canonical_directory "${source_path}")"
    case "${source_physical}/" in
        "${package_root_physical}/"*)
            ;;
        *)
            fail "Package payload resolves outside the exact package root: ${source_path}"
            ;;
    esac
    require_contained_tree "${source_path}" "${package_root_physical}" "package payload"
done

shopt -s dotglob nullglob
root_entries=("${root_source}"/*)
plugin_entries=("${plugin_source}"/*)
shopt -u dotglob nullglob
[[ ${#root_entries[@]} -gt 0 ]] \
    || fail "Approved package payload is empty: Binaries/Win64"
[[ ${#plugin_entries[@]} -gt 0 ]] \
    || fail "Approved package payload is empty: Plugins/HorizonUIPlugin/Binaries/Win64"

target_parents=(
    "${project_root}"
    "${project_root}/Binaries"
    "${project_root}/Plugins"
    "${project_root}/Plugins/HorizonUIPlugin"
    "${project_root}/Plugins/HorizonUIPlugin/Binaries"
)
for target_parent in "${target_parents[@]}"; do
    if [[ -L "${target_parent}" ]]; then
        fail "Linked project destination is not allowed: ${target_parent}"
    fi
    if [[ -e "${target_parent}" && ! -d "${target_parent}" ]]; then
        fail "Project destination ancestor is not a directory: ${target_parent}"
    fi
    if [[ -d "${target_parent}" ]]; then
        target_parent_physical="$(canonical_directory "${target_parent}")"
        case "${target_parent_physical}/" in
            "${project_root_physical}/"*)
                ;;
            *)
                fail "Project destination ancestor resolves outside the project: ${target_parent}"
                ;;
        esac
        [[ -w "${target_parent}" ]] \
            || fail "Project destination ancestor is not writable: ${target_parent}"
    fi
done

for target_path in "${root_target}" "${plugin_target}"; do
    if [[ -d "${target_path}" ]]; then
        require_contained_tree "${target_path}" "${project_root_physical}" "project destination"
        hardlinked_target="$(find "${target_path}" -type f -links +1 -print -quit)"
        [[ -z "${hardlinked_target}" ]] \
            || fail "Hard-linked project destination is not allowed: ${hardlinked_target}"
        [[ -w "${target_path}" ]] \
            || fail "Project destination is not writable: ${target_path}"
    elif [[ -e "${target_path}" || -L "${target_path}" ]]; then
        fail "Project destination is not a directory: ${target_path}"
    fi
done

if [[ "${apply_package}" != true ]]; then
    stage_marker="${package_root}/${stage_marker_name}"
    [[ ! -e "${stage_marker}" && ! -L "${stage_marker}" ]] \
        || fail "Package collides with the reserved stage marker: ${stage_marker_name}"
    printf 'HORIZONUI_PACKAGE_STAGE_V1\npackage_name=%s\npackage_version=%s\n' \
        "${package_name}" "${package_version}" > "${stage_marker}"

    incoming_package_root="${package_root}"
    package_root="${output_directory}/${package_name}.${package_version}"
    [[ ! -e "${package_root}" && ! -L "${package_root}" ]] \
        || fail "Exact package destination appeared during staging: ${package_root}"
    mv -- "${incoming_package_root}" "${package_root}"
    echo "Staged ${package_name} ${package_version} at ${package_root}"
    echo "Project unchanged. Review the staged payload, then re-run with --apply."
    exit 0
fi

mkdir -p "${root_target}" "${plugin_target}"
cp -R -P -- "${root_entries[@]}" "${root_target}/"
cp -R -P -- "${plugin_entries[@]}" "${plugin_target}/"

echo "Installed approved HorizonUI Win64 binary payloads for ${package_version}."
