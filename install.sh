#!/usr/bin/env bash
set -Eeuo pipefail

readonly REPO_SLUG="${EMUDECK_RGSX_REPO:-Brownster/emudeck-rgsx}"
readonly REPO_REF="${EMUDECK_RGSX_REF:-main}"
readonly APP_ROOT="${HOME}/.local/share/emudeck-rgsx"
readonly RELEASES_DIR="${APP_ROOT}/releases"
readonly CURRENT_LINK="${APP_ROOT}/current"
readonly CONFIG_DIR="${HOME}/.config/emudeck-rgsx"
readonly BIN_DIR="${HOME}/.local/bin"
readonly APPS_DIR="${HOME}/.local/share/applications"
readonly TMP_DIR="$(mktemp -d)"

cleanup() {
  rm -rf "${TMP_DIR}"
}

trap cleanup EXIT

require_cmd() {
  local cmd="${1}"
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    printf 'Missing required command: %s\n' "${cmd}" >&2
    exit 1
  fi
}

main() {
  require_cmd curl
  require_cmd tar
  require_cmd python3

  mkdir -p "${RELEASES_DIR}" "${CONFIG_DIR}" "${BIN_DIR}" "${APPS_DIR}"

  local archive_url="https://github.com/${REPO_SLUG}/archive/refs/heads/${REPO_REF}.tar.gz"
  local archive_path="${TMP_DIR}/source.tar.gz"
  local extracted_dir="${TMP_DIR}/emudeck-rgsx-src"
  local stamp
  local release_dir

  stamp="$(date +%Y%m%d%H%M%S)"
  release_dir="${RELEASES_DIR}/${REPO_REF}-${stamp}"

  printf 'Downloading %s\n' "${archive_url}"
  curl -fsSL "${archive_url}" -o "${archive_path}"

  mkdir -p "${extracted_dir}"
  tar -xzf "${archive_path}" -C "${extracted_dir}"
  cp -R "${extracted_dir}/emudeck-rgsx-${REPO_REF}" "${release_dir}"

  printf 'Creating runtime environment in %s\n' "${release_dir}"
  python3 -m venv "${release_dir}/.venv"
  "${release_dir}/.venv/bin/pip" install --upgrade pip setuptools wheel >/dev/null
  "${release_dir}/.venv/bin/pip" install "${release_dir}" >/dev/null

  ln -sfn "${release_dir}" "${CURRENT_LINK}"

  cat > "${BIN_DIR}/emudeck-rgsx" <<'EOF'
#!/usr/bin/env bash
set -Eeuo pipefail
exec "${HOME}/.local/share/emudeck-rgsx/current/.venv/bin/emudeck-rgsx" "$@"
EOF
  chmod +x "${BIN_DIR}/emudeck-rgsx"

  cat > "${APPS_DIR}/emudeck-rgsx.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=EmuDeck RGSX
Comment=Local RGSX-compatible downloader for Steam Deck Desktop Mode
Exec=${BIN_DIR}/emudeck-rgsx run
Icon=${CURRENT_LINK}/emudeck_rgsx/static/icon.svg
Terminal=false
Categories=Game;Utility;
StartupNotify=true
EOF

  printf 'Installed EmuDeck RGSX\n'
  printf '  app:    %s\n' "${CURRENT_LINK}"
  printf '  config: %s\n' "${CONFIG_DIR}"
  printf '  bin:    %s/emudeck-rgsx\n' "${BIN_DIR}"
  printf 'Run with: emudeck-rgsx run\n'
}

main "$@"

