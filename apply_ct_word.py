import pathlib, sys

COMP = pathlib.Path("frontend/components/Ct600Form.vue")
PAGE = pathlib.Path("frontend/pages/periods/[id].vue")

WORD_FN = r"""
// Word export: every box with its number, description and value, as a table Word can open and edit
const esc = (s) => String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
function shown(r) {
  if (r.t === 'tick') return ticked(r.b) ? 'X' : ''
  if (r.t === 'date') return dateParts(r.b).filter(Boolean).join('/')
  const v = val(r.b)
  return r.t === 'money' && v !== '' ? '£ ' + v : v
}
function toWordHtml() {
  const i = props.info || {}
  const tr = (b, l, v) => `<tr><td>${b === null || b === undefined ? '' : b}</td><td>${esc(l)}</td><td>${esc(v)}</td></tr>`
  let out = `<h1>Company Tax Return (CT600)</h1><p>${esc(i.name)} - company number ${esc(i.number)} - UTR ${esc(i.utr)}</p>`
  PAGES.forEach((page, n) => {
    out += `<h2>Page ${n + 1}</h2>`
    for (const s of page) {
      out += `<h3>${esc(s.h)}</h3><table border="1" cellspacing="0" cellpadding="4" style="border-collapse:collapse;width:100%"><tr><th>Box</th><th>Description</th><th>Value</th></tr>`
      for (const r of s.rows) {
        if (r.t === 'note') out += `<tr><td></td><td colspan="2"><i>${esc(r.l)}</i></td></tr>`
        else if (r.t === 'pair') {
          if (r.a) out += tr(r.a, r.l, val(r.a) ? '£ ' + val(r.a) : '')
          if (r.c) out += tr(r.c, r.l + ' (second box)', val(r.c) ? '£ ' + val(r.c) : '')
        } else if (r.t === 'fytable') {
          for (const y of FY) {
            out += tr(y.fy, 'Financial year (yyyy)', val(y.fy))
            for (const row of y.rows) {
              out += tr(row[0], 'Amount of profit', val(row[0]) ? '£ ' + val(row[0]) : '')
              out += tr(row[1], 'Rate of tax %', val(row[1]))
              out += tr(row[2], 'Tax', val(row[2]) ? '£ ' + val(row[2]) : '')
            }
          }
        } else out += tr(r.b, r.l, shown(r))
      }
      out += '</table>'
    }
  })
  return out
}
defineExpose({ toWordHtml })
"""

PAGE_FN = r"""
const ct600Ref = ref(null)
function downloadCt600Word() {
  const body = ct600Ref.value && ct600Ref.value.toWordHtml()
  if (!body) return
  const html = '<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word"><head><meta charset="utf-8"><title>CT600</title></head><body style="font-family:Arial,sans-serif;font-size:10pt">' + body + '</body></html>'
  const url = URL.createObjectURL(new Blob(['\ufeff', html], { type: 'application/msword' }))
  const a = document.createElement('a')
  a.href = url; a.download = 'ct600.doc'; a.click()
  URL.revokeObjectURL(url)
}
"""

def edit(path, pairs):
    t = path.read_text()
    done = True
    for old, new, marker in pairs:
        if marker in t:
            continue
        done = False
        if t.count(old) != 1:
            sys.exit(f"Anchor not found exactly once in {path}: {old[:60]!r}")
        t = t.replace(old, new)
    path.write_text(t)
    return done

d1 = edit(COMP, [("</script>\n\n<template>", WORD_FN + "</script>\n\n<template>", "function toWordHtml")])
d2 = edit(PAGE, [
    ("function printCt600() { printPaper('ct600') }\n", "function printCt600() { printPaper('ct600') }\n" + PAGE_FN, "function downloadCt600Word"),
    ('<button class="primary" @click="printCt600">Download PDF</button>\n',
     '<button class="primary" @click="printCt600">Download PDF</button>\n                <button @click="downloadCt600Word">Download Word</button>\n', "downloadCt600Word\">Download Word"),
    ('<Ct600Form :values="ct600Values"', '<Ct600Form ref="ct600Ref" :values="ct600Values"', 'ref="ct600Ref"'),
])
print("Already applied." if d1 and d2 else "Applied.")