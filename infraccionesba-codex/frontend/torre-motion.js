import { animate } from "motion";

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const duration = 0.22;
const easing = [0.2, 0.7, 0.2, 1];

function play(target, keyframes, options = {}) {
  if (reduceMotion.matches || !target) return;
  animate(target, keyframes, { duration, ease: easing, ...options });
}

function stateOf(element) {
  return element?.dataset.state ?? "";
}

function phaseStates(card) {
  return new Map([...card.querySelectorAll(".phase[data-phase]")].map((phase) => [
    phase.dataset.phase,
    stateOf(phase.querySelector(".chip")),
  ]));
}

function actaStates(card) {
  return new Map([...card.querySelectorAll(".acta-card[data-acta]")].map((acta) => [
    acta.dataset.acta,
    acta.dataset.state,
  ]));
}

function eventIds(card) {
  return new Set([...card.querySelectorAll(".event[data-event-id]")].map((event) => event.dataset.eventId));
}

function bindDisclosure(details) {
  if (details.dataset.motionBound) return;
  details.dataset.motionBound = "true";
  const summary = details.querySelector("summary");
  const content = details.querySelector(".case-expanded");
  if (!summary || !content) return;

  summary.addEventListener("click", (event) => {
    if (!details.open || reduceMotion.matches) return;
    event.preventDefault();
    if (details.dataset.motionClosing === "true") return;
    details.dataset.motionClosing = "true";
    const height = content.getBoundingClientRect().height;
    content.style.overflow = "hidden";
    animate(content, { height: [height, 0], opacity: [1, 0], y: [0, -4] }, {
      duration: 0.18,
      ease: easing,
      onComplete: () => {
        details.open = false;
        content.style.height = "";
        content.style.opacity = "";
        content.style.transform = "";
        content.style.overflow = "";
        details.dataset.motionClosing = "false";
      },
    });
  });

  details.addEventListener("toggle", () => {
    if (!details.open || reduceMotion.matches || details.dataset.motionClosing === "true") return;
    const height = content.scrollHeight;
    content.style.overflow = "hidden";
    animate(content, { height: [0, height], opacity: [0, 1], y: [-4, 0] }, {
      duration: 0.2,
      ease: easing,
      onComplete: () => {
        content.style.height = "";
        content.style.opacity = "";
        content.style.transform = "";
        content.style.overflow = "";
      },
    });
  });
}

function bindDisclosures(root = document) {
  root.querySelectorAll("details.case-details").forEach(bindDisclosure);
}

function animateStatusChanges(card, before) {
  const newPhases = phaseStates(card);
  const newActas = actaStates(card);
  const changedPhaseNames = [...newPhases]
    .filter(([name, state]) => before.phases.get(name) !== state)
    .map(([name]) => name);
  const changedActas = [...newActas]
    .filter(([acta, state]) => before.actas.get(acta) !== state)
    .map(([acta]) => acta);

  if (before.state !== card.dataset.state) {
    play(card.querySelector(".case-status .chip"), {
      opacity: [0.65, 1],
      y: [4, 0],
      scale: [0.97, 1],
    });
  }

  for (const name of changedPhaseNames) {
    const phase = [...card.querySelectorAll(".phase[data-phase]")]
      .find((item) => item.dataset.phase === name);
    play(phase?.querySelector(".chip"), { opacity: [0.55, 1], y: [3, 0] });
  }

  if (changedPhaseNames.length || changedActas.length) {
    play(card, { backgroundColor: ["#edf7f3", "#ffffff"] }, { duration: 0.5 });
  }

  for (const actaId of changedActas) {
    const acta = [...card.querySelectorAll(".acta-card[data-acta]")]
      .find((item) => item.dataset.acta === actaId);
    play(acta?.querySelector(".acta-title .chip"), { opacity: [0.55, 1], y: [3, 0] });
  }
}

function updateCard(current, incoming) {
  const openDetails = [...current.querySelectorAll("details")].map((item) => item.open);
  const before = {
    state: current.dataset.state,
    phases: phaseStates(current),
    actas: actaStates(current),
    events: eventIds(current),
  };

  current.innerHTML = incoming.innerHTML;
  [...current.querySelectorAll("details")].forEach((item, index) => {
    item.open = openDetails[index] ?? false;
  });
  bindDisclosures(current);
  current.dataset.state = incoming.dataset.state;
  current.dataset.search = incoming.dataset.search;
  animateStatusChanges(current, before);

  for (const event of current.querySelectorAll(".event[data-event-id]")) {
    if (!before.events.has(event.dataset.eventId)) {
      play(event, { opacity: [0, 1], y: [6, 0] }, { duration: 0.28 });
    }
  }
}

function setVisible(card, visible, immediate = false) {
  if (card.hidden === !visible) return;
  if (!visible && !immediate && !reduceMotion.matches) {
    play(card, { opacity: [1, 0], y: [0, -3] }, {
      duration: 0.14,
      onComplete: () => { card.hidden = true; },
    });
    return;
  }
  card.hidden = !visible;
  if (visible && !immediate) play(card, { opacity: [0.6, 1], y: [4, 0] }, { duration: 0.16 });
}

function filterCases(immediate = false) {
  const input = document.getElementById("search-case");
  const count = document.getElementById("countline");
  const query = input.value.trim().toLocaleLowerCase();
  let visible = 0;
  for (const card of document.querySelectorAll(".case-card[data-case-id]")) {
    const matches = card.dataset.search.includes(query);
    if (matches) visible += 1;
    setVisible(card, matches, immediate);
  }
  count.textContent = query
    ? `${visible} casos visibles`
    : `${document.querySelectorAll(".case-card[data-case-id]").length} casos · ${document.querySelectorAll(".acta-card[data-acta]").length} actas objetivo`;
}

async function refreshCases() {
  if (document.hidden) return;
  try {
    const response = await fetch(window.location.href, {
      headers: { Accept: "text/html" },
      cache: "no-store",
      credentials: "same-origin",
    });
    if (!response.ok) return;
    const markup = await response.text();
    const incomingDocument = new DOMParser().parseFromString(markup, "text/html");
    const incomingCards = incomingDocument.querySelectorAll(".case-card[data-case-id]");
    if (!incomingDocument.querySelector("#cases-title")) return;

    const currentList = document.querySelector(".case-list");
    const currentById = new Map([...currentList.querySelectorAll(".case-card[data-case-id]")]
      .map((card) => [card.dataset.caseId, card]));
    const incomingIds = new Set();

    if (incomingCards.length) currentList.querySelector(".empty")?.remove();

    for (const incoming of incomingCards) {
      incomingIds.add(incoming.dataset.caseId);
      const current = currentById.get(incoming.dataset.caseId);
      if (current) {
        updateCard(current, incoming);
      } else {
        currentList.append(incoming);
        bindDisclosures(incoming);
        incoming.hidden = false;
        play(incoming, { opacity: [0, 1], y: [8, 0] }, { duration: 0.28 });
      }
    }

    for (const [id, card] of currentById) {
      if (!incomingIds.has(id)) {
        if (reduceMotion.matches) card.remove();
        else play(card, { opacity: [1, 0], y: [0, -5] }, {
          duration: 0.18,
          onComplete: () => card.remove(),
        });
      }
    }
    const incomingEmpty = incomingDocument.querySelector(".case-list > .empty");
    if (!incomingCards.length && incomingEmpty && !currentList.querySelector(".empty")) {
      currentList.append(incomingEmpty.cloneNode(true));
    }
    filterCases(true);
  } catch {
    // El panel conserva el último estado renderizado si una consulta temporal falla.
  }
}

const search = document.getElementById("search-case");
search?.addEventListener("input", () => filterCases());
bindDisclosures();

if (!reduceMotion.matches) {
  document.querySelectorAll(".case-card[data-case-id]").forEach((card, index) => {
    play(card, { opacity: [0, 1], y: [7, 0] }, { delay: index * 0.035, duration: 0.24 });
  });
}

window.setInterval(refreshCases, 12000);
