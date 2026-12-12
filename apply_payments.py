import pathlib, sys

MODELS = pathlib.Path("personal/models.py")
VIEWS = pathlib.Path("personal/views.py")
URLS = pathlib.Path("personal/urls.py")
PAGE = pathlib.Path("frontend/pages/tax-years/[id].vue")

MODEL = '''class TaxPayment(models.Model):
    """A payment of tax already made for a tax year (date and amount), typed in by hand. Nothing is sent to HMRC."""
    tax_year = models.ForeignKey(TaxYear, on_delete=models.CASCADE, related_name="payments")
    paid_on = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["paid_on", "id"]


'''

VIEW_FNS = '''

def _payment_rows(ty):
    return [{"id": p.id, "paid_on": p.paid_on.isoformat(), "amount": str(p.amount), "note": p.note} for p in ty.payments.all()]


def _payments_total(ty):
    return sum((p.amount for p in ty.payments.all()), Decimal("0.00"))


@api_view(["GET", "POST"])
@parser_classes([JSONParser])
def payments_list(request, tax_year_id):
    """Payments of tax already made for this tax year: a date and an amount each."""
    import datetime
    from filing.checks import AmountError, parse_amount
    from .models import TaxPayment
    ty = get_object_or_404(TaxYear, pk=tax_year_id)
    if request.method == "POST":
        d = request.data
        try:
            paid_on = datetime.date.fromisoformat(str(d.get("paid_on", "")))
        except ValueError:
            return Response({"detail": "Enter the date the payment was made, for example 2026-01-31."}, status=400)
        if not (datetime.date(2015, 1, 1) <= paid_on <= datetime.date(2035, 12, 31)):
            return Response({"detail": "That date looks wrong. Check the year."}, status=400)
        try:
            amount = parse_amount(d.get("amount"))
        except AmountError as e:
            return Response({"detail": f"Amount: {e}"}, status=400)
        if amount <= 0 or amount >= Decimal("1e12"):
            return Response({"detail": "The amount paid must be more than 0."}, status=400)
        note = str(d.get("note") or "").strip()
        if len(note) > 200:
            return Response({"detail": "The note can be at most 200 characters."}, status=400)
        TaxPayment.objects.create(tax_year=ty, paid_on=paid_on, amount=amount, note=note)
    return Response({"payments": _payment_rows(ty), "total": str(_payments_total(ty)),
                     "undated_total": str(ty.payments_on_account_made)})


@api_view(["DELETE"])
def payment_delete(request, tax_year_id, payment_id):
    from .models import TaxPayment
    p = get_object_or_404(TaxPayment, pk=payment_id, tax_year_id=tax_year_id)
    p.delete()
    ty = get_object_or_404(TaxYear, pk=tax_year_id)
    return Response({"payments": _payment_rows(ty), "total": str(_payments_total(ty)),
                     "undated_total": str(ty.payments_on_account_made)})
'''

SCRIPT_FNS = '''const payments = ref([])
const payTotal = ref('0.00')
const payForm = reactive({ paid_on: '', amount: '', note: '' })
const payMsg = ref(null)
function setPayments(d) { payments.value = d.payments; payTotal.value = d.total }
async function loadPayments() {
  const r = await api(`/tax-years/${id}/payments`)
  if (r.ok) setPayments(r.data)
}
async function addPayment() {
  payMsg.value = null
  const r = await api(`/tax-years/${id}/payments`, { method: 'POST', body: { ...payForm } })
  if (!r.ok) { payMsg.value = { kind: 'bad', text: r.data.detail || errText(r.data) }; return }
  setPayments(r.data); payForm.paid_on = ''; payForm.amount = ''; payForm.note = ''; result.value = null
  payMsg.value = { kind: 'ok', text: 'Payment added.' }
}
async function removePayment(p) {
  if (!confirm(`Remove the payment of ${p.amount} made on ${p.paid_on}?`)) return
  const r = await api(`/tax-years/${id}/payments/${p.id}`, { method: 'DELETE' })
  if (r.ok) { setPayments(r.data); result.value = null }
}
'''

CARD = '''    <div class="card">
      <h2>Payments already made</h2>
      <p class="small muted" style="margin-top:0">Each payment of tax you already made for this year, with the date and the amount (for example a payment on account on 31 January or 31 July). Typed in by hand. Nothing is sent to HMRC. The total is taken off the tax due in the calculation.</p>
      <table v-if="payments.length">
        <thead><tr><th>Date paid</th><th class="r">Amount</th><th>Note</th><th></th></tr></thead>
        <tbody>
          <tr v-for="p in payments" :key="p.id"><td>{{ p.paid_on }}</td><td class="r">{{ gbp(p.amount) }}</td><td>{{ p.note }}</td><td><button @click="removePayment(p)">Remove</button></td></tr>
          <tr><td><b>Total</b></td><td class="r"><b>{{ gbp(payTotal) }}</b></td><td colspan="2"></td></tr>
        </tbody>
      </table>
      <p v-else class="small muted">No payments added yet.</p>
      <div class="grid">
        <div><label>Date paid</label><input type="date" v-model="payForm.paid_on"></div>
        <div><label>Amount £</label><input class="num" inputmode="decimal" v-model="payForm.amount" placeholder="0.00"></div>
        <div><label>Note (optional)</label><input v-model="payForm.note" maxlength="200" placeholder="First payment on account"></div>
      </div>
      <div class="row" style="margin-top:12px"><button class="primary" @click="addPayment">Add payment</button></div>
      <div v-if="payMsg" class="msg" :class="payMsg.kind">{{ payMsg.text }}</div>
    </div>

'''


def sub(path, old, new, marker):
    t = path.read_text()
    if marker in t:
        return True
    if t.count(old) != 1:
        sys.exit(f"Anchor not found exactly once in {path}: {old[:70]!r}")
    path.write_text(t.replace(old, new))
    return False


r = []
r.append(sub(MODELS, "class RuleSet(models.Model):", MODEL + "class RuleSet(models.Model):", "class TaxPayment(models.Model)"))
r.append(sub(VIEWS, "    already_poa = ty.payments_on_account_made\n",
             "    already_poa = ty.payments_on_account_made + _payments_total(ty)\n", "+ _payments_total(ty)"))
r.append(sub(VIEWS, '    out["payments_on_account_made"] = str(already_poa)\n',
             '    out["payments_on_account_made"] = str(already_poa)\n    out["payments"] = _payment_rows(ty)\n', 'out["payments"] = _payment_rows(ty)'))
t = VIEWS.read_text()
if "def payments_list" not in t:
    VIEWS.write_text(t.rstrip("\n") + "\n" + VIEW_FNS)
    r.append(False)
else:
    r.append(True)
r.append(sub(URLS, '    path("tax-years/<int:tax_year_id>/calculate", views.calculate),\n',
             '    path("tax-years/<int:tax_year_id>/calculate", views.calculate),\n'
             '    path("tax-years/<int:tax_year_id>/payments", views.payments_list),\n'
             '    path("tax-years/<int:tax_year_id>/payments/<int:payment_id>", views.payment_delete),\n', "views.payments_list"))
r.append(sub(PAGE, "async function load() {\n  const r = await api(`/tax-years/${id}`)\n",
             SCRIPT_FNS + "async function load() {\n  loadPayments()\n  const r = await api(`/tax-years/${id}`)\n", "function setPayments"))
r.append(sub(PAGE, '    <div class="card">\n      <h2>3. Tax calculation</h2>\n', CARD + '    <div class="card">\n      <h2>3. Tax calculation</h2>\n', "Payments already made</h2>"))
r.append(sub(PAGE, "<label>Payments on account already made £</label>", "<label>Other payments already made, no date £</label>", "Other payments already made, no date"))
print("Already applied." if all(r) else "Applied.")
