// Questions and notices in the look of LLNG instead of the browser's own boxes (LLNG-616).
// Unlike window.confirm these do not block the page: every caller has to await the answer.
(function () {
  let translate = (_key, fallback) => fallback;
  let queue = Promise.resolve();

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function show(kind, message, options) {
    const dialog = element("dialog", undefined, `llng-dialog${options.danger ? " is-danger" : ""}`);
    const form = element("form", undefined, "wizard-modal");
    form.method = "dialog";
    const title = element("h3", kind === "alert" ? translate("ui.dialog_notice", "Notice")
      : kind === "prompt" ? translate("ui.dialog_input", "Input") : translate("ui.dialog_confirm", "Please confirm"));
    title.id = "llng-dialog-title";
    dialog.setAttribute("aria-labelledby", title.id);
    // textContent only: names of files, folders and players come from others.
    const text = element("p", message, "llng-dialog-text");
    let input = null;
    if (kind === "prompt") {
      input = element("input");
      input.type = "text";
      input.value = options.value || "";
      input.maxLength = 200;
      input.setAttribute("aria-label", message);
    }
    const ok = element("button", options.okLabel || translate("ui.dialog_ok", "OK"), "llng-dialog-ok");
    ok.value = "ok";
    let cancel = null;
    if (kind !== "alert") {
      cancel = element("button", translate("ui.cancel", "Cancel"), "llng-dialog-cancel");
      cancel.type = "button";
      cancel.addEventListener("click", () => dialog.close(""));
    }
    const buttons = element("div", undefined, "llng-dialog-actions");
    // OK comes first in the markup, so that Enter in the text field means OK.
    buttons.append(ok, ...(cancel ? [cancel] : []));
    form.append(title, text, ...(input ? [input] : []), buttons);
    dialog.append(form);

    const opener = document.activeElement;
    // Keys pressed here are not for the games behind it; keys from elsewhere (a gamepad) neither.
    // Releases pass, so that no game key stays held down.
    const keep = (event) => { if (!dialog.contains(event.target)) event.stopImmediatePropagation(); };
    dialog.addEventListener("keydown", (event) => event.stopPropagation());
    window.addEventListener("keydown", keep, true);

    return new Promise((resolve) => {
      dialog.addEventListener("close", () => {
        window.removeEventListener("keydown", keep, true);
        const accepted = dialog.returnValue === "ok";
        dialog.remove();
        opener?.focus?.({ preventScroll: true });
        resolve(kind === "prompt" ? (accepted ? input.value : null) : kind === "confirm" ? accepted : undefined);
      });
      // Escape closes without an answer, which is "no".
      dialog.addEventListener("cancel", () => { dialog.returnValue = ""; });
      document.body.append(dialog);
      dialog.showModal();
      // Enter right after "Delete" must not delete: dangerous questions start on Cancel.
      (input || (options.danger && cancel) || ok).focus();
      input?.select();
    });
  }

  // One at a time, in the order asked.
  function ask(kind, message, options = {}) {
    const answer = queue.then(() => show(kind, String(message), options));
    queue = answer.catch(() => {});
    return answer;
  }

  window.LLNGDialog = {
    configure: (t) => { translate = t; },
    confirm: (message, options) => ask("confirm", message, options),
    alert: (message) => ask("alert", message),
    prompt: (message, value) => ask("prompt", message, { value }),
  };
})();
