"use strict";

// Improves the pages. Without this file every form and link still works.
(() => {
  const COLD_START_AFTER_MS = 10000;
  const byId = (id) => document.getElementById(id);
  let firstQuestion = true;
  let coldStartTimer;

  const asksQuestion = (event) => event.detail.requestConfig.verb === "post";

  document.addEventListener("htmx:beforeSend", (event) => {
    byId("unreachable").hidden = true;
    for (const open of document.querySelectorAll(".explanation")) open.hidePopover?.();
    if (!asksQuestion(event)) return;
    byId("answer").setAttribute("aria-busy", "true");
    byId("loading").scrollIntoView({ block: "center" });
    const coldStart = byId("cold-start");
    if (firstQuestion && coldStart) {
      coldStartTimer = setTimeout(() => {
        coldStart.hidden = false;
      }, COLD_START_AFTER_MS);
    }
    firstQuestion = false;
  });

  document.addEventListener("htmx:afterRequest", (event) => {
    if (!asksQuestion(event)) return;
    clearTimeout(coldStartTimer);
    byId("answer").removeAttribute("aria-busy");
    const coldStart = byId("cold-start");
    if (coldStart) coldStart.hidden = true;
  });

  // No answer at all, or one that did not come from Fundstelle.
  for (const failure of ["htmx:sendError", "htmx:responseError"]) {
    document.addEventListener(failure, () => {
      const message = byId("unreachable");
      message.hidden = false;
      message.focus();
    });
  }

  document.addEventListener("keydown", (event) => {
    const sends = event.key === "Enter" && !event.shiftKey && !event.isComposing;
    if (sends && event.target.id === "question") {
      event.preventDefault();
      event.target.form.requestSubmit();
    }
  });
})();

// A report is sent like a question, but the answer has to stay visible meanwhile. So these
// events stop here, before they reach the listeners above.
(() => {
  for (const name of ["htmx:beforeSend", "htmx:afterRequest"]) {
    document.addEventListener(
      name,
      (event) => {
        if (event.detail.requestConfig.path !== "/reports") return;
        event.stopPropagation();
        if (name === "htmx:beforeSend") document.getElementById("unreachable").hidden = true;
      },
      true,
    );
  }
})();
