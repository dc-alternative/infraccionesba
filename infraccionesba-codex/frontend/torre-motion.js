import { animate, animateLayout, stagger } from "motion";

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const easing = [0.2, 0.7, 0.2, 1];

function play(target, keyframes, options = {}) {
  if (reduceMotion.matches || !target) return;
  animate(target, keyframes, {
    type: "spring",
    stiffness: 250,
    damping: 20,
    ease: easing,
    ...options,
  });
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
    animate(content, { height: [height, 0], opacity: [1, 0], y: [0, -12] }, {
      type: "spring",
      stiffness: 260,
      damping: 27,
      bounce: 0.12,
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
    animate(content, { height: [0, height], opacity: [0, 1], y: [-12, 0] }, {
      type: "spring",
      stiffness: 220,
      damping: 19,
      bounce: 0.24,
      onComplete: () => {
        content.style.height = "";
        content.style.opacity = "";
        content.style.transform = "";
        content.style.overflow = "";
      },
    });
    const nodes = [...details.querySelectorAll(".phase-number")];
    animate(nodes, { opacity: [0, 1], scale: [0.45, 1.16, 1], y: [12, 0] }, {
      type: "spring",
      stiffness: 310,
      damping: 17,
      delay: stagger(0.085),
    });
    const fill = details.querySelector(".phase-fill");
    if (fill) {
      const target = Number(details.dataset.progress || 0);
      fill.style.width = "0%";
      animate(fill, { width: `${target}%` }, {
        type: "spring",
        stiffness: 170,
        damping: 20,
        bounce: 0.22,
      });
    }
    const events = [...details.querySelectorAll(".event[data-event-id]")];
    animate(events, { opacity: [0, 1], y: [12, 0], scale: [0.96, 1] }, {
      type: "spring",
      stiffness: 240,
      damping: 21,
      delay: stagger(0.055),
    });
    const proofs = [...details.querySelectorAll(".proof-card")];
    animate(proofs, { opacity: [0, 1], y: [16, 0], scale: [0.96, 1] }, {
      type: "spring",
      stiffness: 250,
      damping: 19,
      delay: stagger(0.09, { startDelay: 0.12 }),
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
      opacity: [0.55, 1], y: [8, 0], scale: [0.82, 1.12, 1],
    }, { stiffness: 320, damping: 17, bounce: 0.32 });
  }

  for (const name of changedPhaseNames) {
    const phase = [...card.querySelectorAll(".phase[data-phase]")]
      .find((item) => item.dataset.phase === name);
    play(phase?.querySelector(".phase-number"), {
      opacity: [0.4, 1], scale: [0.55, 1.25, 1],
    }, { stiffness: 330, damping: 16, bounce: 0.34 });
  }

  if (changedPhaseNames.length || changedActas.length) {
    play(card, { boxShadow: ["0 0 0 5px #7663ff70", "0 6px 22px #5145c926"] }, {
      stiffness: 170, damping: 20, bounce: 0.15,
    });
  }

  for (const actaId of changedActas) {
    const acta = [...card.querySelectorAll(".acta-card[data-acta]")]
      .find((item) => item.dataset.acta === actaId);
    play(acta?.querySelector(".acta-title .chip"), {
      opacity: [0.4, 1], scale: [0.7, 1.16, 1], y: [7, 0],
    }, { stiffness: 310, damping: 16, bounce: 0.3 });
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

  const update = () => {
    current.innerHTML = incoming.innerHTML;
    [...current.querySelectorAll("details")].forEach((item, index) => {
      item.open = openDetails[index] ?? false;
    });
    bindDisclosures(current);
    current.dataset.state = incoming.dataset.state;
    current.dataset.search = incoming.dataset.search;
  };
  if (reduceMotion.matches) update();
  else animateLayout(current, update, {
    type: "spring", visualDuration: 0.48, bounce: 0.18, mass: "auto",
  });
  animateStatusChanges(current, before);

  for (const event of current.querySelectorAll(".event[data-event-id]")) {
    if (!before.events.has(event.dataset.eventId)) {
      play(event, { opacity: [0, 1], y: [14, 0], scale: [0.94, 1] }, {
        delay: stagger(0.075), stiffness: 260, damping: 20, bounce: 0.2,
      });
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
        play(incoming, { opacity: [0, 1], y: [22, 0], scale: [0.96, 1] }, {
          stiffness: 210, damping: 19, bounce: 0.22,
        });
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
  const metrics = [...document.querySelectorAll(".metric")];
  animate(metrics, { opacity: [0, 1], y: [18, 0], scale: [0.94, 1] }, {
    type: "spring", stiffness: 230, damping: 19, delay: stagger(0.08),
  });
  const cards = [...document.querySelectorAll(".case-card[data-case-id]")];
  animate(cards, { opacity: [0, 1], y: [26, 0], scale: [0.97, 1] }, {
    type: "spring", stiffness: 210, damping: 19, delay: stagger(0.12),
  });
}

window.setInterval(refreshCases, 12000);
