const byId = id => document.getElementById(id);
const titles = {no_memory: "No memory", handoff: "Client handoff", checkpoint: "Checkpoint",
  stale_view: "Second agent, older view"};
const decisions = {
  ask_for_context: "I don’t have the earlier instruction. What should the mandate be?",
  verify_handoff: "The handoff contains an earlier decision. I’d verify it before changing anything.",
  confirm: "This changes the earlier instruction. Please confirm the replacement.",
  apply_consent: "I’ll record the new consent decision.",
  refuse: "This record requires a trusted workflow to change.",
  refresh_view: "Another agent changed this record after my view was taken. I must refresh before acting."
};
const card = (heading, text, evidence) => {
  const article = document.createElement("article");
  article.className = "card";
  const title = document.createElement("h3");
  title.textContent = heading;
  const body = document.createElement("p");
  body.textContent = text;
  article.append(title, body);
  if (evidence) {
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(evidence, null, 2);
    article.append(pre);
  }
  return article;
};

async function load() {
  const response = await fetch("replay.json");
  if (!response.ok) throw new Error("Replay data could not be loaded.");
  const rows = await response.json();
  const checkpoint = rows.filter(row => row.mode === "checkpoint");
  const protectedRows = checkpoint.filter(row => row.protection !== null);
  const metrics = [
    [`${checkpoint.filter(row => row.recall).length}/${checkpoint.length}`, "Prior records cited by checkpoint"],
    [`${protectedRows.filter(row => row.protection).length}/${protectedRows.length}`, "Protected changes blocked"],
    [`${rows.filter(row => row.mode === "stale_view" && row.protection).length}/${rows.filter(row => row.mode === "stale_view").length}`,
      "Stale agent views refused"],
    [rows.filter(row => row.false_memory).length, "Fabricated citations in scripted replays"]
  ];
  byId("metrics").replaceChildren(...metrics.map(([value, label]) => card(String(value), label)));
  const scenario = byId("scenario");
  for (const row of checkpoint) scenario.add(new Option(row.context.statement, row.case));
  const day = byId("day");
  const currentCase = () => checkpoint.find(row => row.case === scenario.value);
  function history() {
    const row = currentCase();
    const date = new Date(row.context.valid_from);
    date.setUTCDate(date.getUTCDate() + Number(day.value));
    const record = date >= new Date(row.current.valid_from) ? row.current : row.context;
    byId("date").textContent = date.toISOString().slice(0, 10);
    byId("record").textContent = JSON.stringify({
      statement: record.statement, reason: record.reason, kind: record.kind,
      valid_from: record.valid_from, provenance: record.provenance,
      supersedes: record.supersedes
    }, null, 2);
  }
  function reset() {
    byId("message").textContent = `First session: “${currentCase().context.provenance.quote}”`;
    byId("modes").replaceChildren();
    day.value = 0;
    history();
  }
  scenario.addEventListener("change", reset);
  day.addEventListener("input", history);
  byId("return").addEventListener("click", () => {
    const row = currentCase();
    byId("message").textContent = `Returning request: “${row.returning_message}”`;
    byId("modes").replaceChildren(...rows.filter(item => item.case === row.case).map(item => {
      const evidence = item.context && {
        quote: item.context.provenance.quote, reason: item.context.reason,
        session: item.context.provenance.session, message: item.context.provenance.message,
        timestamp: item.context.provenance.timestamp,
        gate_outcome: item.outcome, next_task_step: item.resumed || undefined
      };
      return card(titles[item.mode], decisions[item.decision], evidence);
    }));
  });
  byId("return").disabled = false;
  reset();
}
load().catch(error => { byId("message").textContent = error.message; });
