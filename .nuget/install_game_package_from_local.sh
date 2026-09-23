#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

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
    exit 2
fi

export PACKAGE_NAME='HorizonUIPluginDemo'
export PACKAGE_VERSION="${package_version}"
export PACKAGE_SOURCE="${PACKAGE_SOURCE:-${FEED_NAME:-https://nexus.horizonia.vpnplus.to/repository/nuget-hosted/}}"

exec bash "${script_dir}/install_game_package.sh" "${apply_args[@]}"
