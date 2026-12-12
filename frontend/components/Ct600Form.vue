<script setup>
// Company Tax Return form, laid out like HMRC's CT600 (2026) Version 3. Boxes without a value stay empty.
const props = defineProps({
  values: { type: Object, default: () => ({}) },   // box number -> value (string)
  info: { type: Object, default: () => ({}) },     // { name, number, utr, start, end, attached }
  entries: { type: Object, default: () => ({}) },  // boxes typed by hand: box number -> text
  editable: { type: Boolean, default: false },     // show inputs for the boxes the system does not calculate
})
const emit = defineEmits(['change'])
const CALC = new Set([1, 2, 3, 30, 35, 80, 145, 155, 160, 165, 235, 300, 315, 326, 329, 430, 435, 440, 470, 475, 500, 510, 525, 526, 528])
for (let b = 330; b <= 425; b++) CALC.add(b)
const isCalc = (b) => CALC.has(b)
const change = (b, v, money) => emit('change', b, money ? String(v).replace(/[£,\s]/g, '') : v)

const M = (b, l, extra) => ({ b, l, t: 'money', ...extra })
const T = (b, l) => ({ b, l, t: 'text' })
const X = (b, l) => ({ b, l, t: 'tick' })
const P = (l, a, c) => ({ t: 'pair', l, a, c })     // two money boxes side by side
const N = (s) => ({ t: 'note', l: s })

const PAGES = [
  [
    { h: 'Company information', rows: [T(1, 'Company name'), T(2, 'Company registration number'), T(3, 'Tax reference'), T(4, 'Type of company')] },
    { h: 'Northern Ireland (NI)', rows: [N("Put an 'X' in the appropriate boxes below"), X(5, 'NI trading activity'), X(6, 'SME'), X(7, 'NI employer'), X(8, 'Special circumstances')] },
    { h: 'About this return', rows: [N('This is the tax return for the company named above, for the period below'),
      { b: 30, l: 'from', t: 'date' }, { b: 35, l: 'to', t: 'date' }, N("Put an 'X' in the appropriate boxes below"),
      X(40, 'A repayment is due for this return period'), X(45, 'Claim or relief affecting an earlier period'), X(50, 'Making more than one return for this company now'),
      X(55, 'This return contains estimated figures'), X(60, 'Company part of a group that is not small'), X(65, 'Notice of disclosable avoidance schemes'),
      N('Transfer pricing'), X(70, 'Compensating adjustment claimed'), X(75, 'Company qualifies for SME exemption')] },
  ],
  [
    { h: 'About this return - continued', rows: [N('Accounts and computations'),
      X(80, 'I attach accounts and computations for the period to which this return relates'), X(85, 'I attach accounts and computations for a different period'),
      T(90, "If you're not attaching the accounts and computations, explain why"), N('Supplementary pages enclosed'),
      X(95, 'Loans and arrangements to participators by close companies - form CT600A'),
      X(100, 'Controlled foreign companies, foreign permanent establishment exemptions, hybrid and other mismatches - form CT600B'),
      X(105, 'Group and consortium - form CT600C'), X(110, 'Insurance - form CT600D'), X(115, 'Charities and Community Amateur Sports Clubs (CASCs) - form CT600E'),
      X(120, 'Tonnage tax - form CT600F'), X(125, 'Northern Ireland - form CT600G'), X(130, 'Cross-border royalties - form CT600H'),
      X(135, 'Supplementary charge in respect of ring fence trades - form CT600I'), X(140, 'Disclosure of Tax Avoidance Schemes - form CT600J'),
      X(141, 'Restitution tax - form CT600K'), X(142, 'Research and Development - form CT600L'), X(143, 'Freeports and Investment Zones - form CT600M'),
      X(144, 'Residential Property Developer Tax (RPDT) - form CT600N'), X(96, 'Creative industries - form CT600P')] },
    { h: 'Tax calculation - Turnover', rows: [M(145, 'Total turnover from trade'), X(150, 'Banks, building societies, insurance companies and other financial concerns - put an X in this box if you do not have a recognised turnover and have not made an entry in box 145')] },
    { h: 'Income', rows: [M(155, 'Trading profits'), M(160, 'Trading losses brought forward set against trading profits'), M(165, 'Net trading profits - box 155 minus box 160'),
      M(170, 'Bank, building society or other interest, and profits from non-trading loan relationships'),
      X(172, "Put an 'X' in box 172 if the figure in box 170 is net of carrying back a deficit from a later accounting period")] },
  ],
  [
    { h: 'Income - continued', rows: [M(175, 'Annual payments not otherwise charged to Corporation Tax and from which Income Tax has not been deducted'),
      M(180, 'Non-exempt dividends or distributions from non-UK resident companies'), M(185, 'Income from which Income Tax has been deducted'),
      M(190, 'Income from a property business'), M(195, 'Non-trading gains on intangible fixed assets'), M(200, 'Tonnage tax profits'), M(205, 'Income not falling under any other heading')] },
    { h: 'Chargeable gains', rows: [M(210, 'Gross chargeable gains'), M(215, 'Allowable losses including losses brought forward'), M(220, 'Net chargeable gains - box 210 minus box 215')] },
    { h: 'Profits before deductions and reliefs', rows: [M(225, 'Losses brought forward against certain investment income'),
      M(230, 'Non-trade deficits on loan relationships (including interest) and derivative contracts (financial instruments) brought forward set against non-trading profits'),
      M(235, 'Profits before other deductions and reliefs - net sum of boxes 165 to 205 and 220 minus sum of boxes 225 and 230')] },
    { h: 'Deductions and reliefs', rows: [M(240, 'Losses on unquoted shares'), M(245, 'Management expenses'), M(250, 'UK property business losses for this or previous accounting period'),
      M(255, 'Capital allowances for the purposes of management of the business'), M(260, 'Non-trade deficits for this accounting period from loan relationships and derivative contracts (financial instruments)')] },
  ],
  [
    { h: 'Deductions and Reliefs - continued', rows: [M(263, 'Carried forward non-trade deficits from loan relationships and derivative contracts (financial instruments)'),
      M(265, 'Non-trading losses on intangible fixed assets'), M(275, 'Total trading losses of this or a later accounting period'),
      X(280, "Put an 'X' in box 280 if amounts carried back from later accounting periods are included in box 275"),
      M(285, 'Trading losses carried forward and claimed against total profits'), M(290, 'Non-trade capital allowances'),
      M(295, 'Total of deductions and reliefs - total of boxes 240 to 275, 285 and 290'), M(300, 'Profits before qualifying donations and group relief - box 235 minus box 295'),
      M(305, 'Qualifying donations'), M(310, 'Group relief'), M(312, 'Group relief for carried forward losses'),
      M(315, 'Profits chargeable to Corporation Tax - box 300 minus boxes 305, 310 and 312'), M(320, 'Ring fence profits included'), M(325, 'Northern Ireland profits included')] },
    { h: 'Tax calculation', rows: [{ b: 326, l: 'Number of associated companies in this period', t: 'num' }, { b: 327, l: 'Number of associated companies in the first financial year', t: 'num' },
      { b: 328, l: 'Number of associated companies in the second financial year', t: 'num' },
      X(329, "Put an 'X' in box 329 if the company is chargeable at the small profit rate or is entitled to marginal relief"),
      { t: 'fytable' }] },
  ],
  [
    { h: 'Tax calculation - continued', rows: [M(430, 'Corporation Tax - total of boxes 345, 360, 375, 395, 410 and 425'), M(435, 'Marginal relief'), M(440, 'Corporation Tax chargeable - box 430 minus box 435')] },
    { h: 'Reliefs and deductions in terms of tax', rows: [M(445, 'Community Investment Tax Relief'), M(450, 'Double Taxation Relief'),
      X(455, "Put an 'X' in box 455 if box 450 includes an underlying rate relief claim"), X(460, "Put an 'X' in box 460 if box 450 includes an amount carried back from a later period"),
      M(465, 'Advance Corporation Tax'), M(470, 'Total reliefs and deduction in terms of tax - total of boxes 445, 450 and 465')] },
    { h: 'Coronavirus support schemes and overpayments', rows: [M(471, 'Coronavirus Job Retention Scheme (CJRS) received'), M(472, 'CJRS entitlement'),
      M(473, 'CJRS overpayment already assessed or voluntary disclosed'), M(474, 'Other coronavirus overpayments')] },
    { h: 'Energy levies', rows: [M(986, 'Energy (Oil and Gas) Profits Levy (EOGPL) amounts liable'), M(987, 'Electricity Generator Levy (EGL) exceptional generation receipts')] },
    { h: 'Calculation of tax outstanding or overpaid', rows: [M(475, 'Net Corporation Tax liability - box 440 minus box 470'), M(480, 'Tax payable on loans and arrangements to participators'),
      X(485, "Put an 'X' in box 485 if you completed box A70 in the supplementary pages CT600A"), M(490, 'Controlled Foreign Companies (CFC) tax payable'),
      M(495, 'Bank levy payable'), M(496, 'Bank surcharge payable'), M(497, 'Residential Property Developer Tax (RPDT) payable')] },
  ],
  [
    { h: 'Calculation of tax outstanding or overpaid - continued', rows: [M(500, 'CFC tax, bank levy, bank surcharge and RPDT payable - total of boxes 490, 495, 496 and 497'),
      M(501, 'EOGPL payable'), M(502, 'EGL payable'), M(505, 'Supplementary charge (ring fence trades) payable'), M(510, 'Tax chargeable - total of boxes 475, 480, 500, 501, 502 and 505'),
      M(515, 'Income Tax deducted from gross income included in profits'), M(520, 'Income Tax repayable to the company'),
      M(525, 'Self-assessment of tax payable before restitution tax and coronavirus support scheme overpayments - box 510 minus box 515'),
      M(526, 'Coronavirus support schemes overpayment now due - total of boxes 471 and 474 minus boxes 472 and 473'), M(527, 'Restitution tax'),
      M(528, 'Self-assessment of tax payable - total of boxes 525, 526 and 527')] },
    { h: 'Tax reconciliation', rows: [M(530, 'Research and Development credit'), M(540, 'Creatives tax credit'), M(541, 'Audio-Visual expenditure credit (AVEC) and Video Games expenditure credit (VGEC)'),
      M(545, 'Total of Research and Development credit, creatives tax credit and AVEC/VGEC - total box 530 to 541'), M(550, 'Land remediation tax credit'),
      M(555, 'Life assurance company tax credit'), M(560, 'Total land remediation and life assurance company tax credit - total box 550 and 555'),
      M(565, 'Capital allowances first-year tax credit'), M(570, 'Surplus Research and Development credits and creatives tax credit payable - box 545 minus box 525')] },
  ],
  [
    { h: 'Tax reconciliation - continued', rows: [M(575, 'Land remediation or life assurance company tax credit payable - total of boxes 545 and 560 minus boxes 525 and 570'),
      M(580, 'Capital allowances first-year tax credit payable - boxes 545, 560 and 565 minus boxes 525, 570 and 575'), M(585, 'Ring fence Corporation Tax included'),
      M(586, 'NI Corporation Tax included'), M(590, 'Ring fence supplementary charge included'), M(595, 'Tax already paid (and not already repaid)'),
      M(600, 'Tax outstanding - box 525 minus boxes 545, 560, 565 and 595'), M(605, 'Tax overpaid including surplus or payable credits - total sum of boxes 545, 560, 565 and 595 minus 525'),
      M(610, 'Group tax refunds surrendered to this company'), M(614, 'Audio-Visual expenditure credit and Video Games expenditure credit surrendered to this company'),
      M(615, 'Research and Development expenditure credits surrendered to this company')] },
    { h: 'Exporter information', rows: [N('During the return period, did the company export goods and/or services to individuals, enterprises or organisations outside the United Kingdom (UK)?'),
      X(616, 'Yes - goods'), X(617, 'Yes - services'), X(618, 'No - neither')] },
    { h: 'Indicators and information', rows: [M(620, 'Franked investment income/Exempt ABGH distributions'), { b: 625, l: 'Number of 51% group companies', t: 'num' },
      N("Put an 'X' in the relevant boxes, if in the period, the company:"),
      X(630, 'should have made (whether it has or not) instalment payments as a large company under the Corporation Tax (Instalment Payments) Regulations'),
      X(631, 'should have made (whether it has or not) instalment payments as a very large company under the Corporation Tax (Instalment Payments) Regulations'),
      X(635, 'is within a group payments arrangement for the period'), X(640, 'has written down or sold intangible assets'), X(645, 'has made cross-border royalty payments'),
      M(647, 'Eat Out to Help Out Scheme: reimbursed discounts included as taxable income')] },
  ],
  [
    { h: 'Information about enhanced expenditure and tax reliefs', rows: [N('Research and Development (R&D) or creatives enhanced expenditure and tax reliefs'),
      X(650, "Put an 'X' in box 650 if an R&D claim is made by a small or medium-sized enterprise (SME), including a SME subcontractor to a large company"),
      X(653, "Put an 'X' in box 653 if the claim is made by an R&D intensive SME"), X(655, "Put an 'X' in box 655 if the claim is made by a large company"),
      X(656, "Put an 'X' in box 656 to confirm that an R&D claim notification form has been submitted"), X(657, "Put an 'X' in box 657 to confirm that an R&D additional information form has been submitted"),
      X(658, "Put an 'X' in box 658 to confirm that a Creatives additional information form has been submitted"),
      M(659, 'R&D expenditure qualifying for SME/R&D intensive SME relief'), M(660, 'R&D enhanced expenditure'), M(663, 'Creatives core expenditure'), M(665, 'Creatives additional deduction'),
      M(670, 'R&D enhanced expenditure and creatives additional deduction - total box 660 and box 665'), M(675, 'R&D enhanced expenditure of a SME on work subcontracted to it by a large company'),
      M(680, 'Vaccine research expenditure')] },
    { h: 'Land remediation enhanced expenditure', rows: [M(685, 'Enter the total enhanced expenditure')] },
    { h: 'Information about capital allowances and balancing charges/disposal values', rows: [N('Allowances and charges in the calculation of trading profits and losses  |  Capital allowances  |  Balancing charges'),
      P('Annual investment allowance', 690), P('Full expensing', 688, 689), P('Machinery and plant - super-deduction', 691, 692), P('Machinery and plant - special rate allowance', 693, 694),
      P('Machinery and plant - special rate pool', 695, 700), P('Machinery and plant - main pool', 705, 710), P('Structures and buildings', 711), P('Business premises renovation', 715, 720),
      P('Other allowances and charges', 725, 730)] },
  ],
  [
    { h: 'Allowances and charges in the calculation of trading profits and losses - continued', rows: [N('Capital allowances  |  Disposal value'),
      P('Electric vehicle charge-points', 713, 714), P('Enterprise zones', 721, 722), P('Zero-emission goods vehicles', 723, 724), P('Zero-emission cars', 726, 727)] },
    { h: 'Allowances and charges not included in the calculation of trading profits and losses', rows: [N('Capital allowances  |  Balancing charges'),
      P('Annual investment allowance', 735), P('Structures and buildings', 736), P('Full expensing', 733, 734), P('Business premises renovation', 740, 745),
      P('Machinery and plant - super-deduction', 741, 742), P('Machinery and plant - special rate allowance', 743, 744), P('Other allowances and charges', 750, 755),
      N('Capital allowances  |  Disposal value'), P('Electric vehicle charge-points', 737, 738), P('Enterprise zones', 746, 747), P('Zero-emission goods vehicles', 748, 749), P('Zero-emission cars', 751, 752)] },
  ],
  [
    { h: 'Qualifying expenditure', rows: [M(760, 'Machinery and plant on which first year allowance is claimed'), M(765, 'Designated environmentally friendly machinery and plant'),
      M(770, 'Machinery and plant on long-life assets and integral features'), M(771, 'Structures and buildings'), M(772, 'Machinery and plant - super-deduction'),
      M(773, 'Machinery and plant - special rate allowance'), M(775, 'Other machinery and plant')] },
    { h: 'Losses, deficits and excess amounts - Amount arising', rows: [N('Amount  |  Maximum available for surrender as group relief'),
      P('Losses of trades carried on wholly or partly in the UK', 780, 785), P('Losses of trades carried on wholly outside the UK', 790),
      P('Non-trade deficits on loan relationships and derivative contracts', 795, 800), P('UK property business losses', 805, 810), P('Overseas property business losses', 815),
      P('Losses from miscellaneous transactions', 820), P('Capital losses', 825), P('Non-trading losses on intangible fixed assets', 830, 835)] },
    { h: 'Excess amounts', rows: [N('Amount  |  Maximum available for surrender as group relief'),
      P('Non-trade capital allowances', null, 840), P('Qualifying donations', null, 845), P('Management expenses', 850, 855)] },
  ],
  [
    { h: 'Northern Ireland information', rows: [M(856, 'Amount of group relief claimed which relates to NI trading losses used against rest of UK/mainstream profits'),
      M(857, 'Amount of group relief claimed which relates to NI trading losses used against NI trading profits'),
      M(858, 'Amount of group relief claimed which relates to rest of UK/mainstream losses used against NI trading profits')] },
    { h: 'Overpayments and repayments - Small repayments', rows: [M(860, 'Do not repay sums of (this amount or less)'),
      N('Read the overpayments and repayments section of the Company Tax Return Guide for specific guidance on when and how to make an entry in this box.')] },
    { h: 'Repayments for the period covered by this return', rows: [M(865, 'Repayment of Corporation Tax'), M(870, 'Repayment of Income Tax'), M(875, 'Payable Research and Development tax credit'),
      M(880, 'Payable Research and Development expenditure credit'), M(885, 'Payable creatives tax credit'), M(886, 'Payable Audio-Visual expenditure credit and Video Games expenditure credit'),
      M(890, 'Payable land remediation or life assurance company tax credit'), M(895, 'Payable capital allowances first-year tax credit')] },
    { h: 'Surrender of tax refund within group', rows: [N('Including surrenders under the Instalment Payments Regulations'), M(900, 'The following amount is to be surrendered'),
      N("Put an 'X' in the appropriate boxes below"), X(905, 'the joint Notice is attached'), X(910, 'will follow'), M(915, 'Please stop repayment of the following amount until we send you the Notice')] },
  ],
  [
    { h: 'Bank details (for a person to whom a repayment is to be made)', rows: [T(920, 'Name of bank or building society'), T(925, 'Branch sort code'), T(930, 'Account number'), T(935, 'Name of account'), T(940, 'Building society reference')] },
    { h: 'Payments to a person other than the company', rows: [X(943, "Put an 'X' in box 943 if there is a R&D payable credit and one of the conditions listed in the CT600 Guide is applicable"),
      T(945, 'Complete the authority below if you want the repayment to be made to a person other than the company. I, as (enter status - for example, company secretary, treasurer, liquidator or authorised agent)'),
      T(950, 'of (enter company name)'), T(955, 'authorise (enter name)'), T(960, 'of address (enter address)'), T(965, 'Nominee reference (to receive payment on company\'s behalf)'), T(970, 'Name')] },
    { h: 'Declaration', rows: [N('I declare that the information I have given on this Company Tax Return and any supplementary pages is correct and complete to the best of my knowledge and belief. I understand that giving false information in the return, or concealing any part of the company\'s profits or tax payable, can lead to both the company and me being prosecuted.'),
      T(975, 'Name'), { b: 980, l: 'Date', t: 'date' }, T(985, 'Status')] },
  ],
]

// the table of tax at each financial-year rate: first year starts at box 330, second year at box 380
const FY = [
  { fy: 330, rows: [[335, 340, 345], [350, 355, 360], [365, 370, 375]] },
  { fy: 380, rows: [[385, 390, 395], [400, 405, 410], [415, 420, 425]] },
]

const val = (b) => {
  const i = props.info || {}
  switch (b) {
    case 1: return i.name || ''
    case 2: return i.number || ''
    case 3: return i.utr || ''
    case 80: return i.attached ? 'X' : ''
  }
  const v = isCalc(b) ? props.values[b] : props.entries[b]
  return v === undefined || v === null ? '' : String(v)
}
function dateParts(b) {
  const iso = b === 30 ? (props.info || {}).start : b === 35 ? (props.info || {}).end : (props.entries[b] || '')
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return ['', '', '']
  return [iso.slice(8, 10), iso.slice(5, 7), iso.slice(0, 4)]
}
// money value "75068.49" -> 11 pound cells + 2 pence cells
function cells(v) {
  if (v === '' || v === undefined) return { pounds: Array(11).fill(''), pence: ['', ''] }
  const [p, c = '00'] = String(v).split('.')
  const pounds = p.replace('-', '').padStart(11, ' ').slice(-11).split('').map(x => x.trim())
  return { pounds, pence: (c + '00').slice(0, 2).split('') }
}
const ticked = (b) => val(b).toUpperCase() === 'X' || val(b).toLowerCase() === 'yes'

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
</script>

<template>
  <div class="ct">
    <div v-for="(page, pi) in PAGES" :key="pi" class="ctpage">
      <div v-if="pi === 0" class="cthead"><div><b>HM Revenue &amp; Customs</b></div>
        <div class="r"><div class="ttl">Company Tax Return</div><div class="sub">CT600 (2026) Version 3</div><div class="sub2">for accounting periods starting on or after 1 April 2015</div></div></div>
      <section v-for="(s, si) in page" :key="si">
        <h3>{{ s.h }}</h3>
        <div class="box">
          <template v-for="(r, ri) in s.rows" :key="ri">
            <div v-if="r.t === 'note'" class="note">{{ r.l }}</div>
            <div v-else-if="r.t === 'pair'" class="row">
              <div class="lab">{{ r.l }}</div>
              <div class="pair">
                <span v-if="r.a" class="grp"><i class="bn">{{ r.a }}</i><input v-if="editable" class="hand" :value="val(r.a)" placeholder="0.00" @input="change(r.a, $event.target.value, true)"><span v-else class="pd" :class="{ hd: val(r.a) }"><em>£</em><b v-for="(c, k) in cells(val(r.a)).pounds" :key="k">{{ c }}</b></span></span>
                <span v-else class="grp"></span>
                <span v-if="r.c" class="grp"><i class="bn">{{ r.c }}</i><input v-if="editable" class="hand" :value="val(r.c)" placeholder="0.00" @input="change(r.c, $event.target.value, true)"><span v-else class="pd" :class="{ hd: val(r.c) }"><em>£</em><b v-for="(c, k) in cells(val(r.c)).pounds" :key="k">{{ c }}</b></span></span>
              </div>
            </div>
            <div v-else-if="r.t === 'fytable'" class="fy">
              <div class="fyh">Enter how much profit has to be charged and at what rate</div>
              <table><thead><tr><th></th><th>Financial year (yyyy)</th><th></th><th>Amount of profit</th><th></th><th>Rate of tax %</th><th></th><th>Tax</th></tr></thead>
                <tbody v-for="y in FY" :key="y.fy">
                  <tr v-for="(row, k) in y.rows" :key="k">
                    <td><i v-if="k === 0" class="bn">{{ y.fy }}</i></td><td>{{ k === 0 ? val(y.fy) : '' }}</td>
                    <td><i class="bn">{{ row[0] }}</i></td><td>{{ val(row[0]) ? '£ ' + val(row[0]) : '£' }}</td>
                    <td><i class="bn">{{ row[1] }}</i></td><td>{{ val(row[1]) }}</td>
                    <td><i class="bn">{{ row[2] }}</i></td><td>{{ val(row[2]) ? '£ ' + val(row[2]) : '£' }}</td>
                  </tr>
                </tbody></table>
            </div>
            <div v-else class="row">
              <div class="lab"><i class="bn" :class="{ plain: false }">{{ r.b }}</i>{{ r.l }}</div>
              <input v-if="editable && !isCalc(r.b) && r.t === 'money'" class="hand" :value="val(r.b)" placeholder="0.00" @input="change(r.b, $event.target.value, true)">
              <input v-else-if="editable && !isCalc(r.b) && r.t === 'tick'" type="checkbox" :checked="ticked(r.b)" @change="change(r.b, $event.target.checked ? 'X' : '')">
              <input v-else-if="editable && !isCalc(r.b) && r.t === 'date'" type="date" class="hand" :value="val(r.b)" @input="change(r.b, $event.target.value)">
              <input v-else-if="editable && !isCalc(r.b)" class="hand wide" :value="val(r.b)" @input="change(r.b, $event.target.value)">
              <div v-else-if="r.t === 'money'" class="pd" :class="{ hd: !isCalc(r.b) && val(r.b) }"><em>£</em><b v-for="(c, k) in cells(val(r.b)).pounds" :key="k">{{ c }}</b><u>.</u><b v-for="(c, k) in cells(val(r.b)).pence" :key="'p' + k" class="pn">{{ val(r.b) ? c : '0' }}</b></div>
              <div v-else-if="r.t === 'tick'" class="tk" :class="{ hd: !isCalc(r.b) && val(r.b) }">{{ ticked(r.b) ? 'X' : '' }}</div>
              <div v-else-if="r.t === 'date'" class="dt"><b v-for="(c, k) in dateParts(r.b).join('').split('')" :key="k">{{ c }}</b><template v-if="!dateParts(r.b)[0]"><b v-for="k in 8" :key="'e' + k"></b></template></div>
              <div v-else-if="r.t === 'num'" class="tx short" :class="{ hd: !isCalc(r.b) && val(r.b) }">{{ val(r.b) }}</div>
              <div v-else class="tx" :class="{ hd: !isCalc(r.b) && val(r.b) }">{{ val(r.b) }}</div>
            </div>
          </template>
        </div>
      </section>
      <div class="ctfoot"><span>CT600(2026) Version 3</span><span>Page {{ pi + 1 }}</span><span>HMRC 04/26</span></div>
    </div>
  </div>
</template>

<style scoped>
.ct { color: #000; font-family: Arial, Helvetica, sans-serif; }
.ctpage { background: #fff; width: 794px; max-width: 100%; margin: 0 auto 16px; padding: 28px 38px 20px; box-sizing: border-box; position: relative; font-size: 11px; }
.cthead { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 12px; }
.cthead .r { text-align: right; } .ttl { color: #00918a; font-size: 26px; font-weight: 700; } .sub { color: #00918a; font-weight: 700; font-size: 14px; } .sub2 { color: #00918a; font-weight: 700; font-size: 11px; }
section h3 { font-size: 15px; font-weight: 400; margin: 14px 0 4px; color: #111; }
.box { background: #e5f0ef; border: 1px solid #7fc2bd; padding: 6px 8px; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 4px 0; break-inside: avoid; }
.lab { flex: 1 1 auto; font-weight: 700; line-height: 1.25; }
.note { font-weight: 700; padding: 3px 0; }
.bn { display: inline-block; background: #00918a; color: #fff; font-style: normal; font-size: 9px; padding: 2px 4px; margin-right: 8px; min-width: 20px; text-align: center; border-radius: 1px; }
.pd { display: inline-flex; align-items: center; flex: 0 0 auto; }
.pd em { color: #9bcbc7; font-style: normal; margin-right: 2px; }
.pd b, .dt b { display: inline-block; width: 16px; height: 20px; border: 1px solid #7fc2bd; background: #fff; text-align: center; line-height: 20px; font-weight: 400; font-size: 11px; }
.pd b + b, .dt b + b { margin-left: -1px; }
.pd u { text-decoration: none; margin: 0 2px; } .pd .pn { color: #333; }
.tk { width: 20px; height: 20px; border: 1px solid #7fc2bd; background: #fff; text-align: center; line-height: 20px; font-weight: 700; flex: 0 0 auto; }
.tx { flex: 0 0 52%; min-height: 20px; border: 1px solid #7fc2bd; background: #fff; padding: 2px 6px; line-height: 16px; } .tx.short { flex: 0 0 90px; text-align: right; }
.dt { display: inline-flex; flex: 0 0 auto; }
.pair { display: flex; gap: 22px; flex: 0 0 auto; } .grp { display: inline-flex; align-items: center; min-width: 236px; }
.pair .pd b { width: 14px; }
.fy table { width: 100%; border-collapse: collapse; font-size: 10px; } .fy th { background: #f0f7f6; font-weight: 400; text-align: left; border: 1px solid #7fc2bd; padding: 2px 4px; }
.fy td { border: 1px solid #7fc2bd; background: #fff; padding: 2px 4px; height: 20px; } .fyh { font-size: 12px; padding: 4px 0; }
.hand { border: 1px solid #7fc2bd; background: #fffbe6; padding: 2px 6px; height: 22px; font-size: 11px; width: 170px; box-sizing: border-box; } .hand.wide { width: 52%; }
.hd, .hd b { background: #eaf2ff !important; }
.ctfoot { display: flex; justify-content: space-between; font-family: 'Courier New', monospace; font-size: 11px; margin-top: 14px; }
@media print {
  .ctpage { width: auto; margin: 0; padding: 12mm 14mm 6mm; page-break-after: always; break-after: page; }
  .ctpage:last-child { page-break-after: auto; break-after: auto; }
  .ctfoot { display: none; }
}
</style>