// Admin dashboard: overview statistics, catalog management (titles, seasons
// and episodes, video assets) and user management. All data goes through
// /api/admin/*; the server enforces the admin role on every call.
import { CATALOG, GENRES, RATINGS, getTitle, loadCatalog } from "../catalog.js";
import { $, $$, html, raw, toast } from "../dom.js";
import { account, api } from "../store.js";

const TABS = [
  ["overview", "Overview"],
  ["titles", "Titles"],
  ["media", "Videos"],
  ["users", "Users"],
];

let tab = "overview";

const fmtBytes = (n) =>
  n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${(n / 1e6).toFixed(1)} MB`;
const fmtDuration = (s) =>
  s
    ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`
    : "—";

function fail(error) {
  toast(error.message || "Something went wrong");
}

// ---- Overview -----------------------------------------------------------------

async function renderOverview(panel) {
  const stats = await api("/api/admin/stats");
  const cards = [
    ["Members", stats.users],
    ["Profiles", stats.profiles],
    ["Titles", stats.titles],
    ["Episodes", stats.episodes],
    ["Videos", stats.assets],
    ["Plays", stats.plays],
    ["Active sessions", stats.activeSessions],
  ];
  const maxDaily = Math.max(1, ...stats.daily.map((d) => d.plays));
  panel.innerHTML = html`<div class="stat-grid">
      ${cards.map(([label, value]) => html`<div class="stat-card"><span>${label}</span><strong data-stat="${label}">${value}</strong></div>`)}
    </div>
    <div class="admin-columns">
      <section class="account-card">
        <h2>Most watched</h2>
        ${raw(stats.top.length ? "" : '<p class="muted">No plays yet.</p>')}
        <ol class="admin-top">
          ${stats.top.map((t) => html`<li><span>${t.name}</span><span class="muted">${t.plays} plays</span></li>`)}
        </ol>
      </section>
      <section class="account-card">
        <h2>Plays, last 7 days</h2>
        <div class="bar-chart" role="img" aria-label="Plays per day">
          ${stats.daily.map(
            (d) =>
              html`<div
                class="bar"
                style="--h:${(d.plays / maxDaily) * 100}%"
                title="${d.day}: ${d.plays}"
              >
                <span>${d.plays}</span><em>${d.day.slice(5)}</em>
              </div>`,
          )}
        </div>
        <h2>Plans</h2>
        <ul class="admin-top">
          ${stats.plans.map((p) => html`<li><span>${p.plan}</span><span class="muted">${p.n}</span></li>`)}
        </ul>
      </section>
    </div>`;
}

// ---- Titles -------------------------------------------------------------------

function titleRows(filter) {
  const q = filter.trim().toLowerCase();
  return CATALOG.filter((t) => !q || t.name.toLowerCase().includes(q))
    .sort((a, b) => a.name.localeCompare(b.name))
    .map(
      (t) =>
        html`<tr>
          <td>${t.name}</td>
          <td>${t.kind}</td>
          <td>${t.genres.join(", ")}</td>
          <td><span class="rating-box">${t.rating}</span></td>
          <td>${t.year}</td>
          <td>
            ${t.kind === "series" ? `${t.episodes.length} eps` : t.asset ? "video" : "—"}
          </td>
          <td class="row-actions">
            <button class="btn btn-outline btn-sm" data-edit="${t.id}">
              Edit
            </button>
            <button class="btn btn-danger btn-sm" data-delete="${t.id}">
              Delete
            </button>
          </td>
        </tr>`,
    );
}

async function renderTitles(panel) {
  panel.innerHTML = html`<div class="admin-toolbar">
      <input
        type="search"
        class="admin-filter"
        placeholder="Filter titles"
        aria-label="Filter titles"
      />
      <button class="btn btn-accent" data-new-title>+ New title</button>
    </div>
    <div class="table-wrap">
      <table class="admin-table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Type</th>
            <th>Genres</th>
            <th>Rating</th>
            <th>Year</th>
            <th>Video</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          ${titleRows("")}
        </tbody>
      </table>
    </div>`;
  const body = $("tbody", panel);
  const bindRowsActions = () => {
    for (const b of $$("[data-edit]", body)) {
      b.addEventListener("click", () =>
        openTitleEditor(panel, getTitle(b.dataset.edit)),
      );
    }
    for (const b of $$("[data-delete]", body)) {
      b.addEventListener("click", async () => {
        const title = getTitle(b.dataset.delete);
        if (!confirm(`Delete “${title.name}” and all its episodes?`)) return;
        try {
          await api(`/api/admin/titles/${title.id}`, { method: "DELETE" });
          await loadCatalog();
          toast("Title deleted");
          renderTitles(panel);
        } catch (error) {
          fail(error);
        }
      });
    }
  };
  bindRowsActions();
  $(".admin-filter", panel).addEventListener("input", (event) => {
    body.innerHTML = titleRows(event.target.value).join("");
    bindRowsActions();
  });
  $("[data-new-title]", panel).addEventListener("click", () =>
    openTitleEditor(panel, null),
  );
}

async function assetOptions(selected) {
  const { assets } = await api("/api/admin/assets");
  return [
    html`<option value="">No video (animated fallback)</option>`,
    ...assets.map(
      (a) =>
        html`<option
          value="${a.id}"
          ${raw(a.id === selected ? "selected" : "")}
        >
          #${a.id} ${a.label ?? ""} (${fmtDuration(a.duration)})
        </option>`,
    ),
  ].join("");
}

function episodeRows(title) {
  return title.episodes.map(
    (e) =>
      html`<li data-episode-row="${e.id}">
        <span>S${e.season}:E${e.number}</span><span>${e.title}</span>
        <span class="muted"
          >${e.minutes}m ·
          ${e.asset ? `video #${e.asset.id}` : "no video"}</span
        >
        <button
          type="button"
          class="btn btn-danger btn-sm"
          data-delete-episode="${e.id}"
        >
          Delete
        </button>
      </li>`,
  );
}

async function openTitleEditor(panel, title) {
  const isNew = !title;
  const t = title ?? {
    kind: "film",
    rating: "13+",
    year: new Date().getFullYear(),
    genres: [],
    cast: [],
    tags: [],
    episodes: [],
  };
  const assets = await assetOptions(t.asset?.id ?? null);
  const dialog = document.createElement("dialog");
  dialog.className = "profile-dialog admin-dialog";
  dialog.innerHTML = html`<form class="admin-form" method="dialog">
    <h2>${isNew ? "New title" : `Edit “${t.name}”`}</h2>
    <label
      >Name<input name="name" required maxlength="120" value="${t.name ?? ""}"
    /></label>
    <div class="form-row">
      <label
        >Type<select name="kind" ${raw(isNew ? "" : "disabled")}>
          <option value="film" ${raw(t.kind === "film" ? "selected" : "")}>
            Film
          </option>
          <option value="series" ${raw(t.kind === "series" ? "selected" : "")}>
            Series
          </option>
        </select></label
      >
      <label
        >Rating<select name="rating">
          ${RATINGS.map((r) => html`<option ${raw(r === t.rating ? "selected" : "")}>${r}</option>`)}
        </select></label
      >
      <label
        >Year<input
          name="year"
          type="number"
          min="1888"
          max="2100"
          value="${t.year}"
      /></label>
      <label
        >Minutes<input
          name="minutes"
          type="number"
          min="0"
          max="600"
          value="${t.minutes ?? 0}"
      /></label>
    </div>
    <fieldset class="genre-picks">
      <legend>Genres (up to 4)</legend>
      ${GENRES.map((g) => html`<label class="check"><input type="checkbox" name="genres" value="${g}" ${raw(t.genres.includes(g) ? "checked" : "")} /> ${g}</label>`)}
    </fieldset>
    <label
      >Synopsis<textarea name="synopsis" rows="3" maxlength="1000">
${t.synopsis ?? ""}</textarea>
    </label>
    <label
      >Cast (comma separated)<input name="cast" value="${t.cast.join(", ")}"
    /></label>
    <label>Creator<input name="creator" value="${t.creator ?? ""}" /></label>
    <div class="form-row">
      <label class="check"
        ><input type="checkbox" name="isNew" ${raw(t.isNew ? "checked" : "")} />
        New release</label
      >
      <label class="check"
        ><input
          type="checkbox"
          name="original"
          ${raw(t.original ? "checked" : "")}
        />
        Lumen Original</label
      >
    </div>
    <label data-film-only
      >Video<select name="assetId">
        ${raw(assets)}
      </select></label
    >
    ${raw(
      isNew || t.kind !== "series"
        ? ""
        : html`<section class="episode-admin">
            <h3>Episodes</h3>
            <ul class="episode-admin-list">
              ${episodeRows(t)}
            </ul>
            <div class="form-row">
              <label
                >Season<input
                  name="epSeason"
                  type="number"
                  min="1"
                  max="50"
                  value="1"
              /></label>
              <label>Name<input name="epName" maxlength="120" /></label>
              <label
                >Minutes<input
                  name="epMinutes"
                  type="number"
                  min="1"
                  max="600"
                  value="45"
              /></label>
              <label
                >Video<select name="epAsset">
                  ${raw(assets)}
                </select></label
              >
              <button type="button" class="btn btn-outline" data-add-episode>
                Add episode
              </button>
            </div>
          </section>`,
    )}
    <p class="field-error" role="alert"></p>
    <div class="dialog-actions">
      <button class="btn btn-accent" value="save">Save</button>
      <button class="btn btn-outline" value="cancel" formnovalidate>
        Close
      </button>
    </div>
  </form>`;
  document.body.append(dialog);
  const form = $("form", dialog);
  const error = $(".field-error", form);
  const syncKind = () =>
    ($("[data-film-only]", form).hidden = form.kind.value === "series");
  form.kind.addEventListener("change", syncKind);
  syncKind();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (event.submitter?.value !== "save") {
      dialog.close();
      return;
    }
    const genres = $$("input[name=genres]:checked", form).map((i) => i.value);
    const payload = {
      name: form.name.value,
      rating: form.rating.value,
      year: Number(form.year.value),
      minutes: Number(form.minutes.value),
      synopsis: form.synopsis.value,
      creator: form.creator.value,
      genres: genres.slice(0, 4),
      cast: form.cast.value
        .split(",")
        .map((c) => c.trim())
        .filter(Boolean),
      isNew: form.isNew.checked,
      original: form.original.checked,
    };
    if (form.kind.value === "film")
      payload.assetId = form.assetId.value || null;
    if (isNew) payload.kind = form.kind.value;
    try {
      await api(isNew ? "/api/admin/titles" : `/api/admin/titles/${t.id}`, {
        method: isNew ? "POST" : "PATCH",
        body: payload,
      });
    } catch (failure) {
      error.textContent = failure.message;
      return;
    }
    await loadCatalog();
    toast(isNew ? "Title created" : "Title saved");
    dialog.close();
  });

  const reloadEditor = async () => {
    await loadCatalog();
    dialog.close();
    openTitleEditor(panel, getTitle(t.id));
  };
  $("[data-add-episode]", form)?.addEventListener("click", async () => {
    try {
      await api(`/api/admin/titles/${t.id}/episodes`, {
        method: "POST",
        body: {
          season: Number(form.epSeason.value),
          name: form.epName.value,
          minutes: Number(form.epMinutes.value),
          assetId: form.epAsset.value || null,
        },
      });
      toast("Episode added");
      await reloadEditor();
    } catch (failure) {
      error.textContent = failure.message;
    }
  });
  for (const b of $$("[data-delete-episode]", form)) {
    b.addEventListener("click", async () => {
      try {
        await api(`/api/admin/episodes/${b.dataset.deleteEpisode}`, {
          method: "DELETE",
        });
        toast("Episode deleted");
        await reloadEditor();
      } catch (failure) {
        error.textContent = failure.message;
      }
    });
  }
  dialog.addEventListener("close", () => {
    dialog.remove();
    if ($(".admin-page") && tab === "titles") renderTitles(panel);
  });
  dialog.showModal();
}

// ---- Videos -------------------------------------------------------------------

function upload(file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/admin/assets");
    xhr.setRequestHeader("content-type", file.type || "video/mp4");
    xhr.setRequestHeader("x-filename", encodeURIComponent(file.name));
    xhr.upload.onprogress = (e) =>
      e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      const data = JSON.parse(xhr.responseText || "{}");
      if (xhr.status < 300) resolve(data);
      else reject(new Error(data.message || `Upload failed (${xhr.status})`));
    };
    xhr.onerror = () => reject(new Error("Upload failed"));
    xhr.send(file);
  });
}

async function renderMedia(panel) {
  const { assets } = await api("/api/admin/assets");
  panel.innerHTML = html`<section class="account-card">
      <h2>Upload a video</h2>
      <p class="muted">
        MP4 (H.264/AAC) or WebM, up to 1 GB. Attach it to a film or episode from
        the Titles tab.
      </p>
      <form class="upload-form">
        <input type="file" name="file" accept="video/mp4,video/webm" required />
        <button class="btn btn-accent" type="submit">Upload</button>
        <progress max="1" value="0" hidden></progress>
      </form>
    </section>
    <div class="table-wrap">
      <table class="admin-table">
        <thead>
          <tr>
            <th>#</th>
            <th>Name</th>
            <th>Type</th>
            <th>Size</th>
            <th>Length</th>
            <th>Used by</th>
          </tr>
        </thead>
        <tbody>
          ${assets.map(
            (a) =>
              html`<tr data-asset="${a.id}">
                <td>${a.id}</td>
                <td>${a.label ?? ""}</td>
                <td>${a.mime}</td>
                <td>${fmtBytes(a.size)}</td>
                <td>${fmtDuration(a.duration)}</td>
                <td>${a.used_by}</td>
              </tr>`,
          )}
        </tbody>
      </table>
    </div>`;
  const form = $(".upload-form", panel);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = form.file.files[0];
    if (!file) return;
    const bar = $("progress", form);
    bar.hidden = false;
    try {
      const result = await upload(file, (p) => (bar.value = p));
      toast(`Uploaded video #${result.id}`);
      renderMedia(panel);
    } catch (error) {
      fail(error);
      bar.hidden = true;
    }
  });
}

// ---- Users --------------------------------------------------------------------

async function renderUsers(panel) {
  const { users } = await api("/api/admin/users");
  const me = account();
  panel.innerHTML = html`<div class="table-wrap">
    <table class="admin-table">
      <thead>
        <tr>
          <th>Email</th>
          <th>Role</th>
          <th>Plan</th>
          <th>Profiles</th>
          <th>Plays</th>
          <th>Joined</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        ${users.map(
          (u) =>
            html`<tr data-user="${u.id}">
              <td>${u.email}</td>
              <td>
                <select
                  data-field="role"
                  aria-label="Role for ${u.email}"
                  ${raw(u.id === me.id ? "disabled" : "")}
                >
                  ${["member", "admin"].map((r) => html`<option ${raw(r === u.role ? "selected" : "")}>${r}</option>`)}
                </select>
              </td>
              <td>
                <select data-field="plan" aria-label="Plan for ${u.email}">
                  ${["basic", "standard", "premium"].map((p) => html`<option ${raw(p === u.plan ? "selected" : "")}>${p}</option>`)}
                </select>
              </td>
              <td>${u.profiles}</td>
              <td>${u.plays}</td>
              <td>${new Date(u.created_at).toLocaleDateString()}</td>
              <td>
                ${raw(u.id === me.id ? "" : '<button class="btn btn-danger btn-sm" data-delete-user>Delete</button>')}
              </td>
            </tr>`,
        )}
      </tbody>
    </table>
  </div>`;
  for (const row of $$("[data-user]", panel)) {
    const id = row.dataset.user;
    for (const select of $$("select", row)) {
      select.addEventListener("change", async () => {
        try {
          await api(`/api/admin/users/${id}`, {
            method: "PATCH",
            body: { [select.dataset.field]: select.value },
          });
          toast("User updated");
        } catch (error) {
          fail(error);
        }
      });
    }
    $("[data-delete-user]", row)?.addEventListener("click", async () => {
      if (!confirm("Delete this account and all its profiles?")) return;
      try {
        await api(`/api/admin/users/${id}`, { method: "DELETE" });
        toast("User deleted");
        renderUsers(panel);
      } catch (error) {
        fail(error);
      }
    });
  }
}

// ---- Page ---------------------------------------------------------------------

const RENDER = {
  overview: renderOverview,
  titles: renderTitles,
  media: renderMedia,
  users: renderUsers,
};

async function show(root) {
  for (const b of $$("[data-admin-tab]", root)) {
    const on = b.dataset.adminTab === tab;
    b.classList.toggle("active", on);
    b.setAttribute("aria-selected", String(on));
  }
  const panel = $(".admin-panel", root);
  panel.innerHTML = '<p class="muted">Loading…</p>';
  try {
    await RENDER[tab](panel);
  } catch (error) {
    panel.innerHTML = html`<p class="form-banner">${error.message}</p>`;
  }
}

export function mountAdmin(root) {
  root.innerHTML = html`<main class="account-page admin-page">
    <h1>Admin dashboard</h1>
    <div class="tabs" role="tablist">
      ${TABS.map(([id, label]) => html`<button class="tab" role="tab" data-admin-tab="${id}">${label}</button>`)}
    </div>
    <div class="admin-panel"></div>
  </main>`;
  for (const b of $$("[data-admin-tab]", root)) {
    b.addEventListener("click", () => {
      tab = b.dataset.adminTab;
      show(root);
    });
  }
  show(root);
}
