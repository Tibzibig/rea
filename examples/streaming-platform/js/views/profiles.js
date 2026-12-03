// "Who's watching?" picker with a manage mode for adding, editing and
// deleting profiles.
import { LOGO, avatar } from "../art.js";
import { $, $$, html, raw, toast } from "../dom.js";
import { navigate } from "../router.js";
import { playIdent } from "../theme.js";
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
  form.addEventListener("submit", async (event) => {
    // The dialog closes only after the server accepted the change.
    event.preventDefault();
    const action = event.submitter?.value;
    const name = form.name.value.trim();
    const error = $(".field-error", form);
    if (action === "save" && !name) {
      error.textContent = "Please enter a name.";
      return;
    }
    try {
      if (action === "save" && isNew) await addProfile(name, form.kids.checked);
      if (action === "save" && !isNew) {
        await updateProfile(profile.id, { name, kids: form.kids.checked });
      }
      if (action === "delete" && !(await deleteProfile(profile.id))) {
        toast("An account needs at least one profile.");
      }
    } catch (failure) {
      error.textContent =
        failure.code === "profile_limit"
          ? "An account can have up to five profiles."
          : failure.message;
      return;
    }
    dialog.close();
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
    tile.addEventListener("click", async () => {
      const profile = account().profiles.find(
        (p) => p.id === Number(tile.dataset.profile),
      );
      if (managing) {
        editor(root, profile);
        return;
      }
      await selectProfile(profile.id);
      await playIdent(LOGO);
      navigate("/browse");
    });
  }
}

export function resetManaging() {
  managing = false;
}
