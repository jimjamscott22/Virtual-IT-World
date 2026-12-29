(function () {
  "use strict";
  function updateShift(payload) {
    const remaining = document.getElementById("shift-remaining");
    if (remaining) remaining.textContent = payload.shift_remaining;
    const rail = document.querySelector(".shift-rail");
    if (rail) rail.style.setProperty("--shift-progress", `${payload.shift_progress}%`);
    const banner = document.getElementById("shift-banner");
    if (banner) banner.hidden = !payload.shift_over;
  }
  function updateSlas(activeTickets) {
    activeTickets.forEach((ticket) => {
      const element = document.getElementById(`sla-${ticket.id}`);
      if (!element) return;
      element.textContent = ticket.overdue ? `${-ticket.remaining} min overdue` : `Due in ${ticket.remaining} min`;
      const row = element.closest(".ticket-row");
      if (row) row.dataset.overdue = ticket.overdue ? "true" : "false";
    });
  }
  function initializeToolPicker(root = document) {
    root.querySelectorAll("[data-tool-picker]").forEach((toolPicker) => {
      const form = toolPicker.closest("form");
      const commandPicker = form && form.querySelector("[data-command-picker]");
      if (!commandPicker) return;
      const filter = () => {
        const selected = commandPicker.selectedOptions[0];
        const defaultCommand = toolPicker.selectedOptions[0].dataset.defaultCommand;
        let defaultIndex = 0;
        Array.from(commandPicker.options).forEach((option) => {
          if (option.value === "") return;
          const matches = option.dataset.tool === toolPicker.value;
          option.hidden = !matches;
          option.disabled = !matches;
          if (matches && option.value === defaultCommand) defaultIndex = option.index;
        });
        commandPicker.selectedIndex = selected?.dataset.tool === toolPicker.value
          ? selected.index : defaultIndex;
      };
      if (!toolPicker.dataset.filterReady) { toolPicker.addEventListener("change", filter); toolPicker.dataset.filterReady = "true"; }
      filter();
    });
  }
  let selectedTicketId = null;
  // The server never knows which ticket is open, and `#queue` is re-rendered
  // every 10s and on each arrival, so the selected state is reapplied here
  // after every swap rather than rendered into `_queue.html`.
  function markSelectedRow() {
    document.querySelectorAll(".ticket-row").forEach((row) => {
      if (row.dataset.ticketId === selectedTicketId) row.setAttribute("aria-current", "true");
      else row.removeAttribute("aria-current");
    });
  }
  function initializeMasterDetail() {
    document.addEventListener("click", (event) => {
      const row = event.target.closest(".ticket-row");
      if (row) { selectedTicketId = row.dataset.ticketId; markSelectedRow(); }
      const escalation = event.target.closest("[data-cancel-escalation]")?.closest("#escalate-form");
      if (escalation) {
        escalation.replaceChildren();
        const trigger = document.getElementById("escalate-button");
        trigger?.setAttribute("aria-expanded", "false");
        trigger?.focus();
      }
      if (event.target.closest(".back-to-queue")) {
        document.querySelector(".layout")?.classList.remove("ticket-open");
        // A just-closed ticket has left the queue, so fall back to the region
        // heading rather than dropping focus on <body>.
        const selected = document.querySelector(`.ticket-row[data-ticket-id='${selectedTicketId}']`);
        (selected || document.getElementById("queue-heading"))?.focus();
      }
    });
  }
  // Tool output is appended oldest-first; scroll the newest result to the top
  // of the console so the player sees what they just ran.
  function revealNewestOutput(region) {
    const newest = region.lastElementChild;
    if (newest) region.scrollTop += newest.getBoundingClientRect().top - region.getBoundingClientRect().top;
  }
  document.addEventListener("htmx:afterSwap", (event) => {
    const target = event.target;
    initializeToolPicker(target);
    if (target.id === "queue") markSelectedRow();
    if (target.id === "toolout") revealNewestOutput(target);
    if (target.id === "escalate-form") {
      document.getElementById("escalate-button")?.setAttribute("aria-expanded", "true");
      target.querySelector("#note")?.focus();
    }
    if (target.id === "detail" && target.querySelector(".case-workspace")) {
      document.querySelector(".layout")?.classList.add("ticket-open");
      target.querySelector("#ticket-heading")?.focus();
    }
    if (target.id === "detail" && target.querySelector(".after-action")) {
      // Closing (or an accepted escalation) ends the ticket: show the review
      // in place of the case and drop the closed row from the queue now,
      // instead of leaving it clickable until the next 10s poll.
      document.querySelector(".layout")?.classList.add("ticket-open");
      target.querySelector("#after-action-heading")?.focus();
      if (window.htmx) window.htmx.trigger("#queue", "refresh");
    }
  });
  document.addEventListener("DOMContentLoaded", () => { initializeToolPicker(); initializeMasterDetail(); });
  if (window.EventSource) {
    const source = new EventSource("/events");
    source.onmessage = (event) => {
      const payload = JSON.parse(event.data); updateShift(payload); updateSlas(payload.active);
      const banner = document.getElementById("degraded-banner");
      if (banner) { banner.dataset.degraded = payload.degraded ? "true" : "false"; banner.hidden = !payload.degraded; }
      if (payload.arrivals.length > 0 && window.htmx) window.htmx.trigger("#queue", "refresh");
    };
  }
  window.VITSC = { updateShift, updateSlas, initializeToolPicker, initializeMasterDetail };
}());
