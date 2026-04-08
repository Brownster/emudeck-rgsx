const state = {
  platforms: [],
  games: [],
  selectedPlatform: null,
  sources: [],
  storageTargets: [],
  selectedStorageTarget: "__default__",
  settings: {},
  browserPath: "/",
  browserTargetInputId: "roms-root",
  browserIncludeFiles: false,
  editingSourceId: "",
  downloadsTimer: null,
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok || !data.success) {
    throw new Error(data.error || `${response.status}`);
  }
  return data;
}

function showToast(message) {
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.textContent = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 3000);
}

async function loadSettings() {
  const data = await fetchJson("/api/settings");
  state.settings = data.settings || {};
  state.storageTargets = data.storage_targets?.targets || [];
  const selectedPath = state.settings.roms_root || data.storage_targets?.default_path || "";
  const targetSelect = document.getElementById("storage-target");
  const pathLabel = document.getElementById("storage-path");
  const romsInput = document.getElementById("roms-root");

  const options = [`<option value="__default__">Configured ROMs folder</option>`];
  for (const target of state.storageTargets) {
    options.push(`<option value="${escapeHtml(target.path)}">${escapeHtml(target.label)}</option>`);
  }
  targetSelect.innerHTML = options.join("");
  state.selectedStorageTarget = "__default__";
  pathLabel.textContent = selectedPath;
  romsInput.value = state.settings.roms_root || "";

  targetSelect.onchange = () => {
    state.selectedStorageTarget = targetSelect.value;
    pathLabel.textContent = targetSelect.value === "__default__"
      ? (romsInput.value || selectedPath)
      : targetSelect.value;
  };
}

async function loadSources() {
  const data = await fetchJson("/api/sources");
  state.sources = data.sources || [];
  renderSources();
}

async function loadCatalogStatus() {
  const data = await fetchJson("/api/catalog/status");
  const status = document.getElementById("catalog-status");
  const ready = (data.sources || []).filter((source) => source.available).length;
  const total = (data.sources || []).length;
  if (!total) {
    status.textContent = "No sources configured.";
    return;
  }
  status.textContent = ready
    ? `Ready • ${ready}/${total} sources have synced catalogs`
    : "Catalog missing. Sync sources to populate systems_list.json and games/*.json.";
}

function renderSources() {
  const list = document.getElementById("sources");
  if (!state.sources.length) {
    list.innerHTML = `<p class="muted">No sources configured.</p>`;
    return;
  }

  list.innerHTML = state.sources.map((source) => `
    <div class="source-item">
      <div class="row">
        <strong>${escapeHtml(source.name)}</strong>
        <span class="muted">${escapeHtml(source.kind)}</span>
      </div>
      <p class="muted">${escapeHtml(source.location || "")}</p>
      <p class="muted">Status: ${escapeHtml(source.last_sync_status || "never")}</p>
      <div class="source-actions">
        <button class="secondary" data-sync-source="${escapeHtml(source.id)}">Sync</button>
        <button class="secondary" data-download-systems="${escapeHtml(source.id)}">Platforms JSON</button>
        <button class="secondary" data-edit-source="${escapeHtml(source.id)}">Edit</button>
        ${source.id === "rgsx" ? "" : `<button class="ghost" data-delete-source="${escapeHtml(source.id)}">Remove</button>`}
      </div>
    </div>
  `).join("");

  list.querySelectorAll("[data-sync-source]").forEach((button) => {
    button.onclick = () => syncCatalog(button.dataset.syncSource);
  });
  list.querySelectorAll("[data-download-systems]").forEach((button) => {
    button.onclick = () => downloadSystemsList(button.dataset.downloadSystems);
  });
  list.querySelectorAll("[data-edit-source]").forEach((button) => {
    button.onclick = () => openSourceDialog(state.sources.find((source) => source.id === button.dataset.editSource));
  });
  list.querySelectorAll("[data-delete-source]").forEach((button) => {
    button.onclick = () => deleteSource(button.dataset.deleteSource);
  });
}

function renderPlatforms() {
  const list = document.getElementById("platforms");
  const filter = document.getElementById("platform-filter").value.toLowerCase();
  const platforms = state.platforms.filter((platform) =>
    platform.platform_name.toLowerCase().includes(filter) || platform.folder.toLowerCase().includes(filter)
  );
  list.innerHTML = platforms.map((platform) => `
    <button class="card ${state.selectedPlatform?.id === platform.id ? "active" : ""}" data-platform="${escapeHtml(platform.id)}">
      <strong>${escapeHtml(platform.platform_name)}</strong>
      <p class="muted">${platform.games_count} entries</p>
      <p class="muted">${escapeHtml(platform.folder || "")} • ${platform.source_count} source${platform.source_count === 1 ? "" : "s"}</p>
    </button>
  `).join("");

  list.querySelectorAll("[data-platform]").forEach((button) => {
    button.onclick = () => selectPlatform(button.dataset.platform);
  });
}

function renderGames() {
  const title = document.getElementById("games-title");
  const count = document.getElementById("games-count");
  const list = document.getElementById("games-list");
  const platformDownloads = document.getElementById("platform-downloads");
  const filter = document.getElementById("game-filter").value.toLowerCase();

  if (!state.selectedPlatform) {
    title.textContent = "Select a platform";
    count.textContent = "";
    list.innerHTML = "";
    platformDownloads.innerHTML = "";
    return;
  }

  const games = state.games.filter((game) => game.name.toLowerCase().includes(filter));
  title.textContent = state.selectedPlatform.platform_name;
  count.textContent = `${games.length} merged titles`;
  platformDownloads.innerHTML = state.selectedPlatform.source_ids.map((sourceId, index) => `
    <button class="secondary" data-download-gamelist="${escapeHtml(sourceId)}">${escapeHtml(state.selectedPlatform.source_names[index] || sourceId)} JSON</button>
  `).join("");
  list.innerHTML = games.map((game) => `
    <div class="game-row">
      <div>
        <h3>${escapeHtml(game.name)}</h3>
        <p class="size">${escapeHtml(game.size || "")}</p>
        <p class="muted">${game.variant_count > 1 ? `${game.variant_count} variants • ${escapeHtml(game.source_names.join(", "))}` : escapeHtml(game.variants[0]?.source_name || "")}</p>
      </div>
      <div class="game-actions">
        <button class="primary" data-download="${escapeHtml(game.id)}">${game.variant_count > 1 ? "Choose Source" : "Download"}</button>
      </div>
    </div>
  `).join("");

  list.querySelectorAll("[data-download]").forEach((button) => {
    button.onclick = () => {
      const game = games.find((item) => item.id === button.dataset.download);
      if (game) {
        startDownload(game);
      }
    };
  });
  platformDownloads.querySelectorAll("[data-download-gamelist]").forEach((button) => {
    button.onclick = () => downloadGameList(button.dataset.downloadGamelist, state.selectedPlatform.id);
  });
}

async function loadPlatforms() {
  const data = await fetchJson("/api/platforms");
  state.platforms = data.platforms || [];
  if (state.selectedPlatform) {
    state.selectedPlatform = state.platforms.find((item) => item.id === state.selectedPlatform.id) || null;
  }
  renderPlatforms();
}

async function selectPlatform(platformId) {
  state.selectedPlatform = state.platforms.find((item) => item.id === platformId) || null;
  renderPlatforms();
  const data = await fetchJson(`/api/games/${encodeURIComponent(platformId)}`);
  state.games = data.games || [];
  renderGames();
}

async function startDownload(game) {
  if (!game.variants?.length) {
    showToast("No downloadable variants for this title");
    return;
  }
  if (game.variants.length > 1) {
    openVariantDialog(game);
    return;
  }
  await downloadVariant(game, game.variants[0]);
}

async function downloadVariant(game, variant) {
  const romsRoot = state.selectedStorageTarget === "__default__" ? "" : state.selectedStorageTarget;
  const result = await fetchJson("/api/download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      platform_id: state.selectedPlatform.id,
      game_name: game.name,
      variant,
      roms_root: romsRoot,
    }),
  });
  document.getElementById("variant-dialog").close();
  showToast(`Downloading ${game.name} from ${variant.source_name}`);
  renderDownloads(result.download ? [result.download, ...await currentDownloads()] : await currentDownloads());
}

function openVariantDialog(game) {
  const dialog = document.getElementById("variant-dialog");
  document.getElementById("variant-title").textContent = `${game.name} has ${game.variants.length} compatible source variants`;
  const list = document.getElementById("variant-list");
  list.innerHTML = game.variants.map((variant, index) => `
    <button type="button" class="browser-entry variant-entry" data-variant-index="${index}">
      <strong>${escapeHtml(variant.source_name)}</strong>
      <span class="muted">${escapeHtml(variant.platform_name)}</span>
      <span class="muted">${escapeHtml(variant.size || "")}</span>
    </button>
  `).join("");
  list.querySelectorAll("[data-variant-index]").forEach((button) => {
    button.onclick = () => downloadVariant(game, game.variants[Number(button.dataset.variantIndex)]);
  });
  dialog.showModal();
}

async function currentDownloads() {
  const data = await fetchJson("/api/downloads");
  return data.downloads || [];
}

function downloadSystemsList(sourceId) {
  window.location.href = `/api/source-files/${encodeURIComponent(sourceId)}/systems_list.json`;
}

function downloadGameList(sourceId, platformId) {
  window.location.href = `/api/source-files/${encodeURIComponent(sourceId)}/games/${encodeURIComponent(platformId)}.json`;
}

function renderDownloads(downloads) {
  const list = document.getElementById("downloads");
  if (!downloads.length) {
    list.innerHTML = `<p class="muted">No downloads yet.</p>`;
    return;
  }
  list.innerHTML = downloads.map((download) => `
    <div class="download-item">
      <strong>${escapeHtml(download.game_name)}</strong>
      <p class="muted">${escapeHtml(download.status)} • ${escapeHtml(download.source_name || "Unknown source")}</p>
      <p class="muted">${escapeHtml(download.destination_dir)}</p>
      <div class="progress"><span style="width:${Math.min(download.progress || 0, 100)}%"></span></div>
    </div>
  `).join("");
}

async function pollDownloads() {
  renderDownloads(await currentDownloads());
}

async function syncCatalog(sourceId = "") {
  const globalButton = document.getElementById("sync-button");
  globalButton.disabled = true;
  globalButton.textContent = sourceId ? "Syncing source…" : "Syncing…";
  try {
    const payload = sourceId ? { source_id: sourceId } : {};
    const result = await fetchJson("/api/catalog/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    showToast(`Synced ${result.sources_synced.length} source${result.sources_synced.length === 1 ? "" : "s"}`);
    await refreshCatalog();
  } finally {
    globalButton.disabled = false;
    globalButton.textContent = "Sync";
  }
}

async function refreshCatalog() {
  await loadSources();
  await loadCatalogStatus();
  await loadPlatforms();
  if (state.selectedPlatform) {
    await selectPlatform(state.selectedPlatform.id);
  }
}

async function saveSettings() {
  const romsRoot = document.getElementById("roms-root").value.trim();
  const settings = {
    ...state.settings,
    roms_root: romsRoot,
  };
  const data = await fetchJson("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ settings }),
  });
  state.settings = data.settings || settings;
  await loadSettings();
  showToast("Settings saved");
}

async function openBrowser(path = "", targetInputId = "roms-root", includeFiles = false) {
  state.browserTargetInputId = targetInputId;
  state.browserIncludeFiles = includeFiles;
  const dialog = document.getElementById("browser-dialog");
  const data = await fetchJson(`/api/browse-directories?path=${encodeURIComponent(path)}&include_files=${includeFiles ? "1" : "0"}`);
  state.browserPath = data.current_path;
  document.getElementById("browser-path").textContent = data.current_path;
  const list = document.getElementById("browser-directories");
  list.innerHTML = [
    ...data.directories.map((entry) => `
    <button type="button" class="browser-entry" data-path="${escapeHtml(entry.path)}">${escapeHtml(entry.name)}</button>
  `),
    ...(data.files || []).map((entry) => `
    <button type="button" class="browser-entry" data-file-path="${escapeHtml(entry.path)}">${escapeHtml(entry.name)}</button>
  `),
  ].join("");
  list.querySelectorAll("[data-path]").forEach((button) => {
    button.onclick = () => openBrowser(button.dataset.path, targetInputId, includeFiles);
  });
  list.querySelectorAll("[data-file-path]").forEach((button) => {
    button.onclick = () => {
      document.getElementById(state.browserTargetInputId).value = button.dataset.filePath;
      dialog.close();
    };
  });
  document.getElementById("browser-up").onclick = () => openBrowser(data.parent_path || "/", targetInputId, includeFiles);
  document.getElementById("browser-select").onclick = () => {
    document.getElementById(state.browserTargetInputId).value = state.browserPath;
    dialog.close();
  };
  dialog.showModal();
}

function syncSourceDialogKind() {
  const kind = document.getElementById("source-kind").value;
  const browseButton = document.getElementById("browse-source");
  const input = document.getElementById("source-location");
  const browsable = kind === "directory" || kind === "zip_file";
  browseButton.hidden = !browsable;
  if (kind === "directory") {
    input.placeholder = "/path/to/extracted/catalog";
    return;
  }
  if (kind === "zip_file") {
    input.placeholder = "/path/to/games.zip";
    return;
  }
  input.placeholder = "https://example.com/games.zip";
}

function openSourceDialog(source = null) {
  state.editingSourceId = source?.id || "";
  document.getElementById("source-dialog-title").textContent = source ? "Edit Source" : "Add Source";
  document.getElementById("source-name").value = source?.name || "";
  document.getElementById("source-kind").value = source?.kind === "rgsx_default" ? "zip_url" : (source?.kind || "zip_url");
  document.getElementById("source-location").value = source?.location || "";
  syncSourceDialogKind();
  document.getElementById("source-dialog").showModal();
}

async function saveSource() {
  const name = document.getElementById("source-name").value.trim();
  const kind = document.getElementById("source-kind").value;
  const location = document.getElementById("source-location").value.trim();
  if (!name || !location) {
    showToast("Source name and location are required");
    return;
  }
  await fetchJson("/api/sources", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      source: {
        id: state.editingSourceId || undefined,
        name,
        kind,
        location,
        enabled: true,
      },
    }),
  });
  document.getElementById("source-dialog").close();
  await loadSources();
  await loadCatalogStatus();
  showToast("Source saved");
}

async function deleteSource(sourceId) {
  await fetchJson("/api/sources/delete", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source_id: sourceId }),
  });
  if (state.selectedPlatform && !state.platforms.find((platform) => platform.source_ids.includes(sourceId))) {
    state.selectedPlatform = null;
    state.games = [];
  }
  await refreshCatalog();
  showToast("Source removed");
}

async function init() {
  await loadSettings();
  await loadSources();
  await loadCatalogStatus();
  await loadPlatforms();
  await pollDownloads();

  document.getElementById("platform-filter").oninput = renderPlatforms;
  document.getElementById("game-filter").oninput = renderGames;
  document.getElementById("sync-button").onclick = () => syncCatalog();
  document.getElementById("save-settings").onclick = saveSettings;
  document.getElementById("browse-root").onclick = () => openBrowser(document.getElementById("roms-root").value || "/", "roms-root", false);
  document.getElementById("add-source").onclick = () => openSourceDialog();
  document.getElementById("save-source").onclick = saveSource;
  document.getElementById("source-kind").onchange = syncSourceDialogKind;
  document.getElementById("browse-source").onclick = () => {
    const kind = document.getElementById("source-kind").value;
    openBrowser(document.getElementById("source-location").value || "/", "source-location", kind === "zip_file");
  };

  state.downloadsTimer = window.setInterval(pollDownloads, 1500);

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
}

window.addEventListener("DOMContentLoaded", () => {
  init().catch((error) => showToast(error.message || String(error)));
});
