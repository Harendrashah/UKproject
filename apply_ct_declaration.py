import pathlib, sys

PAGE = pathlib.Path("frontend/pages/periods/[id].vue")

FN = '''function ctCopyDeclaration() {
  const d = detail.value && detail.value.declaration
  if (!d) { ctMsg.value = { kind: 'bad', text: 'There is no declaration on these accounts yet. Use Proceed on the Check & File tab first, or type boxes 975 to 985 by hand.' }; return }
  ctDraft[975] = d.name
  ctDraft[980] = String(d.declared_at || '').slice(0, 10)
  ctDraft[985] = d.role === 'director' ? 'Director' : 'Authorised agent'
  ctMsg.value = { kind: 'ok', text: 'Boxes 975, 980 and 985 filled in from the declaration on the accounts. Check them, then Save boxes. This is the person who declared the accounts; change it if someone else signs the tax return.' }
}
'''

def sub(old, new, marker):
    t = PAGE.read_text()
    if marker in t:
        return True
    if t.count(old) != 1:
        sys.exit(f"Anchor not found exactly once: {old[:70]!r}")
    PAGE.write_text(t.replace(old, new))
    return False

r = []
r.append(sub("function ctChange(b, v) { ctDraft[b] = v }\n", "function ctChange(b, v) { ctDraft[b] = v }\n" + FN, "function ctCopyDeclaration"))
r.append(sub('<template v-else><button class="primary" @click="ctSave">Save boxes</button><button @click="ctEdit = false">Cancel</button></template>',
             '<template v-else><button class="primary" @click="ctSave">Save boxes</button><button @click="ctCopyDeclaration">Fill declaration boxes</button><button @click="ctEdit = false">Cancel</button></template>',
             "Fill declaration boxes"))
print("Already applied." if all(r) else "Applied.")
