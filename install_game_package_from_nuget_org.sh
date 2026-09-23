#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

package_version="${PACKAGE_VERSION:-}"
apply_args=()
for argument in "$@"; do
    case "${argument}" in
        --apply)
            [[ ${#apply_args[@]} -eq 0 ]] || {
                echo "--apply may be specified only once." >&2
                exit 2
            }
            apply_args=(--apply)
            ;;
        -*)
            echo "Unknown argument: ${argument}" >&2
            exit 2
            ;;
        *)
            [[ -z "${positional_version:-}" ]] || {
                echo "Usage: $0 <exact-package-version> [--apply]" >&2
                exit 2
            }
            positional_version="${argument}"
            ;;
    esac
done
if [[ -n "${positional_version:-}" ]]; then
    package_version="${positional_version}"
fi
if [[ -z "${package_version}" ]]; then
    echo "An exact HorizonUIPluginDemo package version is required." >&2
    echo "Usage: $0 <exact-package-version> [--apply]" >&2
    exit 2
fi

exec bash "${repo_root}/.nuget/install_game_package_from_nuget_org.sh" \
    "${package_version}" "${apply_args[@]}"
