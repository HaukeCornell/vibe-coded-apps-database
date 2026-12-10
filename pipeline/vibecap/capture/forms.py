"""Form serialization (derived/forms.json).

Read-only by construction:
  * a capturing `submit` listener cancels every form submission;
  * the instrument's route handler aborts every non-GET request while
    `forms_phase` is active (see instrument.py), so even a JS handler that
    posts on click cannot send anything;
  * we never type into fields; we only click elements that open option lists
    (role=combobox, aria-haspopup=listbox, Radix/shadcn Select triggers),
    never type=submit buttons, and press Escape afterwards.
"""
from __future__ import annotations

import time

JS_SERIALIZE = r"""
() => {
  window.__vibecapNoSubmit || (window.__vibecapNoSubmit = true, document.addEventListener('submit', e => { e.preventDefault(); e.stopImmediatePropagation(); }, true));
  const vis = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const txt = (el) => (el ? (el.innerText || el.textContent || '') : '').trim().replace(/\s+/g, ' ').slice(0, 200);
  const label = (el) => {
    const lb = el.getAttribute('aria-labelledby');
    if (lb) { const t = lb.split(/\s+/).map(id => txt(document.getElementById(id))).join(' ').trim(); if (t) return {text: t, source: 'aria-labelledby'}; }
    if (el.getAttribute('aria-label')) return {text: el.getAttribute('aria-label').trim(), source: 'aria-label'};
    if (el.id) { try { const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]'); if (l && txt(l)) return {text: txt(l), source: 'label-for'}; } catch (e) {} }
    const wrap = el.closest('label'); if (wrap && txt(wrap)) return {text: txt(wrap), source: 'label-wrap'};
    if (el.getAttribute('title')) return {text: el.getAttribute('title'), source: 'title'};
    if (el.getAttribute('placeholder')) return {text: el.getAttribute('placeholder'), source: 'placeholder-only'};
    return {text: null, source: 'none'};
  };
  const bbox = (el) => { const r = el.getBoundingClientRect(); return [Math.round(r.x + scrollX), Math.round(r.y + scrollY), Math.round(r.width), Math.round(r.height)]; };
  const field = (el) => {
    const tag = el.tagName.toLowerCase();
    const type = tag === 'input' ? (el.getAttribute('type') || 'text').toLowerCase() : (tag === 'select' ? (el.multiple ? 'select-multiple' : 'select') : (el.getAttribute('role') || tag));
    const f = {tag, type, name: el.getAttribute('name'), id: el.id || null, label: label(el),
      placeholder: el.getAttribute('placeholder'), required: el.required || el.getAttribute('aria-required') === 'true',
      pattern: el.getAttribute('pattern'), autocomplete: el.getAttribute('autocomplete'), inputmode: el.getAttribute('inputmode'),
      minlength: el.getAttribute('minlength'), maxlength: el.getAttribute('maxlength'), min: el.getAttribute('min'), max: el.getAttribute('max'),
      disabled: !!el.disabled, readonly: !!el.readOnly, visible: vis(el), bbox: bbox(el),
      aria_invalid: el.getAttribute('aria-invalid'), aria_describedby: el.getAttribute('aria-describedby') ? txt(document.getElementById(el.getAttribute('aria-describedby').split(' ')[0])) : null};
    if (tag === 'select') f.options = [...el.options].slice(0, 300).map(o => ({value: o.value, text: o.text.trim(), selected: o.selected, disabled: o.disabled}));
    else if (type === 'checkbox' || type === 'radio') { f.value = el.value; f.checked = el.checked; f.default_checked = el.defaultChecked; }
    else if (type === 'password' || type === 'hidden') { f.default_value_length = (el.defaultValue || '').length; }
    else if ('value' in el) { f.default_value = (el.defaultValue || el.value || '').slice(0, 200) || null; }
    if (el.getAttribute('role') === 'combobox' || el.getAttribute('aria-haspopup') === 'listbox') { f.custom_combobox = true; f.current_text = txt(el); f.aria_expanded = el.getAttribute('aria-expanded'); f.aria_controls = el.getAttribute('aria-controls'); }
    if (el.getAttribute('role') === 'switch') { f.checked = el.getAttribute('aria-checked') === 'true' || el.getAttribute('data-state') === 'checked'; }
    if (el.getAttribute('role') === 'checkbox' || el.getAttribute('role') === 'radio') { f.checked = el.getAttribute('aria-checked') === 'true' || el.getAttribute('data-state') === 'checked'; }
    return f;
  };
  const SEL = 'input,select,textarea,[role=combobox],[role=switch],[role=checkbox],[role=radio],[role=slider],[role=spinbutton],[role=textbox],[contenteditable=true],button[aria-haspopup=listbox]';
  const seen = new Set();
  const forms = [...document.forms].map((fm, i) => {
    const fields = [...fm.querySelectorAll(SEL)].map(el => { seen.add(el); return field(el); });
    const submits = [...fm.querySelectorAll('button,input[type=submit],input[type=image]')].filter(b => b.type === 'submit' || b.type === 'image').map(b => txt(b) || b.value || null);
    let action = fm.getAttribute('action'); let action_host = null; try { action_host = action ? new URL(action, location.href).host : null; } catch (e) {}
    return {index: i, id: fm.id || null, name: fm.getAttribute('name'), method: (fm.getAttribute('method') || 'get').toLowerCase(),
      action_path: action ? (() => { try { return new URL(action, location.href).pathname; } catch (e) { return null; } })() : null, action_host,
      novalidate: fm.noValidate, autocomplete: fm.getAttribute('autocomplete'), visible: vis(fm), bbox: bbox(fm), submit_labels: submits,
      heading: txt(fm.querySelector('h1,h2,h3,h4,legend')) || null, n_fields: fields.length, fields};
  });
  const standalone = [...document.querySelectorAll(SEL)].filter(el => !seen.has(el) && !el.closest('form')).map(field);
  // group radios / checkboxes by name
  const groups = {};
  for (const f of [...forms.flatMap(x => x.fields), ...standalone]) if ((f.type === 'radio' || f.type === 'checkbox') && f.name) (groups[f.name] ||= []).push({value: f.value, label: f.label.text, checked: f.checked, default_checked: f.default_checked});
  return {n_forms: forms.length, forms, standalone, choice_groups: groups,
          n_password: document.querySelectorAll('input[type=password]').length,
          n_comboboxes: document.querySelectorAll('[role=combobox],button[aria-haspopup=listbox]').length};
}
"""

JS_TRIGGERS = r"""
() => {
  const vis = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const els = [...document.querySelectorAll('[role=combobox],button[aria-haspopup=listbox],[data-radix-select-trigger],[aria-haspopup=listbox]')]
    .filter(el => vis(el) && el.tagName !== 'SELECT' && !(el.tagName === 'INPUT' && !['text','search',''].includes((el.type||'').toLowerCase()))
             && !((el.tagName === 'BUTTON' || el.tagName === 'INPUT') && el.type === 'submit' && el.closest('form')));
  return els.slice(0, 15).map((el, i) => { el.setAttribute('data-vibecap-cb', String(i)); return i; });
}
"""

JS_OPTIONS = r"""
(i) => {
  const el = document.querySelector('[data-vibecap-cb="' + i + '"]');
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  let box = null;
  const ctl = el && el.getAttribute('aria-controls');
  if (ctl) box = document.getElementById(ctl);
  const opts = [...(box || document).querySelectorAll('[role=option]')].filter(vis);
  return {expanded: el ? el.getAttribute('aria-expanded') : null, via: box ? 'aria-controls' : 'document',
          options: opts.slice(0, 300).map(o => ({text: (o.innerText || o.textContent || '').trim().replace(/\s+/g,' ').slice(0, 120),
                                                  selected: o.getAttribute('aria-selected') === 'true' || o.getAttribute('data-state') === 'checked',
                                                  disabled: o.getAttribute('aria-disabled') === 'true' || o.hasAttribute('data-disabled')}))};
}
"""


def serialize(page, open_comboboxes: bool = True, budget_s: float = 40) -> dict:
    """Serialize forms; optionally open custom comboboxes to list their options.
    Caller must have activated the non-GET request block (forms phase)."""
    data = page.evaluate(JS_SERIALIZE)
    data["custom_combobox_options"] = []
    if not open_comboboxes:
        return data
    start = time.monotonic()
    url_before = page.url
    try:
        idxs = page.evaluate(JS_TRIGGERS)
    except Exception as e:  # noqa: BLE001
        data["combobox_error"] = str(e)[:200]
        return data
    for i in idxs:
        if time.monotonic() - start > budget_s:
            data["combobox_budget_exhausted"] = True
            break
        rec = {"index": i}
        loc = page.locator(f'[data-vibecap-cb="{i}"]').first
        try:
            rec["trigger_text"] = (loc.inner_text(timeout=2000) or "").strip()[:120]
            rec["label"] = loc.get_attribute("aria-label", timeout=1000)
            loc.scroll_into_view_if_needed(timeout=3000)
            loc.click(timeout=3000, no_wait_after=True)
            page.wait_for_timeout(500)
            rec.update(page.evaluate(JS_OPTIONS, i))
        except Exception as e:  # noqa: BLE001
            rec["error"] = str(e).splitlines()[0][:200]
        finally:
            try:
                page.keyboard.press("Escape")
                page.wait_for_timeout(250)
            except Exception:  # noqa: BLE001
                pass
        if page.url != url_before:
            rec["navigated_to"] = page.url
            data["custom_combobox_options"].append(rec)
            data["combobox_aborted"] = "navigation"
            break
        data["custom_combobox_options"].append(rec)
    return data
