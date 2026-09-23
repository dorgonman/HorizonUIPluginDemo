#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${script_dir}/../../../.." && pwd)"
source_entrypoint="${repo_root}/.nuget/pack_and_init_game_package_to_local.sh"

fail() {
    echo "[legacy-nuget-security] FAIL: $*" >&2
    exit 1
}

assert_call_count() {
    local expected="$1"
    local call_log="$2"
    local actual
    actual="$(wc -l < "${call_log}" | tr -d '[:space:]')"
    [[ "${actual}" == "${expected}" ]] || fail "expected ${expected} Pixi calls, got ${actual}"
}

assert_call() {
    local expected="$1"
    local line_number="$2"
    local call_log="$3"
    local actual
    actual="$(sed -n "${line_number}p" "${call_log}")"
    [[ "${actual}" == "${expected}" ]] || fail "expected Pixi call '${expected}', got '${actual}'"
}

[[ -f "${source_entrypoint}" ]] || fail "missing legacy entrypoint"
grep -Fq -- '-BasePath "${prebuilt_stage_dir}"' "${repo_root}/Build/Script/common.sh" \
    || fail "maintained UGS pack path is not staging-bound"
if grep -Eq '(^|[[:space:]])eval([[:space:]]|$)' "${source_entrypoint}"; then
    fail "legacy entrypoint must not use eval"
fi
if grep -Eq '(^|[[:space:]])([^#[:space:]]*/)?nuget([.]exe)?[[:space:]]+(pack|push)([[:space:]]|$)' "${source_entrypoint}"; then
    fail "legacy entrypoint must not invoke NuGet pack or push directly"
fi

temp_root="$(mktemp -d)"
trap 'rm -rf -- "${temp_root}"' EXIT

fixture_root="${temp_root}/project"
fake_bin="${temp_root}/bin"
call_log="${temp_root}/pixi-calls.log"
mkdir -p "${fixture_root}/.nuget" "${fixture_root}/Build/Base" "${fake_bin}"
cp "${source_entrypoint}" "${fixture_root}/.nuget/pack_and_init_game_package_to_local.sh"
printf '[workspace]\nname = "fixture"\n' > "${fixture_root}/Build/Base/pixi.toml"
printf '%s\n' \
    '#!/usr/bin/env bash' \
    'set -euo pipefail' \
    'printf "%s\n" "$*" >> "${PIXI_CALL_LOG:?}"' \
    > "${fake_bin}/pixi"
chmod +x "${fake_bin}/pixi"

: > "${call_log}"
PATH="${fake_bin}:${PATH}" PIXI_CALL_LOG="${call_log}" \
    bash "${fixture_root}/.nuget/pack_and_init_game_package_to_local.sh" \
    > "${temp_root}/pack.stdout" 2> "${temp_root}/pack.stderr"
assert_call_count 1 "${call_log}"
assert_call 'run package-ugs-nuget' 1 "${call_log}"

: > "${call_log}"
publish_key='test-placeholder'
PATH="${fake_bin}:${PATH}" PIXI_CALL_LOG="${call_log}" \
    UGS_NUGET_SOURCE='offline-feed' \
    UGS_NUGET_API_KEY="${publish_key}" \
    bash "${fixture_root}/.nuget/pack_and_init_game_package_to_local.sh" --publish \
    > "${temp_root}/publish.stdout" 2> "${temp_root}/publish.stderr"
assert_call_count 2 "${call_log}"
assert_call 'run package-ugs-nuget' 1 "${call_log}"
assert_call 'run publish-ugs-nuget' 2 "${call_log}"
if grep -Fq -- "${publish_key}" "${temp_root}/publish.stdout" "${temp_root}/publish.stderr"; then
    fail "publish credential reached command output"
fi

: > "${call_log}"
if env -u UGS_NUGET_SOURCE -u NUGET_SOURCE -u FEED_NAME \
    PATH="${fake_bin}:${PATH}" PIXI_CALL_LOG="${call_log}" \
    UGS_NUGET_API_KEY="${publish_key}" \
    bash "${fixture_root}/.nuget/pack_and_init_game_package_to_local.sh" --publish \
    > "${temp_root}/missing-source.stdout" 2> "${temp_root}/missing-source.stderr"; then
    fail "publish unexpectedly accepted a missing source"
fi
assert_call_count 0 "${call_log}"

: > "${call_log}"
if env -u UGS_NUGET_API_KEY -u NUGET_API_KEY \
    PATH="${fake_bin}:${PATH}" PIXI_CALL_LOG="${call_log}" \
    UGS_NUGET_SOURCE='offline-feed' \
    bash "${fixture_root}/.nuget/pack_and_init_game_package_to_local.sh" --publish \
    > "${temp_root}/missing-key.stdout" 2> "${temp_root}/missing-key.stderr"; then
    fail "publish unexpectedly accepted a missing credential"
fi
assert_call_count 0 "${call_log}"

: > "${call_log}"
if PATH="${fake_bin}:${PATH}" PIXI_CALL_LOG="${call_log}" \
    bash "${fixture_root}/.nuget/pack_and_init_game_package_to_local.sh" --unknown \
    > "${temp_root}/unknown.stdout" 2> "${temp_root}/unknown.stderr"; then
    fail "unknown argument unexpectedly succeeded"
fi
assert_call_count 0 "${call_log}"

: > "${call_log}"
if PATH="${fake_bin}:${PATH}" PIXI_CALL_LOG="${call_log}" \
    bash "${fixture_root}/.nuget/pack_and_init_game_package_to_local.sh" --help extra \
    > "${temp_root}/extra.stdout" 2> "${temp_root}/extra.stderr"; then
    fail "multiple arguments unexpectedly succeeded"
fi
assert_call_count 0 "${call_log}"

echo "[legacy-nuget-security] PASS"
