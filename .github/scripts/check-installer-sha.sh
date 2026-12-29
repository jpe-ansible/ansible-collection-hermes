#!/usr/bin/env bash
# Assert every checksum-verified installer pin matches its pinned version.
#
# Renovate proposes version strings but cannot compute a checksum, so a bumped
# version arrives beside a stale sha256. The role treats that as a tamper guard
# and fails the converge — but by then the broken update has already merged.
# This runs on every pull request so the mismatch is caught while it is still a
# reviewable diff.
#
#   --fix [base]  rewrite the sha of a pin whose version differs from the commit
#                 where this branch left base (default origin/main); used on
#                 Renovate branches
#   (none)        verify only
#
# Any other mismatch exits non-zero in both modes: other bytes under an
# unchanged version are a changed upstream artifact, never a stale checksum.
#
# Adding a pin: append a row to PINS. Fields are
#   <defaults file>|<version var>|<sha var>|<url template with %s for version>
set -o errexit
set -o nounset
set -o pipefail

FIX=0
if [[ "${1:-}" == "--fix" ]]; then
  FIX=1
  BASE=$(git merge-base "${2:-origin/main}" HEAD)
fi

# Deliberately not a YAML parse: these values are plain scalars, and a yaml
# dependency in a gate that must run everywhere is not worth it.
read_version() { sed -nE "s/^$1: *[\"']?([^\"'[:space:]#]+).*/\1/p" | head -1; }
read_sha() { sed -nE "s/^$1: *[\"']?([0-9a-f]{64})([^0-9a-f].*)?\$/\1/p" | head -1; }

# The URL template's %s is filled with the VERSION as stored, so a pin whose
# upstream ref carries a prefix puts that prefix in the template — the variable
# itself stays bare so a version bump can write it cleanly.
readonly PINS=(
  "roles/hermes_agent/defaults/main/10-installer-and-bundles.yml|hermes_agent_version|hermes_agent_installer_sha256|https://api.github.com/repos/NousResearch/hermes-agent/contents/scripts/install.sh?ref=v%s"
  "roles/hermes_agent/defaults/main/155-plugins.yml|hermes_agent_hindsight_plugin_revision|hermes_agent_hindsight_plugin_archive_sha256|https://codeload.github.com/vectorize-io/hindsight/tar.gz/%s"
)

# One workdir for the whole run, removed once. A trap set inside the loop would
# be overwritten each iteration, leaking every downloaded file but the last.
workdir=$(mktemp -d)
# shellcheck disable=SC2064 # expand workdir now, at trap-set time
trap "rm -rf '$workdir'" EXIT

fail=0

# Authenticated requests get their own rate-limit quota; anonymous fetches from
# shared runners are throttled with 429. Local runs without a token stay anonymous.
auth=()
[[ -n "${GITHUB_TOKEN:-}" ]] && auth=(-H "Authorization: Bearer ${GITHUB_TOKEN}")

for pin in "${PINS[@]}"; do
  IFS='|' read -r file version_var sha_var url_tmpl <<<"$pin"

  if [[ ! -f "$file" ]]; then
    echo "FAIL ${file}: no such file — did the role's defaults layout change?" >&2
    fail=1
    continue
  fi

  version=$(read_version "$version_var" < "$file")
  pinned=$(read_sha "$sha_var" < "$file")

  if [[ -z "$version" || -z "$pinned" ]]; then
    echo "FAIL ${file}: could not read ${version_var} and/or ${sha_var}" >&2
    fail=1
    continue
  fi

  # shellcheck disable=SC2059 # url_tmpl is a trusted format string from PINS
  url=$(printf "$url_tmpl" "$version")

  # Downloaded to a file, never through a shell variable: command substitution
  # strips trailing newlines, so `$(curl ...)` hashes different bytes than the
  # server sent and every check fails with a plausible-looking mismatch.
  tmp="${workdir}/$(basename "$file").installer"
  accept=()
  [[ "$url" == https://api.github.com/* ]] && accept=(-H 'Accept: application/vnd.github.raw')
  request_auth=()
  [[ "$url" == https://api.github.com/* ]] && request_auth=(${auth[@]+"${auth[@]}"})

  if ! http_code=$(curl -fsS ${request_auth[@]+"${request_auth[@]}"} ${accept[@]+"${accept[@]}"} --max-time 30 --retry 4 --retry-delay 20 -w '%{http_code}' -o "$tmp" "$url") || [[ "$http_code" != 200 ]]; then
    echo "FAIL ${version_var}=${version}: cannot fetch ${url}" >&2
    echo "     A version whose installer does not exist is not a version to pin." >&2
    fail=1
    continue
  fi

  actual=$(shasum -a 256 "$tmp" | cut -d' ' -f1)

  if [[ "$actual" == "$pinned" ]]; then
    echo "OK   ${version_var}=${version} sha matches"
    continue
  fi

  # An unreadable base version counts as not moved, so the pin fails below.
  base_version=""
  if (( FIX )); then
    base_version=$(git show "${BASE}:${file}" | read_version "$version_var") || base_version=""
  fi

  if [[ -n "$base_version" && "$base_version" != "$version" ]]; then
    sed -i.bak -E "s/^(${sha_var}: *[\"']?)[0-9a-f]{64}/\1${actual}/" "$file" && rm -f "${file}.bak"
    echo "FIXED ${version_var}=${version} sha ${pinned:0:12}... -> ${actual:0:12}..."
  else
    echo "FAIL ${version_var}=${version} sha MISMATCH" >&2
    echo "     pinned:   ${pinned}" >&2
    echo "     computed: ${actual}" >&2
    echo "     If this branch moved the version, run:" >&2
    echo "       .github/scripts/check-installer-sha.sh --fix" >&2
    echo "     If it did not, upstream changed the artifact: do not update the checksum." >&2
    fail=1
  fi
done

exit "$fail"
