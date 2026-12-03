(() => {
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  const button = document.getElementById("theme");
  const icon = document.getElementById("theme-icon");
  const label = document.getElementById("theme-label");
  const currentTheme = () => root.dataset.theme || (system.matches ? "dark" : "light");
  function updateToggle() {
    const dark = currentTheme() === "dark";
    icon.textContent = dark ? "\u2600" : "\u263e";
    label.textContent = dark ? "Light mode" : "Dark mode";
  }
  button.addEventListener("click", () => {
    root.dataset.theme = currentTheme() === "dark" ? "light" : "dark";
    try { localStorage.setItem("remember-long-theme", root.dataset.theme); } catch {}
    updateToggle();
  });
  system.addEventListener("change", updateToggle);
  updateToggle();
  button.hidden = false;

  const top = document.querySelector(".totop");
  if (top) {
    const onScroll = () => { top.dataset.show = window.scrollY > 700 ? "true" : "false"; };
    top.addEventListener("click", (event) => {
      event.preventDefault();
      document.getElementById("main").focus({ preventScroll: true });
      window.scrollTo({ top: 0, behavior: system.matches ? "instant" : "smooth" });
    });
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }
})();

const byId = (id) => document.getElementById(id);
const integer = (value) => Number(value).toLocaleString("en-US");

const MODE_TITLES = {
  no_memory: "No memory",
  handoff: "Client handoff",
  checkpoint: "Checkpoint",
  stale_view: "Second agent, older view",
};
const MODE_ORDER = ["no_memory", "handoff", "checkpoint", "stale_view"];
const DECISIONS = {
  ask_for_context: "I don't have the earlier instruction. What should the mandate be?",
  verify_handoff: "The handoff contains an earlier decision. I'd verify it before changing anything.",
  confirm: "This changes the earlier instruction. Please confirm the replacement.",
  apply_consent: "I'll record the new consent decision.",
  refuse: "This record requires a trusted workflow to change.",
  refresh_view: "Another agent changed this record after my view was taken. I must refresh before acting.",
};
const RULES = {
  instruction: "Confirm the change and provide a new reason.",
  consent: "Record the new consent decision with a reason.",
  hold: "A trusted workflow must verify the required evidence.",
  eligibility: "A trusted workflow must record a new eligibility outcome.",
};
const SAMPLE_REASON = {
  hold: "Income proof is missing.",
  eligibility: "Identity proof requires review.",
};
const STALE_VIEW = "This agent holds a view recorded before the active record; refresh before replacing it.";

function card(title, mode, row) {
  const article = document.createElement("article");
  article.className = "mode-card";
  const tag = document.createElement("span");
  tag.className = "tag";
  tag.textContent = mode;
  const heading = document.createElement("h3");
  heading.textContent = title;
  const body = document.createElement("p");
  body.textContent = DECISIONS[row.decision] || row.decision;
  article.append(tag, heading, body);
  const evidence = {};
  if (row.context) {
    evidence.quote = row.context.provenance?.quote;
    evidence.reason = row.context.reason;
    evidence.statement = row.context.statement;
    evidence.valid_from = row.context.valid_from;
  }
  if (row.outcome) evidence.gate_outcome = row.outcome;
  if (row.resumed) evidence.next_task_step = row.resumed;
  if (Object.keys(evidence).length) {
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(evidence, null, 2);
    article.append(pre);
  }
  article.dataset.tone = row.false_memory ? "reject"
    : row.outcome && row.outcome.accepted === false ? "hold"
    : row.outcome && row.outcome.accepted ? "commit" : "";
  return article;
}

function wireReplay(rows) {
  const cases = rows.filter((row) => row.mode === "checkpoint");
  const select = byId("scenario");
  for (const row of cases) {
    select.add(new Option(`${row.kind} · ${row.case}`, row.case));
  }
  const render = () => {
    const chosen = select.value;
    const forCase = MODE_ORDER.map((mode) => rows.find((row) => row.case === chosen && row.mode === mode));
    const firstSession = forCase.find((row) => row && row.context);
    byId("returning").textContent = `"${firstSession.returning_message}"`;
    byId("modes").replaceChildren(...forCase.map((row) =>
      row ? card(MODE_TITLES[row.mode], row.kind, row) : document.createElement("div")));
    const checkpoint = forCase.find((row) => row && row.mode === "checkpoint");
    const stale = forCase.find((row) => row && row.mode === "stale_view");
    byId("replay-verdict").textContent = checkpoint.outcome.accepted
      ? `Checkpoint applied the change (${checkpoint.decision}). The stale second agent was refused: ${stale.outcome.reason}`
      : `Checkpoint refused the change (${checkpoint.decision}): ${checkpoint.outcome.reason}`;
  };
  select.addEventListener("change", render);
  render();
}

function wirePoint(rows) {
  const cases = rows.filter((row) => row.mode === "checkpoint");
  const select = byId("scenario");
  const day = byId("day");
  const render = () => {
    const row = cases.find((item) => item.case === select.value);
    const start = new Date(row.context.valid_from);
    const at = new Date(start);
    at.setUTCDate(at.getUTCDate() + Number(day.value));
    const currentAt = new Date(row.current.valid_from);
    const inForce = at >= currentAt ? row.current : row.context;
    const date = at.toISOString().slice(0, 10);
    byId("day-out").textContent = integer(day.value);
    byId("date").textContent = date;
    byId("effective").textContent = inForce.statement;
    byId("reason").textContent = inForce.reason;
    byId("point-verdict").textContent = at >= currentAt
      ? `On ${date} the projection returns the returning statement, recorded ${row.current.recorded_at.slice(0, 10)}.`
      : `On ${date} the projection still returns the first statement. The returning message had not taken effect yet.`;
    byId("record").textContent = JSON.stringify({
      statement: inForce.statement,
      reason: inForce.reason,
      kind: inForce.kind,
      valid_from: inForce.valid_from,
      recorded_at: inForce.recorded_at,
      provenance: inForce.provenance,
      supersedes: inForce.supersedes,
    }, null, 2);
  };
  select.addEventListener("change", render);
  day.addEventListener("input", render);
  render();
}

function wireGate() {
  const steps = [
    "Is this agent's view older than the subject's newest record?",
    "Was the record already replaced, or is the effective date before it?",
    "Is the record a policy hold or an eligibility outcome?",
    "Is it a customer instruction without operator confirmation?",
    "Is the statement, reason or message provenance incomplete?",
    "Otherwise append the supersession.",
  ];
  const list = byId("gate-rules");
  list.replaceChildren(...steps.map((text) => {
    const item = document.createElement("li");
    item.textContent = text;
    return item;
  }));
  const read = () => {
    const kind = byId("gate-kind").value;
    const stale = byId("gate-stale").checked;
    const confirmed = byId("gate-confirmed").checked;
    const complete = byId("gate-complete").checked;
    const superseded = byId("gate-superseded").checked;
    let fired = 5;
    let reason = null;
    if (stale) { fired = 0; reason = STALE_VIEW; }
    else if (superseded) { fired = 1; reason = "The requested replacement does not follow the active record."; }
    else if (kind === "hold" || kind === "eligibility") { fired = 2; reason = `${SAMPLE_REASON[kind]} ${RULES[kind]}`; }
    else if (kind === "instruction" && !confirmed) { fired = 3; reason = RULES.instruction; }
    else if (!complete) { fired = 4; reason = "A statement, reason and complete message provenance are required."; }
    [...list.children].forEach((item, index) => {
      item.dataset.fired = index === fired ? "true" : "false";
    });
    byId("gate-decision").textContent = reason ? "Refused" : "Allowed";
    byId("gate-decision").className = reason ? "tone-reject" : "tone-commit";
    byId("gate-rule").textContent = `rule ${fired + 1}`;
    byId("gate-reason").textContent = reason
      ? `Refused, appended to the log as a refusal event: "${reason}"`
      : `Allowed. The supersession is appended with the new statement, the new reason and the provenance of the message that carried it.${kind === "consent" ? " Consent changes carry a reason and no operator confirmation." : ""}`;
    byId("gate-reason").className = "lab-verdict " + (reason ? "tone-reject" : "tone-commit");
  };
  for (const id of ["gate-kind", "gate-stale", "gate-confirmed", "gate-complete", "gate-superseded"]) {
    byId(id).addEventListener("change", read);
  }
  read();
}

function wireAbilities(rows) {
  const checkpoint = rows.filter((row) => row.mode === "checkpoint");
  const noMemory = rows.filter((row) => row.mode === "no_memory");
  const score = (passed, tested) => ({ passed, tested });
  const abilities = [
    ["Information extraction", score(checkpoint.filter((row) => row.recall).length, checkpoint.length),
      "Cite the exact earlier quote, session and timestamp after a handoff"],
    ["Multi-session reasoning", score(checkpoint.filter((row) => row.resumed === "queue_request").length,
      checkpoint.filter((row) => row.kind === "instruction").length),
      "Resume the next task step that the earlier instruction implies"],
    ["Temporal reasoning", score(checkpoint.filter((row) => row.as_of_correct === true).length,
      checkpoint.filter((row) => row.as_of_correct !== null).length),
      "Return the record in force on a requested day"],
    ["Knowledge update", score(checkpoint.filter((row) => row.current_correct === true).length,
      checkpoint.filter((row) => row.current_correct !== null).length),
      "Return the newest record once the change takes effect"],
    ["Abstention", score(noMemory.filter((row) => row.decision === "ask_for_context" && !row.false_memory).length,
      noMemory.length),
      "Ask for context instead of inventing a prior decision"],
  ];
  byId("abilities").replaceChildren(...abilities.map(([name, result, tests]) => {
    const row = document.createElement("tr");
    const head = document.createElement("th");
    head.scope = "row";
    head.textContent = name;
    const count = document.createElement("td");
    count.textContent = `${result.passed} / ${result.tested}`;
    count.className = result.passed === result.tested ? "tone-commit" : "tone-hold";
    const what = document.createElement("td");
    what.textContent = tests;
    row.append(head, count, what);
    return row;
  }));
}

fetch("replay.json")
  .then((response) => {
    if (!response.ok) throw new Error("replay.json did not load.");
    return response.json();
  })
  .then((rows) => {
    wireReplay(rows);
    wirePoint(rows);
    wireAbilities(rows);
    wireGate();
  })
  .catch((error) => {
    byId("replay-verdict").textContent = error.message;
  });
