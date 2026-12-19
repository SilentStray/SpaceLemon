import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

// Sticker Lists node: tick boxes for the prompt files. The ticks are stored in the hidden "lists" text widget.
const TIERS = ["sfw", "nsfw", "nsfw+", "nsfw++"];

app.registerExtension({
  name: "character_reframe.sticker_lists",
  async nodeCreated(node) {
    if (node.comfyClass !== "CharacterReframeStickerLists") return;
    const W = (n) => node.widgets?.find((w) => w.name === n);
    const ticks = W("lists");
    if (!ticks) return;
    ticks.hidden = true;
    ticks.options = { ...ticks.options, hidden: true };
    ticks.computeSize = () => [0, -4];

    let counts = {}, files = [], shown = null, where = null, typed = null, problem = "", last = null;
    const s = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
    const ticked = () => (ticks.value || "").split("\n").map((x) => x.trim()).filter(Boolean);
    const chosen = () => ticked().filter((f) => !files.length || files.includes(f));
    const tierOf = (f) => TIERS.includes(f.split("/")[0]) ? f.split("/")[0] : "sfw";
    const themeOf = (f) => f.split("/").pop().replace(/\.txt$/i, "").replace(/_nsfw\+*$/i, "");
    const choose = (set) => {
      ticks.value = files.filter((f) => set.has(f)).join("\n");
      const n = W("set_number");
      if (n) { n.value = 1; n.callback?.(1); }                 // other lists start at their first set
      node.setDirtyCanvas?.(true, true);
      draw(); refresh();
    };

    const button = (text, fn) => { const b = node.addWidget("button", text, null, fn, { serialize: false }); b.serialize = false; };
    button("untick all", () => choose(new Set()));
    button("refresh lists", () => loadLists());

    const dom = (name, css, min, max) => {
      const el = document.createElement("div");
      el.style.cssText = "box-sizing:border-box;width:100%;height:100%;padding:5px 9px;border-radius:6px;overflow-y:auto;" + css;
      const w = node.addDOMWidget(name, name, el, {
        serialize: false, getMinHeight: () => min, getMaxHeight: () => max, getValue: () => "", setValue: () => {},
      });
      w.serialize = false;
      return el;
    };
    const panel = dom("sticker_lists", "background:#1d2430;color:#dce6f5;font:12px/1.4 sans-serif;", 300, 900);
    const box = dom("sticker_count", "background:#1b2a1f;color:#d7f5dd;font:12px/1.45 sans-serif;white-space:pre-line;", 66, 66);

    function tickbox(list, title) {
      const c = document.createElement("input"), now = new Set(chosen());
      const on = list.filter((f) => now.has(f)).length;
      c.type = "checkbox"; c.title = title; c.style.cssText = "margin:0;cursor:pointer;";
      c.checked = on > 0 && on === list.length;
      c.indeterminate = on > 0 && on < list.length;
      c.onchange = () => {
        const set = new Set(chosen());
        for (const f of list) c.checked ? set.add(f) : set.delete(f);
        choose(set);
      };
      return c;
    }
    function draw() {
      shown = ticks.value;
      const top = panel.scrollTop;
      panel.replaceChildren();
      if (problem) { panel.textContent = problem; return; }
      const table = document.createElement("table");
      table.style.cssText = "width:100%;border-collapse:collapse;";
      const row = (label, cells, head) => {
        const tr = table.insertRow();
        if (head) tr.style.cssText = "position:sticky;top:-5px;background:#2b3648;font-weight:bold;";
        const a = tr.insertCell();
        a.append(...label); a.style.padding = "1px 4px";
        for (const c of cells) {
          const td = tr.insertCell();
          td.style.cssText = "text-align:center;width:66px;padding:1px 2px;white-space:nowrap;";
          td.append(...c);
        }
      };
      const inTier = (t) => files.filter((f) => tierOf(f) === t);
      row(["Tick the lists to make"], TIERS.map((t) => [tickbox(inTier(t), "all " + t), " " + t]), true);
      for (const th of [...new Set(files.map(themeOf))].sort()) {
        const of = TIERS.map((t) => inTier(t).filter((f) => themeOf(f) === th));
        row([tickbox(of.flat(), "all ratings"), " " + th.replace(/_/g, " ")],
          of.map((l) => (l.length ? [tickbox(l, l.join(", ")), " " + l.reduce((a, f) => a + (counts[f] || 0), 0)] : ["-"])));
      }
      panel.append(table);
      panel.scrollTop = top;
    }
    function refresh() {
      const on = chosen(), total = on.reduce((a, f) => a + (counts[f] || 0), 0);
      const per = Math.max(1, Number(W("stickers_per_run")?.value) || 1), set = Math.max(1, Number(W("set_number")?.value) || 1);
      const key = [on.join(), total, per, set, ticked().length, problem].join("|");
      if (key === last) return;
      last = key;
      if (!on.length) { box.textContent = ticked().length ? "The ticked lists are not in this folder." : "Tick at least one list."; return; }
      if (!total) { box.textContent = "Reading the lists..."; return; }
      const runs = Math.ceil(total / per), k = (set - 1) % runs;
      box.textContent = `${s(on.length, "list")} ticked: ${s(total, "sticker")}\n${per} per run = ${s(runs, "run")}\n` +
        `Next: set ${k + 1} of ${runs}, stickers ${k * per + 1}-${Math.min(total, (k + 1) * per)}` + (set > runs ? " (repeating with new seeds)" : "");
    }
    async function loadLists() {
      const folder = where = W("prompt_folder")?.value || "";
      let d;
      try {
        d = await (await api.fetchApi("/character_reframe/sticker_lists?" + new URLSearchParams({ folder }), { cache: "no-store" })).json();
      } catch { d = { files: [], found: false, dir: "the server did not answer, restart ComfyUI" }; }
      if (folder !== where) return;
      files = d.files.map((f) => f.name);
      counts = Object.fromEntries(d.files.map((f) => [f.name, f.count]));
      problem = !d.found ? "Folder not found: " + d.dir : files.length ? "" : "No .txt files in " + d.dir;
      draw(); last = null; refresh();
    }
    loadLists();
    const timer = setInterval(() => {
      const folder = W("prompt_folder")?.value || "";
      if (folder !== where && folder === typed) loadLists();   // changed, and no longer being typed
      typed = folder;
      if (ticks.value !== shown) draw();
      refresh();
    }, 400);
    const gone = node.onRemoved;
    node.onRemoved = function () { clearInterval(timer); return gone?.apply(this, arguments); };
  },
});
