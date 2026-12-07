"""Turns on the PDF option on the View tab using the browser print dialog. Run next to manage.py: python apply_print.py"""
import os, sys
P = "frontend/pages/periods/[id].vue"
if not os.path.exists(P): sys.exit("Run this next to manage.py")
s = open(P, encoding="utf-8").read()
if "printAccounts" in s: sys.exit("Already applied.")
def swap(old, new):
    global s
    assert s.count(old) == 1, "anchor not found: " + old[:60]
    s = s.replace(old, new)
swap('<option value="pdf" disabled>PDF (not built yet)</option>', '<option value="pdf">PDF (print or save as PDF)</option>')
swap('<button disabled title="iXBRL output is not built yet">Download iXBRL</button>',
     '<button v-if="viewFormat === \'pdf\'" class="primary" :disabled="!acc" @click="printAccounts">Print / Save as PDF</button>\n        <button disabled title="iXBRL output is not built yet">Download iXBRL</button>')
swap('<p class="small" style="color:#666">Page numbers are added when PDF output is built.</p>', '<p class="small" style="color:#666">Page numbers are not added yet.</p>')
swap("const viewFormat = ref('html')", "const viewFormat = ref('html')\nfunction printAccounts() { window.print() }")
s = s.rstrip("\n") + """

<style>
@media print {
  body * { visibility: hidden; }
  .paper, .paper * { visibility: visible; }
  .paper { position: absolute; left: 0; top: 0; width: 100%; background: #fff; padding: 0; }
  .paper .page { width: auto; margin: 0; padding: 20mm 18mm; min-height: 0; page-break-after: always; break-after: page; box-shadow: none; }
  .paper .page:last-child { page-break-after: auto; break-after: auto; }
  @page { size: A4; margin: 0; }
}
</style>
"""
open(P, "w", encoding="utf-8").write(s)
print("edited", P)