// Pen tests dialog: test sheets (per pen), result recording (per pen) and the pen height test. Built from /api/tools.
import { api, post } from './api.js';
import { state, on, jobActive, prefs, set } from './store.js';
import { $, el, toast, ask, askText, schemaForm, formValues } from './ui.js';
import { openFile, refreshFiles } from './workspace.js';

export function initTools() {
  on(['tools', 'me'], render);
  on('job', () => $('toolList').querySelectorAll('button.run').forEach((b) => { b.disabled = jobActive(); }));
}

// One test at a time: pick it from the list, its settings and button show below.
let addedPen = null;            // a pen just added from here: the next render picks it in every test
const KIND = { sheet: 'Test sheets', record: 'Record results', machine: 'On the machine' };
function render() {
  const list = $('toolList');
  if (!state.me) return;
  const pens = state.me.pens || {};
  const want = prefs('tool');
  const cur = state.tools.some((t) => t.id === want) ? want : (state.tools.find((t) => t.id === 'stroke_sheet') || state.tools[0] || {}).id;
  const pick = el('select', { 'aria-label': 'Test' }, ...Object.entries(KIND).map(([k, label]) => {
    const tools = state.tools.filter((t) => t.kind === k);
    return tools.length ? el('optgroup', { label }, ...tools.map((t) => el('option', { value: t.id, text: t.title }))) : null;
  }));
  pick.value = cur || '';
  const panes = state.tools.map((t) => {
    const form = el('form', { id: `tool-${t.id}` });
    schemaForm(form, t.params, pens, addedPen && pens[addedPen] ? { pen: addedPen } : {});
    form.onsubmit = (e) => e.preventDefault();
    newPenRow(form);
    const label = t.kind === 'sheet' ? 'Add to the bed' : t.kind === 'record' ? (t.params.some((p) => p.type === 'pen') ? 'Save for this pen' : 'Calculate') : 'Start';
    const btn = el('button', { class: 'primary run', type: 'button', text: label, onclick: () => run(t, form, btn) });
    btn.disabled = jobActive();
    return el('div', { class: 'tool-pane', 'data-tool': t.id, hidden: t.id !== cur },
      el('p', { class: 'hint', text: t.help }), presetRow(t, form), form, el('div', { class: 'actions' }, btn));
  });
  pick.onchange = () => { prefs('tool', pick.value); for (const p of panes) p.hidden = p.dataset.tool !== pick.value; };
  list.replaceChildren(el('label', { class: 'field' }, el('span', { text: 'Test' }), pick), ...panes);
}

// A pen type can be added right here, before its first test: name, colour, ink and width; the rest is set later
// under Machine, Pens. The new pen is then picked in the test.
function newPenRow(form) {
  const sel = form.querySelector('select[name="pen"]');
  if (!sel) return;
  const field = sel.closest('label') || sel;
  const name = el('input', { maxlength: 30, pattern: '[a-z0-9][a-z0-9_\\-]*', placeholder: 'e.g. fineliner-05',
    'aria-label': 'New pen name', title: 'Lowercase letters, digits, - or _' });
  const colour = el('input', { maxlength: 40, placeholder: 'black', 'aria-label': 'Colour name' });
  const hex = el('input', { type: 'color', value: '#1a1a1a', 'aria-label': 'Ink colour', title: 'Ink colour on the screen' });
  const width = el('input', { type: 'number', min: 0.05, max: 10, step: 0.05, placeholder: '0.4', 'aria-label': 'Line width' });
  const box = el('div', { class: 'new-pen', hidden: true },
    el('label', { class: 'field' }, el('span', { text: 'Name' }), name),
    el('div', { class: 'field-row' },
      el('label', { class: 'field' }, el('span', { text: 'Colour' }), el('span', { class: 'row' }, colour, hex)),
      el('label', { class: 'field', title: 'Line width on the paper' }, el('span', { text: 'Width' }),
        el('span', { class: 'with-unit' }, width, el('span', { class: 'unit', text: 'mm' })))),
    el('div', { class: 'row' },
      el('button', { type: 'button', class: 'primary', text: 'Add pen', onclick: () => addPen() }),
      el('button', { type: 'button', text: 'Cancel', onclick: () => { box.hidden = true; } })));
  const toggle = el('button', { type: 'button', class: 'link', text: 'New pen',
    title: 'Add a pen type here, then test it. Speed, pressure and dwell are set later under Machine, Pens.',
    onclick: () => { box.hidden = !box.hidden; if (!box.hidden) name.focus(); } });
  async function addPen() {
    const n = name.value.trim().toLowerCase();
    if (!/^[a-z0-9][a-z0-9_-]{0,29}$/.test(n)) { toast('A pen name is lowercase letters, digits, - or _.', true); name.focus(); return; }
    if ((state.me.pens || {})[n]) { toast(`A pen called ${n} exists already: pick it in the list.`, true); return; }
    const pen = { colour: colour.value.trim() || null, colour_hex: hex.value, width_mm: width.value === '' ? null : Number(width.value) };
    try {
      const r = await post('/api/pens/save', { name: n, pen });
      addedPen = n;
      set({ me: r.me });                 // re-renders the dialog with the new pen picked
      toast(`Pen ${n} added.`);
    } catch (e) { toast(e.message, true); }
  }
  name.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); addPen(); } };
  field.after(el('div', { class: 'row new-pen-toggle' }, toggle), box);
}

// Opens the dialog on one test (the setup guide's pen height step).
export function showTool(id) {
  const d = $('testsDlg');
  if (!d.open) d.showModal();
  const sel = $('toolList').querySelector('select');
  if (sel && [...sel.options].some((o) => o.value === id)) { sel.value = id; sel.dispatchEvent(new Event('change')); }
}

// Test presets: a tool's settings saved under a name (in this browser), to run the same test again.
function presetRow(t, form) {
  if (!t.params.length) return null;
  const all = prefs('toolPresets') || {};
  const mine = all[t.id] || {};
  const sel = el('select', { 'aria-label': `Presets for ${t.title}` }, el('option', { value: '', text: Object.keys(mine).length ? 'Presets...' : 'No presets' }),
    ...Object.keys(mine).map((n) => el('option', { value: n, text: n })));
  sel.onchange = () => {
    const v = mine[sel.value];
    if (v) schemaForm(form, t.params, state.me.pens || {}, v);
  };
  const save = el('button', { type: 'button', class: 'link', text: 'Save preset', onclick: async () => {
    const name = await askText('Save the settings', `A name for these ${t.title} settings:`, sel.value || '', 'Save');
    if (!name) return;
    const a = prefs('toolPresets') || {};
    a[t.id] = { ...(a[t.id] || {}), [name.slice(0, 40)]: formValues(form, t.params) };
    prefs('toolPresets', a);
    render();
  } });
  const del = el('button', { type: 'button', class: 'link', text: 'Delete', disabled: !Object.keys(mine).length, onclick: () => {
    if (!sel.value) return;
    const a = prefs('toolPresets') || {};
    delete (a[t.id] || {})[sel.value];
    prefs('toolPresets', a);
    render();
  } });
  return el('div', { class: 'row' }, sel, save, del);
}

async function run(t, form, btn) {
  const params = formValues(form, t.params);
  if (t.params.some((p) => p.type === 'pen') && !params.pen) {
    toast('Choose the pen type first. Results are valid for that pen only.', true);
    return;
  }
  const confirm = t.kind === 'machine' ? { ok: true } : undefined;      // no start dialog
  btn.disabled = true;
  try {
    const r = await post('/api/tools/run', { tool: t.id, params, confirm });
    if (t.kind === 'sheet') {
      $('testsDlg').close();
      toast(params.pen ? `Sheet for pen ${params.pen} added. Plot it with that pen only.` : 'Sheet added.');
      await refreshFiles();
      if (state.doc && state.doc.objects.length) {
        const D = await import('./doc.js');
        D.addFile(r.file.id, { corner: true });           // into a free corner of the sheet, beside what is there
      } else openFile(r.file.id);
    } else if (t.kind === 'record' && !params.pen) {
      try { set({ me: await api('/api/me') }); } catch (e) { /* the next event refreshes it */ }   // e.g. the bed map
      await ask(t.title, String(r.output || '').trim().slice(-1200), 'OK');
    } else if (t.kind === 'record') {
      try { set({ me: await api('/api/me') }); } catch (e) { /* the next event refreshes it */ }   // the pen's new values
      toast(`Recorded for pen ${params.pen} only.`);
    } else {
      $('testsDlg').close();
      toast('Pen test running: use the toolbar buttons.');
    }
  } catch (e) { toast(e.message, true); }
  finally { btn.disabled = jobActive(); }
}
