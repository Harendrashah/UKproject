"""Adds the Corporation Tax data input summary table (section, status, content) to the tax area."""
f = "frontend/pages/periods/[id].vue"
s = open(f).read()
anchor = '          <div v-if="taxResult.ct600" style="margin-top:20px">\n            <h2>CT600 preview</h2>'
block = '''          <div style="margin-top:20px">
            <h2>Corporation Tax data input</h2>
            <table>
              <thead><tr><th>Section</th><th>Status</th><th>Content</th></tr></thead>
              <tbody>
                <tr><td>Company information</td>
                  <td>{{ detail.company.utr && detail.company.number ? 'Complete' : 'Incomplete' }}</td>
                  <td>{{ detail.company.name }}, company number {{ detail.company.number || 'missing' }}, UTR {{ detail.company.utr || 'missing' }}</td></tr>
                <tr><td>Declaration</td>
                  <td>{{ notes.approved_on && notes.signing_director ? 'Complete' : 'Incomplete' }}</td>
                  <td>{{ notes.signing_director || 'Signing director not chosen' }}<template v-if="notes.approved_on">, approved {{ longDate(notes.approved_on) }}</template><template v-else>, approval date not set</template></td></tr>
                <tr><td>Trading profits (chargeable profit)</td>
                  <td>{{ taxResult.ct600 && taxResult.ct600.blocked ? 'Blocked' : 'Complete' }}</td>
                  <td>{{ gbp(taxResult.bridge.taxable_profit) }} chargeable, corporation tax {{ gbp(taxResult.total_tax) }}</td></tr>
                <tr><td>Attachment: Accounts</td>
                  <td>{{ det.filing_record.hmrc_attached_at ? 'Recorded as attached' : 'Not recorded' }}</td>
                  <td>Format: iXBRL<template v-if="det.filing_record.hmrc_attached_at">, attached {{ fmtWhen(det.filing_record.hmrc_attached_at) }}</template></td></tr>
              </tbody>
            </table>
          </div>

'''
if "Corporation Tax data input" in s:
    print("Already applied.")
else:
    assert s.count(anchor) == 1
    open(f, "w").write(s.replace(anchor, block + anchor)); print("Applied.")