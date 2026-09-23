#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
project_root="$(cd "${script_dir}/.." && pwd)"
build_base_dir="${project_root}/Build/Base"

usage() {
    cat <<'EOF'
Usage: pack_and_init_game_package_to_local.sh [--publish]

Packages the validated UGS staging directory through the maintained Build/Base
Pixi task. Publication is disabled by default and requires --publish plus an
externally supplied NuGet source and API key.
EOF
}

publish=false
if [[ $# -gt 1 ]]; then
    echo "Only one option is supported." >&2
    usage >&2
    exit 2
fi

case "${1:-}" in
    "")
        ;;
    --publish)
        publish=true
        ;;
    -h|--help)
        usage
        exit 0
        ;;
    *)
        echo "Unknown argument." >&2
        usage >&2
        exit 2
        ;;
esac

if [[ "${publish}" == "true" ]]; then
    if [[ -z "${UGS_NUGET_SOURCE:-${NUGET_SOURCE:-${FEED_NAME:-}}}" ]]; then
        echo "Publishing requires UGS_NUGET_SOURCE, NUGET_SOURCE, or FEED_NAME." >&2
        exit 2
    fi
    if [[ -z "${UGS_NUGET_API_KEY:-${NUGET_API_KEY:-}}" ]]; then
        echo "Publishing requires UGS_NUGET_API_KEY or NUGET_API_KEY from an approved secret provider." >&2
        exit 2
    fi
fi

if [[ ! -f "${build_base_dir}/pixi.toml" ]]; then
    echo "Build/Base is not initialized. Run git submodule update --init Build/Base." >&2
    exit 2
fi

if ! command -v pixi >/dev/null 2>&1; then
    echo "pixi is required. Install it separately, then retry." >&2
    exit 2
fi

# Preserve supported legacy overrides while routing all work through the
# maintained staging-only UGS implementation.
if [[ -n "${OUTPUT_DIRECTORY:-}" && -z "${UGS_NUGET_OUTPUT_DIR:-}" ]]; then
    export UGS_NUGET_OUTPUT_DIR="${OUTPUT_DIRECTORY}"
fi
if [[ -n "${NUGET_BIN:-}" && -z "${UGS_NUGET_EXE:-}" ]]; then
    export UGS_NUGET_EXE="${NUGET_BIN}"
fi

(
    cd "${build_base_dir}"
    echo "[legacy-nuget] Packaging via the maintained staged UGS task."
    pixi run package-ugs-nuget

    if [[ "${publish}" == "true" ]]; then
        echo "[legacy-nuget] Publishing via the maintained UGS task."
        pixi run publish-ugs-nuget
    fi
)
