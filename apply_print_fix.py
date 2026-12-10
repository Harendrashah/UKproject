"""Makes Ctrl+P on Check & File print only the computation page, never both pages on top of each other."""
f = "frontend/pages/periods/[id].vue"
s = open(f).read()
old = ''':class="{ skip: printTarget !== 'ct600' && printTarget !== '' }"'''
new = ''':class="{ skip: printTarget !== 'ct600' }"'''
if new in s:
    print("Already applied.")
else:
    assert s.count(old) == 1
    open(f, "w").write(s.replace(old, new)); print("Applied.")