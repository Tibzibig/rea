// "Who's watching?" picker with a manage mode for adding, editing and
// deleting profiles.
import { LOGO, avatar } from "../art.js";
import { $, $$, html, raw, toast } from "../dom.js";
import { navigate } from "../router.js";
import {
  account,
  addProfile,
  deleteProfile,
  selectProfile,
  updateProfile,
} from "../store.js";

let managing = false;

function render() {
  const { profiles } = account();
  const tiles = profiles.map(
    (p) =>
      html`<li>
        <button class="profile-tile" data-profile="${p.id}">
          <span class="profile-avatar"
            >${raw(avatar(p, 140))}${raw(managing ? '<span class="edit-badge" aria-hidden="true">&#9998;</span>' : "")}</span
          >
          <span class="profile-name">${p.name}</span>
        </button>
      </li>`,
  );
  const add =
    profiles.length < 5
      ? html`<li>
          <button class="profile-tile add-profile" data-add>
            <span class="profile-avatar add-avatar" aria-hidden="true">+</span
            ><span class="profile-name">Add profile</span>
          </button>
        </li>`
      : "";
  return html`<div class="profiles-page">
    <header class="auth-header">${raw(LOGO)}</header>
    <main class="profiles-main">
      <h1>${managing ? "Manage profiles" : "Who's watching?"}</h1>
      <ul class="profile-list">
        ${tiles}${raw(add)}
      </ul>
      <button class="btn btn-outline" data-manage>
        ${managing ? "Done" : "Manage profiles"}
      </button>
    </main>
  </div>`;
}

function editor(root, profile) {
  const isNew = !profile;
  const dialog = document.createElement("dialog");
  dialog.className = "profile-dialog";
  dialog.innerHTML = html`<form method="dialog" class="profile-form">
    <h2>${isNew ? "Add profile" : "Edit profile"}</h2>
    <label class="float-field"
      ><input
        name="name"
        placeholder=" "
        maxlength="20"
        value="${profile?.name ?? ""}"
      /><span>Name</span></label
    >
    <p class="field-error" role="alert"></p>
    <label class="check"
      ><input
        type="checkbox"
        name="kids"
        ${raw(profile?.kids ? "checked" : "")}
      />
      Kids profile (G and PG titles only)</label
    >
    <div class="dialog-actions">
      <button class="btn btn-accent" value="save">Save</button>
      <button class="btn btn-outline" value="cancel" formnovalidate>
        Cancel
      </button>
      ${raw(isNew ? "" : '<button class="btn btn-danger" value="delete" formnovalidate>Delete profile</button>')}
    </div>
  </form>`;
  document.body.append(dialog);
  const form = $("form", dialog);
  form.addEventListener("submit", (event) => {
    const action = event.submitter?.value;
    const name = form.name.value.trim();
    if (action === "save" && !name) {
      event.preventDefault();
      $(".field-error", form).textContent = "Please enter a name.";
      return;
    }
    if (action === "save" && isNew) addProfile(name, form.kids.checked);
    if (action === "save" && !isNew)
      updateProfile(profile.id, { name, kids: form.kids.checked });
    if (action === "delete" && !deleteProfile(profile.id))
      toast("An account needs at least one profile.");
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    mount(root);
  });
  dialog.showModal();
  form.name.focus();
}

export function mount(root) {
  root.innerHTML = render();
  $("[data-manage]", root).addEventListener("click", () => {
    managing = !managing;
    mount(root);
  });
  $("[data-add]", root)?.addEventListener("click", () => editor(root, null));
  for (const tile of $$("[data-profile]", root)) {
    tile.addEventListener("click", () => {
      const profile = account().profiles.find(
        (p) => p.id === tile.dataset.profile,
      );
      if (managing) {
        editor(root, profile);
        return;
      }
      selectProfile(profile.id);
      navigate("/browse");
    });
  }
}

export function resetManaging() {
  managing = false;
}
