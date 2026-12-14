"use strict";
const $ = id => document.getElementById(id);
const example = JSON.parse($("fixture").textContent);
const drawer = $("drawer");
let yearData;
const defaults = () => ({
  page: "Replay",
  year: false,
  index: 0,
  owner: "All",
  slots: 2,
  gap: false,
  choice: "",
  revealed: false,
  search: "",
  filter: "All accounts",
  sort: "recent",
  desc: true,
  offset: 0
});
let state = defaults();
const policies = {
  active: "Active people",
  growth: "Growing teams"
};
const labels = {
  suppressed: "Suppressed",
  open_opportunity: "Open deal",
  capacity_cut: "Below cutoff",
  cooldown: "Cooldown",
  excluded: "Excluded",
  selected: "Selected",
  enterprise: "Enterprise",
  positive: "Qualified",
  negative: "No match",
  unknown: "Unknown",
  pending: "Pending"
};
const paths = {
  Replay: "M3 12a9 9 0 1 0 2.6-6.4L3 8m0-5v5h5M12 7v5l3 2",
  Accounts: "M4 21V4h10v17m0-12h6v12M2 21h20M8 8h2m-2 4h2m-2 4h2",
  "Data quality": "M12 2 3 6v6c0 5 5 8 9 10 4-2 9-5 9-10V6zM8 12l3 3 5-6",
  calendar: "M4 5h16v16H4zM8 3v4m8-4v4M4 10h16",
  user: "M15 7a3 3 0 1 1-6 0 3 3 0 0 1 6 0M5 20v-2a7 5 0 0 1 14 0v2",
  people: "M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0M2 20v-2a6.5 5 0 0 1 13 0v2M16 4a3.4 3.4 0 0 1 0 7m2 3q4 1 4 6",
  growth: "M3 17 10 10l4 4 7-9m-6 0h6v6",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  prev: "m15 6-6 6 6 6",
  next: "m9 6 6 6-6 6",
  down: "m6 9 6 6 6-6",
  plus: "M5 12h14M12 5v14",
  minus: "M5 12h14",
  close: "M6 6l12 12M18 6 6 18",
  eye: "M2 12q10-15 20 0-10 15-20 0M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  search: "M17 10A7 7 0 1 1 3 10a7 7 0 0 1 14 0m-2 5 6 6",
  filter: "M3 6h18M6 12h12m-9 6h6",
  check: "m4 12 5 5L20 6",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6M12 7h.01",
  up: "M12 19V5m-5 5 5-5 5 5",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  bars: "M5 19V9m7 10V4m7 15v-7",
  swap: "M3 8h17l-4-4M21 16H4l4 4",
};

function icon(id, size = 16) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[id]}"/></svg>`;
}
const marks = {
  Atlas: ["#354ecb", "M3 19 11 4l3 6-5 9zm9 0 4-7 5 7z"],
  Birch: ["#188764", "M12 2 5 11h3l-5 6h8v4h2v-4h8l-5-6h3z"],
  Cove: ["#0585bc", "M3 10Q8 5 12 9t9-1v4q-5 5-9 1t-9 1zm0 6q5-5 9-1t9-1v3q-5 5-9 1t-9 1z"],
  Delta: ["#dc782f", "M2 20 12 3l10 17zm7-4h6l-3-6z"],
  Ember: ["#e1584f", "M12 2q9 8 7 14-6 11-14 0Q3 12 9 8l1 4q4-4 2-10"],
  Fjord: ["#616b85", "M5 4h15l-3 5h-7v3h6l-2 4h-4v5H5z"]
};

function mark(key) {
  const m = marks[key];
  const hue = (key.charCodeAt(1) * 63 + key.charCodeAt(4)) % 340;
  return `<span class="mark" style="background:${m ? m[0] : "hsl("+hue+" 44% 43%)"}">${m ? `<svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><path fill="white" fill-rule="evenodd" d="${m[1]}"/></svg>` : key[0]}</span>`;
}
const button = (action, label, cls = "", attrs = "") => `<button data-action="${action}" class="${cls}" ${attrs}>${label}</button>`;
const control = (id, label, content, options) => `<label class="control">${content}${icon("down",14)}<select aria-label="${label}" id="${id}">${options.map(([key,name,selected])=>`<option value="${key}" ${selected?"selected":""}>${name}</option>`).join("")}</select></label>`;
const tool = (name, action, title, disabled = false) => button(action, icon(name), "icon", `aria-label="${title}" title="${title}" ${disabled?"disabled":""}`);
const date = v => new Date(v).toLocaleDateString("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  timeZone: "UTC"
});
const format = (n, suffix = "") => n == null ? "—" : n + suffix;
const current = () => (state.year ? yearData : example)[state.slots + (state.gap ? "-gap" : "")];
const week = () => current().weeks[state.index];
const inScope = row => state.owner === "All" || row.owner === state.owner;
const metric = () => week().metrics[state.owner];
const rowsFor = policy => week().decisions.filter(d => inScope(d) && d.policy === policy);
const nameButton = name => button("account", mark(name) + `<span>${name}</span>`, "flat", `data-key="${name}"`);
const delta = n => `<span class="delta ${n<0?"down":""}">${n>0?"+":""}${n}</span>`;
const chip = (str, cls = "") => `<span class="chip ${cls}">${str}</span>`;
const outcomeChip = outcome => outcome ? chip(labels[outcome.label], {
  positive: "green",
  unknown: "gold"
} [outcome.label] || "") : "—";

function decisionChip(decision) {
  const label = labels[decision.reason] || labels[decision.status];
  if (decision.status === "selected") return chip(icon("check", 13) + label, "tonechip");
  return chip(label, decision.status === "cooldown" ? "gold" : "");
}

function controls() {
  const s = state;
  const steps = s.year ? [5, 10, 20] : [1, 2, 3, 4];
  const dates = current().weeks;
  const owners = ["All", ...Object.keys(week().capacity)];
  return `<div class="title"><div><h1>${s.page==="Replay"?"Sales replay":s.page}</h1>
    <p>${s.page==="Replay"?"Compare who gets a sales review when every slot counts.":s.page==="Accounts"?"Inspect product adoption and eligibility at the decision cutoff.":"Check the limits of the evidence behind each decision."}</p></div>
    <div class="switch" aria-label="Dataset">${button("small","Two-week replay",s.year?"":"on",`aria-pressed="${!s.year}"`)}
    ${button("large","Portfolio year",s.year?"on":"",`aria-pressed="${s.year}"`)}</div></div>
    <div class="tool"><div class="dates">${tool("prev","prev","Previous cutoff",s.index===0)}
    ${control("date","Decision cutoff",icon("calendar")+date(week().cutoff),dates.map((w,i)=>[i,date(w.cutoff),s.index===i]))}
    ${tool("next","next","Next cutoff",s.index===dates.length-1)}</div>
    ${control("owner","Account owner",icon("user")+(s.owner==="All"?"All owners":s.owner),owners.map(o=>[o,o==="All"?"All owners":o,s.owner===o]))}
    <span class="divider"></span><div class="pair"><span class="sub">${s.year?"Slots per owner":"Morgan · Jun 1 slots"}</span>
    <div class="stepper">${tool("minus","less","Decrease capacity",s.slots===steps[0])}<b>${s.slots}</b>${tool("plus","more","Increase capacity",s.slots===steps.at(-1))}</div></div>
    <div class="spacer"></div>
    ${s.year?"":control("coverage","Outcome coverage",icon("Data quality")+(s.gap?"Delta missing":"Full coverage"),[["full","Full coverage",!s.gap],["gap","Delta missing",s.gap]])}
    ${button("reset",icon("Replay",15)+"Reset","flat",'aria-label="Reset replay"')}</div>`;
}

function prompt() {
  const s = state,
    totals = metric();
  const last = s.index === current().weeks.length - 1;
  if (s.revealed) {
    const diff = totals.growth.credits - totals.active.credits;
    const title = totals.comparable !== totals.slots ? "Incomplete follow-up limits this comparison" :
      diff ? `${diff>0?"Growing teams":"Active people"} found ${Math.abs(diff)} more qualified account${Math.abs(diff)===1?"":"s"}` :
      `Both policies found ${totals.active.credits} qualified account${totals.active.credits===1?"":"s"}`;
    return `<section class="callout"><div><h2>${title}</h2>
      <p>${s.choice?"Your pick · "+s.choice+" · "+labels[current().weeks[0].outcomes[s.choice].label]+" &nbsp; · &nbsp; ":""}Through ${date(week().cutoff)} · ${totals.comparable} of ${totals.slots} slots comparable · 60-day follow-up</p></div>
      <div class="pick">${button("hide","Hide outcomes")}
      ${last?button("results","View scorecard "+icon("arrow"),"primary"):button("next","Next cutoff "+icon("arrow"),"primary")}</div></section>`;
  }
  const contest = !s.year && s.index === 0 && s.slots === 2 && s.owner !== "Riley";
  return `<section class="callout"><div><h2>${contest?"Who gets Morgan’s remaining slot?":"Which policy makes better use of these slots?"}</h2>
    <p>${contest?"Both policies pick Birch. Choose Atlas or Cove, then reveal the next 60 days.":"Review the queues, then check which accounts qualified within 60 days."}</p></div>
    <div class="pick">${contest ? ["Atlas","Cove"].map(k=>button(k,mark(k)+k+(s.choice===k?icon("check"):""),"",`aria-pressed="${s.choice===k}"`)).join("") : ""}
    ${button("reveal",icon("eye",17)+"Reveal outcomes","primary",contest&&!s.choice?'disabled title="Pick Atlas or Cove first"':"")}</div></section>`;
}

function policyPanel(id, accounts) {
  const base = id === "active";
  const chosen = rowsFor(id).filter(d => d.status === "selected");
  const budget = Object.entries(week().capacity).reduce((sum, [o, n]) => sum + (state.owner === "All" || o === state.owner ? n : 0), 0);
  const stats = metric()[id];
  const ceiling = Math.max(12, ...accounts.map(a => a.recent));
  chosen.sort((a, b) => a.owner.localeCompare(b.owner) || a.rank - b.rank);
  const byName = new Map(accounts.map(a => [a.account_id, a]));
  const others = new Set(rowsFor(base ? "growth" : "active").filter(d => d.status === "selected").map(d => d.account_id));
  const items = chosen.map(d => {
    const a = byName.get(d.account_id);
    const bar = Array.from({
      length: ceiling
    }, (_, i) => `<i class="${i<a.repeat?"repeat":i<a.recent?"filled":""}"></i>`).join("");
    return `<tr class="${others.has(a.account_id)?"":"unique"}" data-account="${a.account_id}"><td><div class="name"><span class="rank" title="Rank within ${d.owner}’s book">${d.rank}</span><div>${nameButton(a.account_id)}<small class="mobileOwner">${a.owner}</small></div></div></td>
      <td class="ownercol sub">${d.owner}</td><td><div class="people" title="${a.repeat} repeat · ${a.recent-a.repeat} single-day"><div class="meter">${bar}</div><b>${a.recent}</b></div></td>
      <td>${state.revealed?outcomeChip(week().outcomes[a.account_id]):delta(a.growth)}</td></tr>`;
  }).join("");
  return `<section class="panel policy ${id}"><div class="row polhead">
    <div class="word"><span class="tone">${icon(base?"people":"growth",21)}</span>
    <div><h2>${policies[id]}</h2><p>${base?"Most active people first":"Sustained growth first"}</p></div></div>
    ${chip(chosen.length+" / "+budget+" slots","tonechip")}</div>
    <div class="scroll"><table><thead><tr><th>Account</th><th class="ownercol">Owner</th><th>Active people</th><th>${state.revealed?"Outcome":"Net growth"}</th></tr></thead>
    <tbody>${items}</tbody></table></div>
    ${budget>chosen.length?`<div class="idle">${budget-chosen.length} idle · ${button("idle","Why unused?","flat textbtn")}</div>`:""}
    <div class="legend"><span><i class="dot"></i>Repeat</span><span><i class="dot light"></i>Single-day</span>
    ${button("rules",icon("info",14)+"Policy rules","flat spacer")}</div>
    ${state.revealed?`<div class="score"><div class="row"><div><strong>${stats.credits}</strong> qualified · ${format(stats.precision,"%")} precision</div>
    ${button("results","Scorecard "+icon("next",13),"flat")}</div>
    <p>${format(stats.yield)} per 100 slots · ${format(stats.lead_days," days")} median lead time · cumulative</p></div>`:""}</section>`;
}

function evidenceTable() {
  const s = state,
    data = week();
  const decisions = Object.fromEntries(Object.keys(policies).map(p => [p, new Map(rowsFor(p).map(d => [d.account_id, d]))]));
  const filtered = data.accounts.filter(inScope).filter(a => {
    const key = a.account_id;
    const left = decisions.active.get(key).status === "selected";
    const right = decisions.growth.get(key).status === "selected";
    const match = {
      "All accounts": true,
      "Different picks": left !== right,
      "Both policies": left && right,
      "Neither policy": !left && !right,
      "Excluded": !!a.blocked
    };
    return key.toLowerCase().includes(s.search.toLowerCase()) && match[s.filter];
  });
  const columns = {
    account_id: "Account",
    owner: "Owner",
    previous: "Prior 14d",
    recent: "Active 14d",
    growth: "Growth",
    repeat: "Repeat"
  };
  const keys = Object.keys(columns);
  const cmp = (a, b) => typeof a === "string" ? a.localeCompare(b) : a - b;
  filtered.sort((a, b) => cmp(a[s.sort], b[s.sort]) * (s.desc ? -1 : 1) || cmp(a.account_id, b.account_id));
  const sortHead = keys.map(k => `<th aria-sort="${s.sort!==k?"none":s.desc?"descending":"ascending"}">${button("sort",columns[k]+(k===s.sort?icon(s.desc?"down":"up",13):""),"sort",`data-key="${k}"`)}</th>`).join("");
  const body = filtered.slice(s.offset, s.offset + 12).map(a => {
    const key = a.account_id;
    return `<tr data-account="${key}"><td>${nameButton(key)}</td><td class="sub">${a.owner}</td>
      <td>${a.previous}</td><td><b>${a.recent}</b></td><td>${delta(a.growth)}</td><td>${a.repeat}</td>
      ${Object.keys(policies).map(p=>`<td class="policy ${p}">${decisionChip(decisions[p].get(key))}</td>`).join("")}
      ${s.revealed?`<td>${outcomeChip(data.outcomes[key])}</td>`:""}<td class="chev">${icon("next",14)}</td></tr>`;
  }).join("");
  return `<div class="scroll"><table><thead><tr>${sortHead}<th>Active people</th><th>Growing teams</th>${s.revealed?"<th>Outcome</th>":""}<th></th></tr></thead><tbody>${body}</tbody></table></div>
    ${body?"":'<div class="empty">No matching accounts. Try a different name or filter.</div>'}
    <div class="foot"><span>${filtered.length?`${s.offset+1}–${Math.min(filtered.length,s.offset+12)} of `:""}${filtered.length.toLocaleString()} accounts</span>
    ${filtered.length>12?`<div class="pair">${tool("prev","back","Previous page",!s.offset)}${tool("next","forward","Next page",s.offset+12>=filtered.length)}</div>`:"<span>Open an account for evidence</span>"}</div>`;
}

function evidence() {
  const filters = ["All accounts", "Different picks", "Both policies", "Neither policy", "Excluded"];
  return `<section class="panel"><div class="row tablehead"><h2>Account evidence<span class="total">${week().accounts.filter(inScope).length.toLocaleString()}</span></h2>
    <div class="pair"><label class="search">${icon("search")}<input type="search" id="search" placeholder="Search accounts" aria-label="Search accounts"></label>
    ${control("filter","Account filter",icon("filter")+state.filter,filters.map(f=>[f,f,f===state.filter]))}</div></div>
    <div id="listing">${evidenceTable()}</div></section>`;
}
const kv = (key, value) => `<div class="row"><span>${key}</span><b>${value}</b></div>`;

function quality() {
  const w = week(),
    m = metric();
  return `<div class="grid">
    <section class="panel audit"><h2>Decision evidence</h2><p>All owners · 28 days through the 09:00 UTC cutoff</p>
      ${kv("Accepted events",w.quality.accepted.toLocaleString())}
      ${kv("Account roster",w.accounts.length.toLocaleString())}
      ${kv("Unresolved workspaces",w.unresolved.length)}
      ${kv("Commercially excluded",w.accounts.filter(a=>a.blocked).length)}
      <p>Direct account IDs · human actors · completed workflows. Each person counts once per account per window.</p>
      ${!state.year&&state.revealed?'<p>Cove audit · An event on May 30 arrived June 2. The June 1 review excluded it. The later review includes it without changing the number of people.</p>':""}
    </section><section class="panel audit"><h2>Outcome coverage</h2>
    <p>${state.owner} · cumulative through ${date(w.cutoff)}</p>
    ${kv("Comparable review slots",m.comparable+" / "+m.slots)}
    ${kv("Outcome window","60 days + 7 days reporting delay")}
    ${kv("Audit date",date(current().audit))}
    <p>${state.gap?"Delta lacks independent follow-up. Each affected Morgan week is excluded from both comparisons, including known outcomes. Original allocations stay intact.":"Each eligible account has independent synthetic follow-up, including accounts outside the queue."}</p>
    <p>Missing data is unknown. A zero requires complete follow-up.</p></section></div>
    <section class="panel audit"><h2>Interpretation</h2>
    <p>These are simulated selections against synthetic commercial history. Each credit requires a new enterprise opportunity created after selection and qualified within 60 days. Observed associations cannot establish the impact of outreach.</p>
    <p>Cutoffs use event time and observation time. A 63-day cooldown follows the account across owners. Each policy and staffing scenario has its own history.</p>
    <p>${state.year?"The portfolio contains twelve four-week snapshots and eight sellers, starting without prior reviews.":"The example starts with an empty review history and uses two weekly decisions."}</p>
    ${button("guide","Analyze your own export "+icon("arrow"),"flat textbtn")}</section>`;
}

function comparison() {
  const s = state;
  const runs = s.year ? yearData : example;
  const levels = s.year ? [5, 10, 20] : [1, 2, 3, 4];
  const metrics = levels.map(n => runs[n + (s.gap ? "-gap" : "")].weeks[s.index].metrics[s.owner]);
  const max = Math.max(1, ...metrics.flatMap(m => [m.active.credits, m.growth.credits]));
  const bars = levels.map((n, i) => {
    const m = metrics[i];
    const lines = Object.keys(policies).map(p => `<span class="policy ${p}"><span class="track"><b style="width:${m[p].credits*100/max}%"></b></span><b>${m[p].credits}</b></span>`).join("");
    return button("budget", `<span>${n} slot${n===1?"":"s"}</span>${lines}`, "budget" + (n === s.slots ? " on" : ""), `data-key="${n}" aria-label="${n} slots, Active people ${m.active.credits}, Growing teams ${m.growth.credits}" aria-pressed="${n===s.slots}"`);
  }).join("");
  const picked = p => new Set(rowsFor(p).filter(d => d.status === "selected").map(d => d.account_id));
  const left = picked("active"),
    right = picked("growth");
  const diff = (a, b) => [...a].filter(key => !b.has(key));
  const gained = diff(right, left),
    displaced = diff(left, right);
  const listing = (title, keys) => `<div><h3>${title} · ${keys.length}</h3><div class="names">${keys.slice(0,4).map(nameButton).join("")||"None"}${keys.length>4?button("differences","View all","flat textbtn"):""}</div></div>`;
  return `<div class="grid analysis"><section class="panel audit"><h2>What changed at this cutoff?</h2><p>Switching from active people to growing teams</p>
    <div class="diff">${listing("Added",gained)}${listing("Displaced",displaced)}</div></section>
    <section class="panel audit"><div class="row"><h2>Capacity sensitivity</h2><div class="pair"><span class="policy active sub"><i class="dot"></i> Active</span><span class="policy growth sub"><i class="dot"></i> Growth</span></div></div>
    <p>Qualified accounts to date · vary ${s.year?"slots per seller":"Morgan’s June 1 slots"}</p><div class="budgets">${bars}</div></section></div>`;
}

function render() {
  $("tabs").innerHTML = ["Replay", "Accounts", "Data quality"].map(p => button(p, icon(p, 17) + p, p === state.page ? "on" : "", p === state.page ? 'aria-current="page"' : "")).join("");
  $("export").innerHTML = icon("download") + "Export";
  const accounts = week().accounts.filter(inScope);
  $("app").innerHTML = controls() + (state.page === "Replay" ? prompt() + `<div class="grid">${policyPanel("active",accounts)}${policyPanel("growth",accounts)}</div>` + (state.revealed ? comparison() : "") : "") +
    (state.page === "Data quality" ? quality() : evidence()) +
    `<div class="row" style="margin-top:18px"><small>Synthetic data · 09:00 UTC cutoff</small>${button("guide","Use local data "+icon("arrow",14),"flat textbtn")}</div>`;
  if ($("search")) $("search").value = state.search;
}

function openPanel(title, html) {
  drawer.innerHTML = `<div class="row"><h2 id="dialog-title">${title}</h2>${tool("close","close","Close")}</div>${html}`;
  drawer.showModal();
  drawer.scrollTop = 0;
}

function details(key) {
  const a = week().accounts.find(row => row.account_id === key);
  const outcome = week().outcomes[key];
  const max = Math.max(1, a.previous, a.recent);
  const chart = [
    ["Prior 14 days", a.previous],
    ["Recent 14 days", a.recent],
    ["Repeat people", a.repeat]
  ].map(([l, n]) =>
    `<div class="row"><span style="width:105px">${l}</span><div class="track"><b style="width:${100*n/max}%"></b></div><b>${n}</b></div>`).join("");
  const decisions = Object.keys(policies).map(id => {
    const d = rowsFor(id).find(row => row.account_id === key);
    const prior = current().weeks.slice(0, state.index).reverse().find(w => w.decisions.some(x => x.account_id === key && x.policy === id && x.status === "selected"));
    const alternate = week().decisions.find(row => row.policy !== id && row.account_id === key);
    const swap = week().decisions.find(row => row.owner === d.owner && row.policy !== id && row.status === "selected" && !rowsFor(id).some(other => other.account_id === row.account_id && other.status === "selected"));
    const context = d.status === "selected" && alternate.status !== "selected" && swap ? " Other queue includes " + swap.account_id + " instead." : "";
    const reasons = {
      fallback: "Filled in active-person order after growing teams.",
      growing_team: "Met all growth and repeat criteria.",
      breadth: "Ordered by active people.",
      below_owner_cutoff: "Outside the available review slots.",
      suppressed: "Explicitly suppressed in the account snapshot.",
      open_opportunity: "A deal was already open at this cutoff.",
      cooldown: `Reviewed ${prior?date(prior.cutoff):"earlier"} · available again ${d.until?date(d.until):"later"}.`,
      no_activity: "No recent human activity."
    };
    return `<div class="block policy ${id}"><div class="row"><b>${policies[id]}</b>${decisionChip(d)}</div>
      <p>${d.rank?"Rank "+d.rank+" · "+d.slots+" available slots. ":""}${reasons[d.reason]||d.reason}${context}</p></div>`;
  }).join("");
  const checks = [
    [a.breadth_met, "4+ active people"],
    [a.growth_met, "Net growth of 3+"],
    [a.repeat_met, "3+ repeat people"]
  ];
  openPanel(`<span class="word">${mark(key)}${key}</span>`, `<p>${a.owner} · ${date(week().cutoff)} · 09:00 UTC</p>
    <div class="block"><h3>Adoption evidence</h3>${chart}
    <p>${a.actions} completed workflows in 28 days · ${format(a.concentration,"%")} from the most active person in the recent window</p></div>
    <div class="block"><h3>Growing team criteria</h3>${checks.map(([ok,l])=>kv(l,chip(ok?"Met":"Missed",ok?"green":"gold"))).join("")}</div>
    ${decisions}<div class="block"><h3>Suggested check</h3>
    <p>${a.blocked?"Verify the existing restriction with the account owner before taking further action.":a.growing?"Check whether newly active teams need shared administration. Confirm the relationship with a workspace admin.":"Check whether usage extends beyond the most active person before considering a team rollout."}</p></div>
    ${state.revealed&&outcome?`<div class="block"><h3>60-day follow-up</h3>${outcomeChip(outcome)}
      ${outcome.opportunity?kv("Opportunity",outcome.opportunity)+kv("Created",date(outcome.created))+kv("Qualified",date(outcome.qualified)):""}
      <p>${outcome.label==="unknown"?"Independent follow-up missing.":"An opportunity earns credit only for a qualifying selection in a comparable owner period."}</p></div>`:""}
    <div class="block"><h3>Provenance</h3><p>Direct account ID · workflow_completed · human actors · sample event ${a.sample||"unavailable"}</p>
    ${state.revealed&&key==="Cove"?'<p>Late arrival · May 30 event received June 2. Excluded from June 1.</p>':""}</div>`);
}

function scorecard() {
  const m = metric();
  openPanel("Cumulative scorecard", `<p>${state.owner} · through ${date(week().cutoff)} · audited ${date(current().audit)}</p>
    <div class="block">${kv("Comparable slots",m.comparable+" of "+m.slots)}${kv("Reachable qualified accounts",m.reachable)}
    ${m.comparable!==m.slots?"<p>Incomplete coverage. Excluded books affect both policies. Avoid calling a winner.</p>":""}</div>
    ${Object.keys(policies).map(p=>{
      const v=m[p];
      return `<div class="block policy ${p}"><h3>${policies[p]}</h3>
      ${kv("Qualified accounts",v.credits)}${kv("All reviews / idle slots",v.selected+" / "+v.idle)}
      ${kv("Qualified per 100 comparable slots",format(v.yield))}
      <div class="track"><b style="width:${v.yield||0}%"></b></div>
      ${kv("Precision",format(v.precision,"%"))}${kv("Capture rate",format(v.capture,"%"))}
      ${kv("Median time to creation",format(v.lead_days," days"))}
      ${kv("Missing-data range per 100 slots",v.bounds.join(" – "))}</div>`;
    }).join("")}
    <p>Counts use distinct credited accounts. The range includes all matured slots with unknown outcomes counted first as misses and then as possible hits. These synthetic outcomes illustrate historical association only.</p>`);
}

function download(kind) {
  const w = week();
  const data = w.decisions.filter(inScope).map(d => {
    const a = w.accounts.find(r => r.account_id === d.account_id);
    return {
      cutoff: w.cutoff,
      ...d,
      recent: a.recent,
      previous: a.previous,
      repeat: a.repeat,
      growth: a.growth,
      ...(state.revealed ? {
        outcome: w.outcomes[d.account_id]?.label || "",
        comparable: w.books[d.owner].label
      } : {})
    };
  });
  const headers = Object.keys(data[0]);
  const csv = [headers.join(","), ...data.map(d => headers.map(k => '"' + String(d[k] ?? "").replaceAll('"', '""') + '"').join(","))].join("\r\n");
  const range = current().weeks.slice(0, state.index + 1).map(({
    cutoff,
    capacity,
    decisions,
    accounts,
    books,
    outcomes
  }) => ({
    cutoff,
    capacity,
    decisions: decisions.filter(inScope),
    accounts: accounts.filter(inScope),
    ...(state.revealed ? {
      books: Object.fromEntries(Object.entries(books).filter(([owner]) => inScope({
        owner
      }))),
      outcomes: Object.fromEntries(accounts.filter(inScope).filter(a => outcomes[a.account_id]).map(a => [a.account_id, outcomes[a.account_id]]))
    } : {})
  }));
  const json = JSON.stringify({
    synthetic: true,
    owner: state.owner,
    weeks: range,
    summary: state.revealed ? metric() : null
  }, null, 2);
  const url = URL.createObjectURL(new Blob([kind === "csv" ? csv : json], {
    type: kind === "csv" ? "text/csv" : "application/json"
  }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "synthetic-" + w.cutoff.slice(0, 10) + "-" + state.owner + "." + kind;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function resetFilters() {
  state.search = "";
  state.filter = "All accounts";
  state.offset = 0;
}
async function action(name, key) {
  const s = state;
  const steps = s.year ? [5, 10, 20] : [1, 2, 3, 4];
  switch (name) {
    case "close":
      return drawer.close();
    case "Replay":
    case "Accounts":
    case "Data quality":
      s.page = name;
      resetFilters();
      break;
    case "small":
    case "reset":
      state = defaults();
      break;
    case "large":
      if (!yearData) {
        $("notice").textContent = "Loading synthetic portfolio…";
        $("notice").style.display = "block";
        const bytes = Uint8Array.from(atob($("year").textContent), c => c.charCodeAt(0));
        const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
        yearData = await new Response(stream).json();
        $("notice").style.display = "none";
      }
      state = {
        ...defaults(),
        page: s.page,
        year: true,
        slots: 5
      };
      break;
    case "budget":
      s.slots = Number(key);
      s.choice = "";
      break;
    case "differences":
      s.page = "Accounts";
      resetFilters();
      s.filter = "Different picks";
      break;
    case "less":
    case "more":
      s.slots = steps[steps.indexOf(s.slots) + (name === "more" ? 1 : -1)];
      s.choice = "";
      break;
    case "prev":
    case "next":
      s.index += name === "next" ? 1 : -1;
      resetFilters();
      break;
    case "Atlas":
    case "Cove":
      s.choice = name;
      break;
    case "reveal":
      s.revealed = true;
      break;
    case "hide":
      s.revealed = false;
      break;
    case "account":
      return details(key);
    case "results":
      return scorecard();
    case "back":
    case "forward":
      s.offset += name === "forward" ? 12 : -12;
      break;
    case "sort":
      s.desc = s.sort === key ? !s.desc : !["account_id", "owner"].includes(key);
      s.sort = key;
      break;
    case "export":
      return openPanel("Export synthetic data", `<div class="block"><h3>Decision ledger</h3><p>All ${s.owner==="All"?"owners":s.owner+" accounts"} · ${date(week().cutoff)}. Both policies with decisions and evidence. ${s.revealed?"Follow-up included.":"Outcomes hidden."}</p></div>
      <div class="block pair">${button("csv",icon("download")+"Cutoff CSV","primary")}${button("json",icon("download")+"Replay JSON")}</div>
      <p>JSON covers the replay through this date. Table search and status filters only change the screen.</p>`);
    case "csv":
    case "json":
      return download(name);
    case "guide":
      return openPanel("Use local data", `<div class="block"><h3>Start with one export</h3><p>Map account_id, actor_id, event_name and occurred_at. Choose a meaningful action and a timestamp with a UTC offset.</p></div>
      <div class="block"><h3>Run the Python CLI locally</h3><p>Produce an adoption list without CRM credentials. Add dated account history, seller budgets and separately verified opportunity coverage to evaluate policies.</p></div>
      <div class="block"><a class="textbtn" href="https://github.com/stephenstilwell/gtm-product-signals#local-analysis" target="_blank" rel="noopener">Open the setup guide ↗</a><p>This demo uses bundled synthetic records. Your own data stays on your machine.</p></div>`);
    case "idle":
      return openPanel("Unused review slots", Object.entries(week().capacity).filter(([o]) => s.owner === "All" || s.owner === o).map(([o, n]) => {
        const blocked = week().accounts.filter(a => a.owner === o && a.blocked).length;
        return `<div class="block"><h3>${o} · ${n} slots</h3>${Object.keys(policies).map(p=>kv(policies[p],rowsFor(p).filter(d=>d.owner===o&&d.status==="selected").length+" used · "+rowsFor(p).filter(d=>d.owner===o&&d.status==="cooldown").length+" cooling down")).join("")}
      <p>${blocked} excluded. Slots stay with their assigned seller. Review account evidence for each exclusion.</p></div>`;
      }).join(""));
    case "rules":
      return openPanel("Policy rules", `<div class="block"><h3>Active people</h3><p>Rank by distinct people completing a workflow in the latest 14 days. Break ties by account ID.</p></div>
      <div class="block"><h3>Growing teams</h3><p>Prioritize accounts with at least four active people, three net additions over the preceding 14 days and three people active on multiple days. Order these by net growth, then active people and ID. Fill spare slots in active-person order.</p></div>
      <div class="block"><h3>Same constraints</h3><p>Each owner spends one slot per review. A selected account cools down for 63 days in that policy. Open deals and suppressed accounts are excluded. Each staffing scenario replays independently.</p></div>
      <div class="block"><h3>60-day outcome</h3><p>Only a new enterprise opportunity created after review and qualified within 60 days earns credit. Each account earns one credit per policy across the replay.</p></div>`);
  }
  render();
}
document.addEventListener("click", async e => {
  if (e.target === drawer && e.clientX < drawer.getBoundingClientRect().left) return drawer.close();
  const target = e.target.closest("[data-action],[data-account]");
  if (!target) return;
  const {
    action: name,
    key,
    account
  } = target.dataset;
  const isKeyboard = e.detail === 0;
  try {
    await action(name || "account", key || account);
    if (isKeyboard && !drawer.open && !target.isConnected) {
      const next = [...document.querySelectorAll("[data-action]")].find(el => el.dataset.action === name && el.dataset.key === key);
      next?.focus({
        preventScroll: true
      });
    }
  } catch (error) {
    $("notice").textContent = "Unable to load this view. Try a current browser or reset the replay.";
    $("notice").style.display = "block";
    console.error(error);
  }
});
document.addEventListener("change", e => {
  const {
    id,
    value
  } = e.target;
  if (e.target.tagName !== "SELECT") return;
  if (id !== "filter") resetFilters();
  if (id === "filter") {
    state.filter = value;
    state.offset = 0
  }
  if (id === "coverage") state.gap = value === "gap";
  if (id === "owner") {
    state.owner = value;
    state.choice = ""
  }
  if (id === "date") state.index = Number(value);
  render();
  $(id).focus({
    preventScroll: true
  });
});
document.addEventListener("input", e => {
  if (e.target.id === "search") {
    state.search = e.target.value;
    state.offset = 0;
    $("listing").innerHTML = evidenceTable();
  }
});
render();
