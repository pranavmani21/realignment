/* REALIGNMENT front-end.
 *
 * One WebSocket, one state object, small render functions. The server sends
 * the same event objects the engine logs (discriminated by `.event`), so the
 * renderer here is a mirror of llm/prompts.py's render functions — but with
 * pixels instead of prose.
 */

"use strict";

const $ = (sel) => document.querySelector(sel);

const ROLE_INFO = {
  seer: "Each night you secretly learn one player's CURRENT faction.",
  agent: "When a realignment fires, YOU choose whose allegiance flips. Targeting yourself is legal cover.",
  cleaner: "You may arm a wipe at night; if anyone is eliminated that day, their role and faction stay hidden.",
  anchor: "You are immune to realignment — your faction never changes. Nobody else knows this.",
  mirror: "Once per game, copy another living player's power for one round. You don't know their role in advance.",
  foot_soldier: "No power. Your weapons are words and votes — and nobody can prove you're not something else.",
};

const PERSONA_SUB = {
  nova: "earnest analyst", vex: "paranoid interrogator", mira: "calm diplomat",
  juno: "blunt and impatient", rook: "chaos agent", cass: "quiet observer",
};

const state = {
  ws: null,
  you: null,           // seat name, or null when spectating
  players: [],
  role: null,
  faction: null,
  seenPublic: 0,
  seenPrivate: 0,
  dead: {},            // pid -> {role, faction, wiped}
  latestStatement: {}, // pid -> CouncilStatement
  rolecardShown: false,
};

/* --- websocket ------------------------------------------------------------ */

function connect(startMsg) {
  const ws = new WebSocket(`ws://${location.host}/ws`);
  state.ws = ws;
  ws.onopen = () => ws.send(JSON.stringify(startMsg));
  ws.onmessage = (raw) => handle(JSON.parse(raw.data));
  ws.onclose = () => {
    const dock = $("#dock-body");
    if (dock) {
      $("#dock").classList.remove("hidden");
      $("#dock-title").textContent = "Connection lost";
      $("#dock-notes").textContent = "Reload the page to start a new game.";
      dock.innerHTML = "";
    }
  };
}

function sendAction(payload) {
  state.ws.send(JSON.stringify({ type: "action", payload }));
  $("#dock").classList.add("hidden");
}

/* --- message handling ----------------------------------------------------- */

function handle(msg) {
  switch (msg.type) {
    case "error":
      $("#lobby-error").textContent = msg.message;
      $("#lobby-error").classList.remove("hidden");
      break;
    case "hello":
      state.you = msg.you;
      state.players = msg.players;
      $("#lobby").classList.add("hidden");
      $("#game").classList.remove("hidden");
      $("#seed-chip").textContent = `seed ${msg.seed}` + (msg.model ? ` · ${msg.model}` : "");
      buildSeats();
      break;
    case "state":
      applyState(msg);
      break;
    case "thinking":
      showThinking(msg.player);
      break;
    case "prompt":
      // The prompt's view is fresher than the last state (e.g. earlier
      // council statements this round) — merge it before asking.
      mergeLog(msg.view.public_log);
      mergePrivate(msg.view.your_private_events);
      updateFaction(msg.view.your_faction);
      showPrompt(msg);
      break;
    case "game_over":
      showGameOver(msg);
      break;
  }
}

function applyState(msg) {
  clearThinking();
  $("#round-chip").textContent = `Round ${msg.round}`;
  document.querySelectorAll("#phase-track span").forEach((el) =>
    el.classList.toggle("active", el.dataset.phase === msg.phase));
  if (msg.you) {
    state.role = msg.you.role;
    updateFaction(msg.you.faction);
    mergePrivate(msg.you.private_events);
    if (!state.rolecardShown) { showRoleCard(); state.rolecardShown = true; }
  }
  mergeLog(msg.public_log);
  renderSeats(msg.living);
}

function updateFaction(faction) {
  if (!state.you) return;
  const flipped = state.faction && faction !== state.faction;
  state.faction = faction;
  const chip = $("#role-chip");
  chip.textContent = `${state.role} · ${faction}`;
  chip.classList.remove("crimson", "azure");
  chip.classList.add(faction);
  if (flipped) {
    flash(`You have been flipped.<br><span style="font-size:1.1rem">You now serve ${faction.toUpperCase()}.</span>`, 3200);
  }
}

/* --- event log -------------------------------------------------------------- */

function mergeLog(log) {
  for (let i = state.seenPublic; i < log.length; i++) {
    const e = log[i];
    addLogEntry(renderPublic(e), logClass(e));
    trackEvent(e);
  }
  state.seenPublic = Math.max(state.seenPublic, log.length);
}

function mergePrivate(events) {
  if (!events) return;
  for (let i = state.seenPrivate; i < events.length; i++) {
    addLogEntry(renderPrivate(events[i]), "private");
  }
  state.seenPrivate = Math.max(state.seenPrivate, events.length);
}

function trackEvent(e) {
  if (e.event === "council_statement") {
    state.latestStatement[e.speaker] = e;
    clearThinking();
  } else if (e.event === "player_eliminated") {
    state.dead[e.player] = {
      role: e.revealed_role, faction: e.revealed_faction, wiped: e.wiped,
    };
  } else if (e.event === "realignment_occurred") {
    state.latestStatement = {};  // old words, old loyalties
    flash("A realignment has occurred", 2400);
  }
}

function factionSpan(f) {
  return `<span class="${f}-text">${f}</span>`;
}

function renderPublic(e) {
  const r = `<span class="round-tag">R${e.round ?? ""}</span>`;
  switch (e.event) {
    case "game_started":
      return `${r}The table is set: ${e.players.join(", ")}.`;
    case "night_passed":
      return `${r}Night passes without a sound.`;
    case "realignment_occurred":
      return `${r}A REALIGNMENT HAS OCCURRED. Allegiances may have shifted.`;
    case "realignment_skipped":
      return `${r}No realignment. Next possible in ${e.next_in} round${e.next_in > 1 ? "s" : ""}.`;
    case "council_statement": {
      let extra = "";
      if (e.claimed_role) extra += ` <em class="dim">(claims ${e.claimed_role})</em>`;
      if (e.accused) extra += ` <em class="dim">(accuses ${e.accused})</em>`;
      return `${r}<span class="who">${e.speaker}:</span> “${escapeHtml(e.statement)}”${extra}`;
    }
    case "vote_result": {
      const votes = Object.entries(e.votes).map(([v, t]) => `${v}→${t}`).join(", ");
      const out = e.tied ? "Tie — nobody is banished." : `<span class="who">${e.eliminated}</span> is banished.`;
      return `${r}Votes: ${votes}. ${out}`;
    }
    case "player_eliminated":
      if (e.wiped)
        return `${r}<span class="who">${e.player}</span>'s body was WIPED CLEAN — role and faction unknown.`;
      return `${r}<span class="who">${e.player}</span> was ${e.revealed_role} — ${factionSpan(e.revealed_faction)}.`;
    case "game_over":
      return `GAME OVER — ${factionSpan(e.winner)} wins. Survivors: ${e.survivors.join(", ")}.`;
    default:
      return JSON.stringify(e);
  }
}

function renderPrivate(e) {
  switch (e.event) {
    case "role_assigned":
      return `You are the <span class="who">${e.role}</span>, ${factionSpan(e.faction)}.`;
    case "anchor_notice":
      return e.note;
    case "seer_result":
      return `<span class="round-tag">R${e.round}</span>You peeked <span class="who">${e.target}</span> → ${factionSpan(e.faction)}.`;
    case "you_were_flipped":
      return `<span class="round-tag">R${e.round}</span>YOU WERE FLIPPED. You now serve ${factionSpan(e.new_faction)}.`;
    case "agent_flip_confirmed":
      return `<span class="round-tag">R${e.round}</span>Flip delivered on <span class="who">${e.target}</span>.`;
    case "mirror_copied":
      return `<span class="round-tag">R${e.round}</span>You copied <span class="who">${e.target}</span> → they are the ${e.copied_role}.`;
    case "cleaner_wipe_applied":
      return `<span class="round-tag">R${e.round}</span>Your wipe erased <span class="who">${e.target}</span>'s corpse.`;
    default:
      return JSON.stringify(e);
  }
}

function logClass(e) {
  if (e.event === "realignment_occurred") return "realign";
  if (e.event === "player_eliminated" || e.event === "game_over") return "death";
  return "";
}

function addLogEntry(html, cls) {
  const el = document.createElement("div");
  el.className = `log-entry ${cls || ""}`;
  el.innerHTML = html;
  $("#log").appendChild(el);
  el.scrollIntoView({ block: "nearest" });
}

function escapeHtml(s) {
  const d = document.createElement("span");
  d.textContent = s;
  return d.innerHTML;
}

/* --- seats -------------------------------------------------------------------- */

function buildSeats() {
  const table = $("#table");
  table.innerHTML = "";
  for (const pid of state.players) {
    const seat = document.createElement("div");
    seat.className = "seat" + (pid === state.you ? " you" : "");
    seat.id = `seat-${pid}`;
    seat.innerHTML = `
      <div class="seat-head">
        <div class="avatar">${pid[0].toUpperCase()}</div>
        <div>
          <div class="seat-name">${pid}${pid === state.you ? " (you)" : ""}</div>
          <div class="seat-sub">${PERSONA_SUB[pid] || ""}</div>
        </div>
      </div>
      <div class="seat-badges"></div>
      <div class="bubble"></div>`;
    table.appendChild(seat);
  }
}

function renderSeats(living) {
  for (const pid of state.players) {
    const seat = $(`#seat-${pid}`);
    if (!seat) continue;
    const dead = !living.includes(pid);
    seat.classList.toggle("dead", dead);
    const badges = seat.querySelector(".seat-badges");
    const bubble = seat.querySelector(".bubble");
    badges.innerHTML = "";
    if (dead) {
      const info = state.dead[pid];
      const b = document.createElement("span");
      if (info && info.wiped) {
        b.className = "badge dead-reveal";
        b.textContent = "wiped — unknown";
      } else if (info && info.role) {
        b.className = `badge dead-reveal ${info.faction}`;
        b.textContent = `was ${info.role} · ${info.faction}`;
      } else {
        b.className = "badge";
        b.textContent = "eliminated";
      }
      badges.appendChild(b);
      bubble.textContent = "";
      continue;
    }
    const st = state.latestStatement[pid];
    if (st) {
      bubble.textContent = `“${st.statement}”`;
      if (st.claimed_role) badges.insertAdjacentHTML("beforeend",
        `<span class="badge claim">claims ${st.claimed_role}</span>`);
      if (st.accused) badges.insertAdjacentHTML("beforeend",
        `<span class="badge accuse">accuses ${st.accused}</span>`);
    } else {
      bubble.textContent = "";
    }
  }
}

function showThinking(pid) {
  clearThinking();
  const seat = $(`#seat-${pid}`);
  if (!seat) return;
  seat.classList.add("thinking");
  seat.querySelector(".seat-badges").insertAdjacentHTML("beforeend",
    `<span class="badge thinking-dots" id="thinking-badge">deciding</span>`);
}

function clearThinking() {
  document.querySelectorAll(".seat.thinking").forEach((s) => s.classList.remove("thinking"));
  const b = $("#thinking-badge");
  if (b) b.remove();
}

/* --- action dock ------------------------------------------------------------------ */

function showPrompt(msg) {
  const view = msg.view;
  const dock = $("#dock");
  const body = $("#dock-body");
  $("#dock-notes").textContent = (view.notes || []).join("  ·  ");
  body.innerHTML = "";
  dock.classList.remove("hidden");

  const others = view.living_players.filter((p) => p !== view.you);

  if (msg.kind === "night") {
    const power = view.legal_actions.find((a) => a !== "pass");
    $("#dock-title").textContent = "Night — your move";
    if (!power) {
      addButton(body, "Sleep through the night", () => sendAction({ action: "pass" }), true);
    } else if (power === "seer_peek") {
      pickRow(body, "Peek:", others, (t) => sendAction({ action: "seer_peek", target: t }));
      addButton(body, "Pass", () => sendAction({ action: "pass" }));
    } else if (power === "cleaner_arm") {
      addButton(body, "Arm a wipe", () => sendAction({ action: "cleaner_arm", arm: true }), true);
      addButton(body, "Pass", () => sendAction({ action: "pass" }));
    } else if (power === "mirror_copy") {
      pickRow(body, "Copy:", others, (t) => sendAction({ action: "mirror_copy", target: t }));
      addButton(body, "Pass", () => sendAction({ action: "pass" }));
    }
  } else if (msg.kind === "flip") {
    $("#dock-title").textContent = "Realignment — choose who flips";
    pickRow(body, "Flip:", view.living_players,
      (t) => sendAction({ target: t }),
      (t) => t === view.you ? `${t} (cover)` : t);
  } else if (msg.kind === "statement") {
    $("#dock-title").textContent = "Council — say your piece";
    const ta = document.createElement("textarea");
    ta.maxLength = 600;
    ta.placeholder = "Claim, accuse, defend, or lie…";
    body.appendChild(ta);
    const claim = selectRow(body, "Claim role:",
      ["—", "seer", "agent", "cleaner", "anchor", "mirror", "foot_soldier"]);
    const accuse = selectRow(body, "Accuse:", ["—", ...others]);
    addButton(body, "Speak", () => sendAction({
      statement: ta.value.trim() || "…",
      claimed_role: claim.value === "—" ? null : claim.value,
      accused: accuse.value === "—" ? null : accuse.value,
    }), true);
    ta.focus();
  } else if (msg.kind === "vote") {
    $("#dock-title").textContent = "Vote — banish one player";
    pickRow(body, "Banish:", others, (t) => sendAction({ target: t }), null, true);
  }
}

function addButton(parent, label, onclick, primary) {
  const b = document.createElement("button");
  b.textContent = label;
  if (primary) b.classList.add("primary");
  b.onclick = onclick;
  parent.appendChild(b);
  return b;
}

function pickRow(parent, label, options, onpick, render, danger) {
  const row = document.createElement("div");
  row.className = "pick-row";
  row.insertAdjacentHTML("beforeend", `<span class="dock-label">${label}</span>`);
  for (const opt of options) {
    const b = addButton(row, render ? render(opt) : opt, () => onpick(opt));
    if (danger) b.classList.add("danger-pick");
  }
  parent.appendChild(row);
}

function selectRow(parent, label, options) {
  const row = document.createElement("div");
  row.className = "pick-row";
  row.insertAdjacentHTML("beforeend", `<span class="dock-label">${label}</span>`);
  const sel = document.createElement("select");
  for (const opt of options) {
    const o = document.createElement("option");
    o.value = o.textContent = opt;
    sel.appendChild(o);
  }
  row.appendChild(sel);
  parent.appendChild(row);
  return sel;
}

/* --- overlays -------------------------------------------------------------------------- */

function showRoleCard() {
  $("#rolecard-role").textContent = state.role.replace("_", " ");
  const f = $("#rolecard-faction");
  f.innerHTML = `Faction: ${factionSpan(state.faction)}`;
  $("#rolecard-power").textContent = ROLE_INFO[state.role] || "";
  $("#rolecard").classList.remove("hidden");
}

function showGameOver(msg) {
  clearThinking();
  $("#dock").classList.add("hidden");
  const title = $("#gameover-title");
  title.innerHTML = `${factionSpan(msg.winner)} wins`;
  const roster = $("#roster");
  roster.innerHTML = "<tr><th>Player</th><th>Role</th><th>Faction</th><th></th></tr>";
  for (const row of msg.roster) {
    roster.insertAdjacentHTML("beforeend",
      `<tr>
        <td>${row.player}${row.player === state.you ? " (you)" : ""}</td>
        <td>${row.role.replace("_", " ")}</td>
        <td class="${row.faction}-text">${row.faction}</td>
        <td class="dim">${row.alive ? "survived" : "eliminated"}</td>
      </tr>`);
  }
  $("#gameover").classList.remove("hidden");
}

function flash(html, ms) {
  const el = $("#flash");
  el.innerHTML = html;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), ms);
}

/* --- lobby wiring ----------------------------------------------------------------------- */

function lobbyMsg(spectate) {
  return {
    type: "new_game",
    seed: $("#seed").value,
    model: $("#model").value,
    bots: $("#bots").value,
    spectate,
  };
}

$("#btn-play").onclick = () => connect(lobbyMsg(false));
$("#btn-spectate").onclick = () => connect(lobbyMsg(true));
$("#btn-rolecard-close").onclick = () => $("#rolecard").classList.add("hidden");
$("#btn-again").onclick = () => location.reload();
$("#role-chip").onclick = () => state.role && showRoleCard();
