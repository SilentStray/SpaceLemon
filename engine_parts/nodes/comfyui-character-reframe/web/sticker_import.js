import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

// STICKERS node: pick or import a text file -> fills the stickers, common prompt, negative and additional prompts boxes.
const NONE = "(type in the boxes)";
const FOLDER = "sticker_prompts";

function parse(text) {
  const out = {};
  let key = null;
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/);
  for (const line of lines) {
    const m = line.match(/^\s*-{2,}\s*(STICKERS|COMMON PROMPT|NEGATIVE|ADDITIONAL PROMPTS)\s*-{2,}\s*$/i);
    if (m) { key = m[1].toUpperCase(); out[key] = []; }
    else if (key) out[key].push(line);
  }
  if (!out["STICKERS"]) return { "STICKERS": text.replace(/^\uFEFF/, "").trim() };   // plain list
  for (const k in out) out[k] = out[k].join("\n").trim();
  return out;
}

// same counting rules as the Python node: skip blank lines and # lines, "3x ..." counts three times
function countStickers(text) {
  let n = 0;
  for (const raw of (text || "").split(/\r?\n/)) {
    const line = raw.trim().replace(/^,+|,+$/g, "");
    if (!line || line.startsWith("#")) continue;
    const m = line.match(/^(\d+)x /i);
    n += m ? Math.max(1, Math.min(20, parseInt(m[1]))) : 1;
  }
  return n;
}

// at most 12 at once (memory), shared out evenly: 40 -> 4 runs of 10, 150 -> 13 runs of 12
const MAX_PER_RUN = 12;
function suggest(total) {
  const runs = Math.max(1, Math.ceil(total / MAX_PER_RUN));
  const per = Math.max(1, Math.ceil(total / runs));
  return { per, runs: Math.max(1, Math.ceil(total / per)) };
}

app.registerExtension({
  name: "character_reframe.sticker_import",
  async nodeCreated(node) {
    if (node.comfyClass !== "CharacterReframeStickerPrompts") return;
    const W = (n) => node.widgets?.find((w) => w.name === n);
    const pick = W("prompt_file");
    if (!pick) return;

    const setBox = (name, value) => {
      const w = W(name);
      if (!w || value === undefined) return;
      w.value = value;
      w.callback?.(value);
    };
    const apply = (text) => {
      const p = parse(text);
      if (!p["STICKERS"]) { alert("No stickers found in that file."); return false; }
      setBox("stickers", p["STICKERS"]);
      setBox("common_prompt", p["COMMON PROMPT"]);
      setBox("negative_prompt", p["NEGATIVE"]);
      // a full prompt file without additional prompts clears the box, so one list's extras never land on another
      setBox("additional_prompts", p["ADDITIONAL PROMPTS"] ?? (p["COMMON PROMPT"] !== undefined ? "" : undefined));
      setBox("set_number", 1);
      if (ticks) ticks.value = "";                             // a file in the boxes is used only when nothing is ticked
      node.setDirtyCanvas?.(true, true);
      return true;
    };
    const load = async (file) => {
      if (!file || file === NONE) return;
      // a name saved before the lists were sorted into folders: "1_list.txt" is now "sfw/01_list.txt"
      const bare = (f) => f.split("/").pop().replace(/^0+/, "");
      const all = Array.isArray(pick.options.values) ? pick.options.values : [];
      if (!all.includes(file)) {
        const moved = all.find((f) => bare(f) === bare(file));
        if (moved) pick.value = file = moved;
      }
      const q = new URLSearchParams({ name: file, folder: W("prompt_folder")?.value || "" });
      const r = await api.fetchApi("/character_reframe/sticker_list?" + q, { cache: "no-store" });
      if (!r.ok) { alert("Could not read " + file); return; }
      apply(await r.text());
    };

    const old = pick.callback;
    pick.callback = function (v, ...rest) { old?.call(this, v, ...rest); return load(v); };

    const importFile = async (file) => {
      if (!apply(await file.text())) return;
      if (W("prompt_folder")?.value?.trim()) return;           // own folder: the boxes are filled, nothing is copied
      const body = new FormData();
      body.append("image", file, file.name);
      body.append("subfolder", FOLDER);
      body.append("type", "input");
      body.append("overwrite", "true");
      const r = await api.fetchApi("/upload/image", { method: "POST", body });
      if (!r.ok) return;                                       // boxes are filled; only the list entry is missing
      const name = (await r.json()).name;
      if (Array.isArray(pick.options.values) && !pick.options.values.includes(name)) pick.options.values.push(name);
      pick.value = name;
      node.setDirtyCanvas?.(true, true);
    };
    node.importStickerFile = importFile;

    const opts = { serialize: false };
    const b1 = node.addWidget("button", "import text file...", null, () => {
      const i = document.createElement("input");
      i.type = "file"; i.accept = ".txt,text/plain";
      i.onchange = () => i.files[0] && importFile(i.files[0]);
      i.click();
    }, opts);
    const b2 = node.addWidget("button", "reload selected file", null, () => load(pick.value), opts);
    const b3 = node.addWidget("button", "use suggested number per run", null, () => {
      const on = chosen();
      setBox("stickers_per_run", suggest(on.length ? on.reduce((a, f) => a + (counts[f] || 0), 0) : countStickers(W("stickers").value)).per);
      setBox("set_number", 1);
      refresh();
    }, opts);

    const box = document.createElement("div");
    box.style.cssText = "box-sizing:border-box;width:100%;height:100%;padding:5px 10px;border-radius:6px;overflow-y:auto;" +
      "background:#1b2a1f;color:#d7f5dd;font:12px/1.45 sans-serif;white-space:pre-line;";
    const info = node.addDOMWidget("sticker_count", "info", box, {
      serialize: false, getMinHeight: () => 190, getMaxHeight: () => 190, getValue: () => "", setValue: () => {},
    });
    b1.serialize = b2.serialize = b3.serialize = info.serialize = false;

    let last = null, picks = [];
    const ran = node.onExecuted;
    node.onExecuted = function (out) { ran?.apply(this, arguments); picks = out?.sticker_picks || []; last = null; };
    const s = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
    function refresh() {
      const text = W("stickers")?.value, per = Number(W("stickers_per_run")?.value) || 0, set = Math.max(1, Number(W("set_number")?.value) || 1);
      const extra = (W("additional_prompts")?.value || "").split(/\r?\n/).map((l) => l.trim().replace(/^,+|,+$/g, "").trim());
      const groups = [0];
      for (const l of extra) {
        if (/^-{3,}$/.test(l)) groups.push(0);
        else if (l && !l.startsWith("#")) groups[groups.length - 1]++;
      }
      const G = groups.filter((c) => c);
      const on = chosen();
      const key = ticked().length + "|" + on.map((f) => f + counts[f]).join() + "|" + per + "|" + set + "|" + G.join() + "|" + picks.join() + "|" + text;
      if (key === last) return;
      last = key;
      const total = on.length ? on.reduce((a, f) => a + (counts[f] || 0), 0) : countStickers(text);
      if (!on.length && ticked().length && where !== null) {
        box.textContent = "The ticked lists are not in this prompt folder.\nTick other lists, or press 'untick all'.";
        return;
      }
      if (on.length && !total) { box.textContent = "Reading the ticked lists..."; return; }
      if (!total) { box.textContent = "No stickers found. Write one per line:  Name | prompt"; return; }
      const g = suggest(total), runs = per > 0 ? Math.ceil(total / per) : 1;
      const k = (set - 1) % runs, from = per > 0 ? k * per + 1 : 1, to = per > 0 ? Math.min(total, (k + 1) * per) : total;
      const again = set > runs ? " (list is repeating)" : "";
      box.textContent = (on.length ? `${s(on.length, "ticked list")}: ${s(total, "sticker")} (the text boxes are not used)\n`
        : `${s(total, "sticker")} detected in the text box (no lists ticked)\n`) +
        `Suggested: ${g.per} per run, ${s(g.runs, "run")}\n` +
        `Your setting: ${per > 0 ? per + " per run" : "all at once"}, ${s(runs, "run")}\n` +
        `Next: set ${k + 1} of ${runs}, stickers ${from}-${to}${again}\n` +
        (G.length > 1 ? `Additional prompts: ${G.length} groups (${G.join(" + ")}), one random from each` :
          G.length ? `Additional prompts: ${G[0]}, one random per sticker` : "Additional prompts: none") +
        (picks.length ? "\n\nPicked in the last run:\n" + picks.join("\n") : "");
    }
    // ---- tick boxes: one row per style, one column per version. The ticks are stored in the "lists" text widget.
    const ticks = W("lists");
    const TIERS = ["sfw", "nsfw", "nsfw+", "nsfw++"];
    let counts = {};                                           // file -> number of stickers
    let files = [], shown = null, where = null, problem = "";
    const ticked = () => (ticks?.value || "").split("\n").map((x) => x.trim()).filter(Boolean);
    const chosen = () => ticked().filter((f) => !files.length || files.includes(f));   // skip lists that are not here
    const choose = (set) => {
      const before = chosen().length;
      const known = files.filter((f) => set.has(f));
      ticks.value = known.join("\n");
      if (!before && set.size) setBox("additional_prompts", "");   // old random lines must not land on these lists
      setBox("set_number", 1);
      node.setDirtyCanvas?.(true, true);
      draw(); refresh();
    };
    const panel = document.createElement("div");
    panel.style.cssText = "box-sizing:border-box;width:100%;height:100%;padding:4px 8px;border-radius:6px;overflow-y:auto;" +
      "background:#1d2430;color:#dce6f5;font:12px/1.4 sans-serif;";
    const styleOf = (f) => f.split("/").pop().replace(/\.txt$/i, "").replace(/_nsfw\+*$/i, "");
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
      if (!ticks) return;
      shown = ticks.value;
      const top = panel.scrollTop;
      panel.replaceChildren();
      const table = document.createElement("table");
      table.style.cssText = "width:100%;border-collapse:collapse;";
      const row = (label, cells, head) => {
        const tr = table.insertRow();
        if (head) tr.style.cssText = "position:sticky;top:-4px;background:#2b3648;font-weight:bold;";
        const a = tr.insertCell();
        a.append(...label); a.style.padding = "1px 4px";
        for (const c of cells) {
          const td = tr.insertCell();
          td.style.cssText = "text-align:center;width:62px;padding:1px 2px;";
          td.append(...c);
        }
      };
      // the version comes from the folder (sfw/...), or from the end of the name (..._nsfw.txt)
      const tierOf = (f) => TIERS.includes(f.split("/")[0]) ? f.split("/")[0] : /_nsfw\+\+\.txt$/i.test(f) ? "nsfw++" : /_nsfw\+\.txt$/i.test(f) ? "nsfw+" : /_nsfw\.txt$/i.test(f) ? "nsfw" : "sfw";
      const inTier = (t) => files.filter((f) => tierOf(f) === t);
      if (problem) { panel.textContent = problem; return; }
      row(["Tick the lists to make"], TIERS.map((t) => [tickbox(inTier(t), "all " + t), " " + t]), true);
      for (const st of [...new Set(files.map(styleOf))].sort()) {
        const of = TIERS.map((t) => inTier(t).filter((f) => styleOf(f) === st));
        row([tickbox(of.flat(), "all versions"), " " + st.replace(/_/g, " ")],
          of.map((l) => (l.length ? [tickbox(l, l.join(", ")), " " + l.reduce((a, f) => a + (counts[f] || 0), 0)] : ["-"])));
      }
      panel.append(table);
      panel.scrollTop = top;
    }
    const loadLists = async () => {
      const folder = where = W("prompt_folder")?.value || "";
      let d;
      try {
        d = await (await api.fetchApi("/character_reframe/sticker_lists?" + new URLSearchParams({ folder }), { cache: "no-store" })).json();
      } catch { d = { files: [], found: false, dir: "the server did not answer, restart ComfyUI" }; }
      if (folder !== where) return;                            // typed on meanwhile: a newer request is on its way
      files = d.files.map((f) => f.name);
      counts = Object.fromEntries(d.files.map((f) => [f.name, f.count]));
      problem = !d.found ? "Folder not found: " + d.dir : files.length ? "" : "No .txt files in " + d.dir;
      pick.options.values = [NONE, ...files];
      draw(); last = null; refresh();
    };
    if (ticks) {
      ticks.hidden = true;                                     // the tick boxes are its face
      ticks.options = { ...ticks.options, hidden: true };
      ticks.computeSize = () => [0, -4];
      const b4 = node.addWidget("button", "untick all / use the text boxes", null, () => choose(new Set()), opts);
      const b5 = node.addWidget("button", "refresh lists", null, loadLists, opts);
      const pw = node.addDOMWidget("sticker_lists", "lists", panel, {
        serialize: false, getMinHeight: () => 300, getMaxHeight: () => 460, getValue: () => "", setValue: () => {},
      });
      b4.serialize = b5.serialize = pw.serialize = false;
      loadLists();
    }

    let typed = null;
    const timer = setInterval(() => {
      const folder = W("prompt_folder")?.value || "";
      if (ticks && folder !== where && folder === typed) loadLists();   // changed, and no longer being typed
      typed = folder;
      if (ticks && ticks.value !== shown) draw();
      refresh();
    }, 400);
    const gone = node.onRemoved;
    node.onRemoved = function () { clearInterval(timer); return gone?.apply(this, arguments); };
    refresh();
  },
});
