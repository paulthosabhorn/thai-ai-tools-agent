from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Callable

from agent.ethics import check_url_policy


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


WEB_TOOLS_META = [
    {
        "slug": "profit-calculator",
        "title_th": "เครื่องคำนวณกำไรสุทธิ Shopee / Lazada / TikTok Shop (ฟรี 100%)",
        "short_title_th": "คำนวณกำไร Shopee / Lazada / TikTok",
        "badge_th": "แม่ค้าออนไลน์",
        "description_th": "คำนวณกำไรสุทธิต่อชิ้น หักค่าคอม GP ค่าธุรกรรม ค่าส่งฟรี VAT 7% บนค่าธรรมเนียม ค่าแอด พร้อมหาจุดคุ้มทุนและเทียบ 3 แพลตฟอร์มทันที",
        "icon": "🧮",
    },
    {
        "slug": "quotation-maker",
        "title_th": "ตัวสร้างใบเสนอราคา / ใบแจ้งหนี้ / ใบเสร็จ PDF ภาษาไทย (ฟรี 100%)",
        "short_title_th": "สร้างใบเสนอราคา / ใบแจ้งหนี้ PDF",
        "badge_th": "ฟรีแลนซ์ & SME",
        "description_th": "ออกเอกสารธุรกิจภาษาไทยขนาด A4 พร้อมคำนวณ VAT 7%, หัก ณ ที่จ่าย 3%, แปลงคำอ่าน 'บาทถ้วน' อัตโนมัติ และแนบ QR PromptPay ของคุณเอง (ทำบนเครื่อง 100%)",
        "icon": "📄",
    },
    {
        "slug": "tax-baht-text",
        "title_th": "คำนวณ VAT 7% / หัก ณ ที่จ่าย 3% + แปลงตัวเลขเป็นคำอ่านภาษาไทย (บาทถ้วน)",
        "short_title_th": "คำนวณ VAT 7% / หัก 3% & บาทถ้วน",
        "badge_th": "บัญชี & เอกสาร",
        "description_th": "ถอด VAT 7% ใน/นอก, คำนวณภาษีหัก ณ ที่จ่าย 1%–5%, หาเงินโอนสุทธิจริง และแปลงตัวเลขเป็นคำอ่านภาษาไทย (บาทถ้วน) กดคัดลอกได้ใน 1 คลิก",
        "icon": "🧾",
    },
]

TOOLS_APP_CSS = """
.tool-workspace {
  display: grid;
  grid-template-columns: 1.05fr 0.95fr;
  gap: 20px;
  align-items: start;
  margin: 20px 0 28px;
}
@media (max-width: 880px) {
  .tool-workspace { grid-template-columns: 1fr; }
}
.panel {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  box-shadow: var(--shadow);
}
.panel h2 { margin: 0 0 12px; font-size: 1.2rem; }
.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
@media (max-width: 560px) {
  .field-grid { grid-template-columns: 1fr; }
}
.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.field label {
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--text);
}
.field .hint {
  font-size: 0.78rem;
  color: var(--muted);
}
.field input[type="text"],
.field input[type="date"],
.field input[type="email"],
.field input[type="file"],
.field select,
.field textarea {
  font: inherit;
  font-size: max(1rem, 1em);
  min-height: 48px;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1.5px solid var(--border);
  background: var(--bg);
  color: var(--text);
  width: 100%;
  box-sizing: border-box;
}
.field textarea { min-height: 78px; resize: vertical; }
.field input:user-invalid { border-color: #dc2626; }
.radio-group {
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 12px 14px;
  margin: 0 0 14px;
  display: flex;
  flex-wrap: wrap;
  gap: 10px 16px;
}
.radio-group legend {
  font-size: 0.88rem;
  font-weight: 700;
  padding: 0 6px;
  color: var(--text);
}
.radio-opt, .check-opt {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  cursor: pointer;
  font-weight: 500;
  font-size: 0.95rem;
}
.radio-opt input, .check-opt input {
  width: 18px;
  height: 18px;
  accent-color: var(--accent);
  cursor: pointer;
}
.kpi-hero {
  border-radius: 14px;
  padding: 18px;
  background: var(--accent-soft);
  border: 1.5px solid var(--accent-border);
  margin-bottom: 14px;
}
.kpi-hero.is-loss {
  background: rgba(220, 38, 38, 0.1);
  border-color: rgba(220, 38, 38, 0.4);
}
.kpi-hero.is-warn {
  background: var(--warn-bg);
  border-color: var(--warn-border);
}
.kpi-big {
  font-size: clamp(1.7rem, 4vw, 2.3rem);
  font-weight: 800;
  line-height: 1.15;
  color: var(--accent);
}
.kpi-hero.is-loss .kpi-big { color: #dc2626; }
.kpi-hero.is-warn .kpi-big { color: var(--warn-text); }
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 14px;
}
.kpi-mini {
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 11px;
  padding: 12px;
}
.kpi-mini .k-lbl { font-size: 0.8rem; color: var(--muted); }
.kpi-mini .k-val { font-size: 1.15rem; font-weight: 700; margin-top: 2px; }
.table-wrapper {
  overflow: auto;
  max-inline-size: 100%;
  border: 1px solid var(--border);
  border-radius: 12px;
  container-type: inline-size;
}
.data-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 0.92rem;
}
.data-table caption {
  text-align: left;
  font-weight: 700;
  padding: 12px 14px 8px;
  color: var(--text);
}
.data-table th, .data-table td {
  padding: 10px 12px;
  border-bottom: 1px solid var(--border);
  text-align: left;
}
.data-table thead th {
  position: sticky;
  inset-block-start: 0;
  background: var(--surface-alt);
  font-weight: 700;
  z-index: 1;
}
.data-table td.num, .data-table th.num { text-align: right; font-variant-numeric: tabular-nums; }
@container (width < 420px) {
  .data-table.stack-mobile, .data-table.stack-mobile caption, .data-table.stack-mobile tbody, .data-table.stack-mobile tr, .data-table.stack-mobile th, .data-table.stack-mobile td {
    display: block;
  }
  .data-table.stack-mobile thead { display: none; }
  .data-table.stack-mobile tr {
    border: 1px solid var(--border);
    border-radius: 10px;
    margin: 8px;
    padding: 6px;
    background: var(--surface);
  }
  .data-table.stack-mobile td {
    border: 0;
    padding: 5px 8px;
    display: flex;
    justify-content: space-between;
    gap: 10px;
    text-align: right;
  }
  .data-table.stack-mobile td::before {
    content: attr(data-label);
    font-weight: 600;
    color: var(--muted);
    text-align: left;
  }
}

/* Printable Thai A4 Quotation / Invoice Document */
.doc-sheet {
  background: #ffffff;
  color: #0f172a;
  border: 1px solid #cbd5e1;
  border-radius: 12px;
  padding: 28px;
  box-shadow: var(--shadow);
  font-size: 0.92rem;
}
.doc-head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  border-bottom: 2px solid #0f766e;
  padding-bottom: 14px;
  margin-bottom: 16px;
}
.doc-title {
  font-size: 1.45rem;
  font-weight: 800;
  color: #0f766e;
  margin: 0;
  text-align: right;
}
.doc-items-table {
  width: 100%;
  border-collapse: collapse;
  margin: 14px 0;
  font-size: 0.88rem;
}
.doc-items-table th {
  background: #0f766e;
  color: #ffffff;
  padding: 8px 10px;
  text-align: left;
}
.doc-items-table td {
  padding: 8px 10px;
  border-bottom: 1px solid #e2e8f0;
}
.doc-items-table th.num, .doc-items-table td.num { text-align: right; font-variant-numeric: tabular-nums; }
.doc-summary {
  display: grid;
  grid-template-columns: 1.1fr 0.9fr;
  gap: 16px;
  margin-top: 14px;
  align-items: start;
}
.baht-text-box {
  background: #f0fdfa;
  border: 1px solid #99f6e4;
  border-radius: 8px;
  padding: 10px 12px;
  font-weight: 700;
  color: #115e59;
  margin-bottom: 10px;
}
.item-editor-row {
  display: grid;
  grid-template-columns: 1.8fr 0.65fr 0.85fr auto;
  gap: 8px;
  margin-bottom: 8px;
  align-items: center;
}
@media (max-width: 600px) {
  .item-editor-row { grid-template-columns: 1fr 1fr; }
}
.doc-qr-preview {
  max-width: 140px;
  max-height: 140px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  padding: 4px;
  background: #ffffff;
  margin-top: 8px;
}
@media print {
  header.topbar, footer, .no-print, dialog { display: none !important; }
  body { background: #ffffff !important; color: #0f172a !important; }
  .container { width: 100% !important; max-width: none !important; margin: 0 !important; padding: 0 !important; }
  .tool-workspace { display: block !important; margin: 0 !important; }
  .doc-sheet { border: 0 !important; box-shadow: none !important; padding: 0 !important; }
}
"""

THAI_BAHT_TEXT_JS = r"""
function thaiBahtText(amount) {
  if (!Number.isFinite(amount)) return "ศูนย์บาทถ้วน";
  const isNeg = amount < 0;
  const abs = Math.round(Math.abs(amount) * 100);
  const baht = Math.floor(abs / 100);
  const satang = abs % 100;
  const digits = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"];
  const units = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน", "ล้าน"];

  function readInt(num) {
    if (num === 0) return "";
    const str = String(num);
    let res = "";
    const len = str.length;
    for (let i = 0; i < len; i++) {
      const d = Number(str[i]);
      const pos = len - i - 1;
      const unitIdx = pos % 6;
      if (pos > 0 && unitIdx === 0) {
        res = readInt(Math.floor(num / 1000000)) + "ล้าน" + readInt(num % 1000000);
        return res;
      }
      if (d === 0) continue;
      if (unitIdx === 0 && d === 1 && len > 1 && Number(str[i - 1]) !== 0) {
        res += "เอ็ด";
      } else if (unitIdx === 1 && d === 2) {
        res += "ยี่สิบ";
      } else if (unitIdx === 1 && d === 1) {
        res += "สิบ";
      } else {
        res += digits[d] + units[unitIdx];
      }
    }
    return res;
  }

  let out = baht === 0 && satang === 0 ? "ศูนย์บาทถ้วน" : "";
  if (!out) {
    if (baht > 0) out += readInt(baht) + "บาท";
    if (satang === 0) out += "ถ้วน";
    else out += readInt(satang) + "สตางค์";
  }
  return (isNeg ? "ลบ" : "") + out;
}

function parseMoney(val) {
  const cleaned = String(val || "").replace(/,/g, "").trim();
  const n = Number(cleaned);
  return Number.isFinite(n) && n >= 0 ? n : 0;
}

function fmtMoney(n) {
  return (Number.isFinite(n) ? n : 0).toLocaleString("th-TH", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}
"""


def _render_seller_affiliates(monetization: dict[str, Any]) -> str:
    gear_items = monetization.get("thai_gear_recommendations") or []
    matched = [
        g
        for g in gear_items
        if g.get("category") in ("seller", "business")
        and (
            check_url_policy(g.get("shopee_affiliate_url", "")).accepted
            or check_url_policy(g.get("lazada_affiliate_url", "")).accepted
        )
    ]
    if not matched:
        return ""
    cards = []
    for g in matched[:2]:
        links = []
        if check_url_policy(g.get("shopee_affiliate_url", "")).accepted:
            links.append(
                f'<a class="btn" href="{_esc(g["shopee_affiliate_url"])}" target="_blank" rel="sponsored noopener noreferrer">ดูบน Shopee (Affiliate) ↗</a>'
            )
        if check_url_policy(g.get("lazada_affiliate_url", "")).accepted:
            links.append(
                f'<a class="btn" href="{_esc(g["lazada_affiliate_url"])}" target="_blank" rel="sponsored noopener noreferrer">ดูบน Lazada (Affiliate) ↗</a>'
            )
        cards.append(
            f"""<article class="stat-card">
  <span class="tag tag-aff">อุปกรณ์แนะนำสำหรับร้านค้า (Affiliate)</span>
  <h3 style="margin:8px 0 4px;font-size:1.02rem">{_esc(g.get("title_th", ""))}</h3>
  <p style="margin:0 0 10px;color:var(--muted);font-size:0.88rem">{_esc(g.get("note_th", ""))}</p>
  <div style="display:flex;gap:8px;flex-wrap:wrap">{"".join(links)}</div>
</article>"""
        )
    return f'<section style="margin:24px 0" aria-label="อุปกรณ์แนะนำสำหรับร้านค้า"><div class="tool-grid">{"".join(cards)}</div></section>'


def render_web_tools(
    site_config: dict[str, Any],
    monetization: dict[str, Any],
    updated_th: str,
    out_dir: Path,
    render_head: Callable[..., str],
    render_nav: Callable[..., str],
    render_payment_dialog: Callable[..., str],
    render_footer: Callable[..., str],
) -> list[str]:
    """Generate 3 free interactive Thai business web tools + hub page in site/tools-app/."""
    app_dir = out_dir / "tools-app"
    app_dir.mkdir(parents=True, exist_ok=True)
    (app_dir / "tools-app.css").write_text(TOOLS_APP_CSS.strip() + "\n", encoding="utf-8")

    site_name = site_config.get("site_name", "ThaiAIHub")
    site_url = site_config.get("site_url", "").rstrip("/")
    og_image_url = f"{site_url}/assets/og-cover.png" if site_url else ""
    pro_price = _esc((monetization.get("digital_product") or {}).get("price_thb", 89))
    sme_price = _esc((monetization.get("sme_service") or {}).get("price_thb", 990))
    aff_html = _render_seller_affiliates(monetization)

    urls: list[str] = []

    def head_with_extra(title: str, desc: str, canonical: str, ld: dict[str, Any] | None = None) -> str:
        base = render_head(
            title,
            desc,
            canonical,
            "../styles.css",
            ld,
            prefix="../",
            og_image_url=og_image_url,
            site_name=site_name,
        )
        return base.replace("</head>", '  <link rel="stylesheet" href="tools-app.css">\n</head>')

    # 1. tools-app/profit-calculator.html
    profit_canonical = f"{site_url}/tools-app/profit-calculator.html" if site_url else "tools-app/profit-calculator.html"
    urls.append(profit_canonical)
    profit_ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "เครื่องคำนวณกำไรสุทธิ Shopee / Lazada / TikTok Shop",
        "applicationCategory": "BusinessApplication",
        "operatingSystem": "Web",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "THB"},
        "url": profit_canonical,
    }
    profit_js = THAI_BAHT_TEXT_JS + r"""
(() => {
  const PRESETS = {
    shopee: { name: "Shopee", gp: 7.49, tx: 3.21, prog: 6.42, aff: 5.00, vatOnFee: true },
    lazada: { name: "Lazada", gp: 6.42, tx: 3.21, prog: 6.00, aff: 5.00, vatOnFee: true },
    tiktok: { name: "TikTok Shop", gp: 6.42, tx: 3.21, prog: 5.35, aff: 10.00, vatOnFee: true },
    custom: { name: "กำหนดเอง", gp: 0, tx: 0, prog: 0, aff: 0, vatOnFee: false },
  };
  const $ = (id) => document.getElementById(id);
  const form = $("profit-form");
  if (!form) return;

  function calcFor(price, cost, pack, ship, ads, gp, tx, prog, aff, vatOnFee) {
    const rawFee = price * (gp + tx + prog + aff) / 100;
    const feeTotal = vatOnFee ? rawFee * 1.07 : rawFee;
    const totalCost = cost + pack + ship + ads + feeTotal;
    const profit = price - totalCost;
    const margin = price > 0 ? (profit / price) * 100 : 0;
    const feeRate = ((gp + tx + prog + aff) / 100) * (vatOnFee ? 1.07 : 1);
    const fixedCost = cost + pack + ship + ads;
    const breakEven = feeRate < 0.99 ? fixedCost / (1 - feeRate) : 0;
    const targetMargin = Math.min(80, Math.max(0, parseMoney($("target-margin").value))) / 100;
    const denom = 1 - feeRate - targetMargin;
    const suggestedPrice = denom > 0.01 ? (cost + pack + ship + ads) / denom : 0;
    const maxCpa = Math.max(0, price - cost - pack - ship - feeTotal);
    const minRoas = maxCpa > 0 ? price / maxCpa : 0;
    return { rawFee, feeTotal, totalCost, profit, margin, breakEven, suggestedPrice, maxCpa, minRoas };
  }

  let latestSummary = "";
  let latestRows = [];

  function render() {
    const basePrice = parseMoney($("base-price").value);
    const autoMarkup = $("auto-markup-30").checked;
    const sellInput = $("sell-price");
    if (autoMarkup) {
      sellInput.value = String(Math.ceil(basePrice * 1.3));
    }
    const price = parseMoney(sellInput.value);
    const cost = parseMoney($("unit-cost").value);
    const pack = parseMoney($("pack-cost").value);
    const ship = parseMoney($("ship-cost").value);
    const ads = parseMoney($("ads-cost").value);
    const gp = parseMoney($("gp-pct").value);
    const tx = parseMoney($("tx-pct").value);
    const prog = parseMoney($("prog-pct").value);
    const aff = parseMoney($("aff-pct").value);
    const vatOnFee = $("vat-on-fee").checked;

    const r = calcFor(price, cost, pack, ship, ads, gp, tx, prog, aff, vatOnFee);
    const hero = $("kpi-hero");
    hero.classList.remove("is-loss", "is-warn");
    let badge = "✅ กำไรแข็งแรง";
    if (r.profit <= 0) {
      hero.classList.add("is-loss");
      badge = "❌ ขาดทุน! ควรบวกเพิ่มอย่างน้อย +30% หรือลดต้นทุน";
    } else if (r.margin < 15) {
      hero.classList.add("is-warn");
      badge = "⚠️ กำไรค่อนข้างบาง (< 15%) ระวังค่าแอด/แคมเปญบานปลาย";
    }

    const plus30Price = Math.ceil(basePrice * 1.3);
    $("res-profit").textContent = (r.profit >= 0 ? "+" : "") + fmtMoney(r.profit) + " บาท / ชิ้น";
    $("res-margin").textContent = "อัตรากำไรสุทธิ " + r.margin.toFixed(1) + "% (ราคาขายบนแพลตฟอร์ม " + fmtMoney(price) + "฿) · " + badge;
    $("res-fees").textContent = fmtMoney(r.feeTotal) + " ฿ (" + (price > 0 ? ((r.feeTotal / price) * 100).toFixed(1) : "0.0") + "%)";
    $("res-breakeven").textContent = fmtMoney(r.breakEven) + " ฿";
    $("res-suggested").textContent = fmtMoney(plus30Price) + " ฿ (ตามเป้า " + (r.suggestedPrice > 0 ? fmtMoney(r.suggestedPrice) + "฿" : "-") + ")";
    $("res-roas").textContent = r.minRoas > 0 ? r.minRoas.toFixed(2) + "x (Max CPA " + fmtMoney(r.maxCpa) + "฿)" : "-";

    const tbody = $("compare-tbody");
    tbody.replaceChildren();
    latestRows = [];
    ["shopee", "lazada", "tiktok"].forEach((key) => {
      const p = PRESETS[key];
      const cr = calcFor(price, cost, pack, ship, ads, p.gp, p.tx, p.prog, p.aff, p.vatOnFee);
      latestRows.push([p.name, price, cost + pack + ship + ads, cr.feeTotal, cr.profit, cr.margin]);
      const tr = document.createElement("tr");
      const cells = [
        [p.name, "แพลตฟอร์ม", false],
        [fmtMoney(cr.feeTotal) + " ฿", "ค่าธรรมเนียม+VAT7%", true],
        [(cr.profit >= 0 ? "+" : "") + fmtMoney(cr.profit) + " ฿", "กำไรสุทธิ", true],
        [cr.margin.toFixed(1) + "%", "Margin %", true],
        [fmtMoney(cr.breakEven) + " ฿", "จุดคุ้มทุน", true],
      ];
      cells.forEach(([txt, lbl, isNum], idx) => {
        const cell = document.createElement(idx === 0 ? "th" : "td");
        if (idx === 0) cell.scope = "row";
        cell.textContent = txt;
        if (idx > 0) cell.setAttribute("data-label", lbl);
        if (isNum) cell.className = "num";
        tr.appendChild(cell);
      });
      tbody.appendChild(tr);
    });

    latestSummary = [
      "📊 สรุปคำนวณกำไรสินค้า (ThaiAIHub)",
      "• ราคาขายปกติ: " + fmtMoney(basePrice) + " บาท → ราคาขายแพลตฟอร์ม (+30%): " + fmtMoney(price) + " บาท",
      "• ต้นทุน+แพ็ก+ส่ง+แอด: " + fmtMoney(cost + pack + ship + ads) + " บาท",
      "• ค่าธรรมเนียม+Affiliate" + (vatOnFee ? " (+VAT 7%)" : "") + ": " + fmtMoney(r.feeTotal) + " บาท",
      "• กำไรสุทธิ: " + fmtMoney(r.profit) + " บาท (" + r.margin.toFixed(1) + "%)",
      "• ราคาจุดคุ้มทุน: " + fmtMoney(r.breakEven) + " บาท | ROAS ขั้นต่ำ: " + (r.minRoas > 0 ? r.minRoas.toFixed(2) + "x" : "-"),
      "คำนวณฟรีที่: " + location.href,
    ].join("\n");
  }

  form.querySelectorAll('input[name="platform"]').forEach((radio) => {
    radio.addEventListener("change", () => {
      const p = PRESETS[radio.value];
      if (!p) return;
      if (radio.value !== "custom") {
        $("gp-pct").value = String(p.gp);
        $("tx-pct").value = String(p.tx);
        $("prog-pct").value = String(p.prog);
        $("aff-pct").value = String(p.aff);
        $("vat-on-fee").checked = p.vatOnFee;
      }
      render();
    });
  });

  $("sell-price").addEventListener("input", () => {
    if ($("auto-markup-30").checked) {
      $("auto-markup-30").checked = false;
    }
    render();
  });

  form.addEventListener("input", render);
  form.addEventListener("change", render);

  $("copy-summary-btn").addEventListener("click", () => {
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(latestSummary).then(() => {
      const btn = $("copy-summary-btn");
      const orig = btn.textContent;
      btn.textContent = "✓ คัดลอกสรุปแล้ว!";
      setTimeout(() => { btn.textContent = orig; }, 1800);
    });
  });

  $("export-csv-btn").addEventListener("click", () => {
    const header = ["แพลตฟอร์ม", "ราคาขาย(บาท)", "ต้นทุน+แพ็ก+ส่ง+แอด(บาท)", "ค่าธรรมเนียม+VAT7%(บาท)", "กำไรสุทธิ(บาท)", "Margin(%)"];
    const lines = [header.join(",")].concat(
      latestRows.map((row) => [row[0], row[1].toFixed(2), row[2].toFixed(2), row[3].toFixed(2), row[4].toFixed(2), row[5].toFixed(1)].join(","))
    );
    const blob = new Blob(["\uFEFF" + lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "shopee-lazada-tiktok-profit.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  render();
})();
"""

    profit_html = (
        head_with_extra(
            f"เครื่องคำนวณกำไรสุทธิ Shopee / Lazada / TikTok Shop ฟรี | {site_name}",
            "คำนวณกำไรขายของออนไลน์ หักค่าคอม GP ค่าธุรกรรม ค่าส่งฟรี VAT 7% ค่าแอด หาจุดคุ้มทุนและ ROAS ขั้นต่ำฟรี ใช้งานได้ทันทีไม่ต้องสมัครสมาชิก",
            profit_canonical,
            profit_ld,
        )
        + f"""
<body>
  {render_nav(site_config, prefix="../")}
  <main class="container" style="padding-top:20px">
    <p class="no-print"><a href="index.html">← เครื่องมือฟรีทั้งหมด</a> · <a href="../index.html">หน้าแรก</a></p>
    <header style="margin-bottom:14px">
      <div class="badges" style="margin-bottom:8px">
        <span class="tag tag-free">ใช้งานฟรี 100% บนเบราว์เซอร์</span>
        <span class="tag">ไม่เก็บข้อมูลร้านค้า</span>
      </div>
      <h1 style="margin:4px 0 8px">🧮 เครื่องคำนวณกำไรสุทธิ Shopee / Lazada / TikTok Shop</h1>
      <p style="color:var(--muted);margin:0">เช็กก่อนตั้งราคาขาย! คำนวณครบทั้งค่าคอม GP, ค่าธรรมเนียมธุรกรรม, ค่าส่งฟรี/โค้ด, VAT 7% บนค่าธรรมเนียม, ค่าโฆษณา และ ROAS ขั้นต่ำไม่ให้ขายดีแต่เข้าเนื้อ</p>
    </header>

    <section class="tool-workspace" aria-label="เครื่องคำนวณกำไรสินค้า">
      <form id="profit-form" class="panel" onsubmit="return false">
        <h2>1. กรอกราคาและต้นทุนสินค้า</h2>
        <fieldset class="radio-group">
          <legend>เลือกแพลตฟอร์ม (ปรับ % ค่าธรรมเนียมอัตโนมัติ — แก้ตัวเลขเองได้)</legend>
          <label class="radio-opt"><input type="radio" name="platform" value="shopee" checked> Shopee</label>
          <label class="radio-opt"><input type="radio" name="platform" value="lazada"> Lazada</label>
          <label class="radio-opt"><input type="radio" name="platform" value="tiktok"> TikTok Shop</label>
          <label class="radio-opt"><input type="radio" name="platform" value="custom"> กำหนดเอง</label>
        </fieldset>

        <div class="field-grid">
          <div class="field">
            <label for="base-price">ราคาขายปกติ / ขายตรงหน้าร้าน (บาท)</label>
            <input type="text" id="base-price" name="base_price" inputmode="decimal" value="299" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="sell-price">ราคาขายบน Shopee / Lazada / TikTok (บาท)</label>
            <input type="text" id="sell-price" name="sell_price" inputmode="decimal" value="389" enterkeyhint="next">
          </div>
        </div>
        <div style="margin:8px 0 14px">
          <label class="check-opt">
            <input type="checkbox" id="auto-markup-30" checked>
            <strong>บวกเพิ่ม +30% จากราคาขายปกติอัตโนมัติ</strong> (เพื่อรองรับค่า GP + ส่งฟรี + Affiliate + VAT + ค่าแอดใน Shopee / Lazada / TikTok)
          </label>
        </div>

        <div class="field-grid">
          <div class="field">
            <label for="unit-cost">ต้นทุนสินค้าต่อชิ้น (บาท)</label>
            <input type="text" id="unit-cost" name="unit_cost" inputmode="decimal" value="115" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="pack-cost">ค่าแพ็กกิ้ง / กล่อง / บับเบิ้ล (บาท)</label>
            <input type="text" id="pack-cost" name="pack_cost" inputmode="decimal" value="12" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="ship-cost">ค่าส่งที่ร้านออกเอง (บาท)</label>
            <input type="text" id="ship-cost" name="ship_cost" inputmode="decimal" value="0" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="ads-cost">ค่าโฆษณาเฉลี่ยต่อออเดอร์ (บาท)</label>
            <input type="text" id="ads-cost" name="ads_cost" inputmode="decimal" value="25" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="gp-pct">ค่าคอมมิชชันขาย GP (%)</label>
            <input type="text" id="gp-pct" name="gp_pct" inputmode="decimal" value="7.49" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="tx-pct">ค่าธรรมเนียมธุรกรรม/ชำระเงิน (%)</label>
            <input type="text" id="tx-pct" name="tx_pct" inputmode="decimal" value="3.21" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="prog-pct">โปรแกรมส่งฟรี / โค้ดส่วนลด (%)</label>
            <input type="text" id="prog-pct" name="prog_pct" inputmode="decimal" value="6.42" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="aff-pct">ค่าคอมนายหน้า Affiliate / แคมเปญ (%)</label>
            <input type="text" id="aff-pct" name="aff_pct" inputmode="decimal" value="5.00" enterkeyhint="next">
          </div>
          <div class="field">
            <label for="target-margin">กำไรเป้าหมายที่ต้องการ (%)</label>
            <input type="text" id="target-margin" name="target_margin" inputmode="decimal" value="25" enterkeyhint="done">
          </div>
          <div class="field" style="justify-content:flex-end">
            <label class="check-opt">
              <input type="checkbox" id="vat-on-fee" checked>
              บวก VAT 7% บนค่าธรรมเนียมแพลตฟอร์ม
            </label>
          </div>
        </div>
      </form>

      <div class="panel" aria-live="polite" role="status">
        <h2>2. ผลลัพธ์กำไรสุทธิทันที</h2>
        <div id="kpi-hero" class="kpi-hero">
          <div style="font-size:0.86rem;color:var(--muted);font-weight:600">กำไรสุทธิที่เหลือเข้ากระเป๋าจริง</div>
          <div id="res-profit" class="kpi-big">+0.00 บาท / ชิ้น</div>
          <div id="res-margin" style="margin-top:6px;font-weight:600;font-size:0.92rem"></div>
        </div>

        <div class="kpi-grid">
          <div class="kpi-mini">
            <div class="k-lbl">รวมค่าธรรมเนียมแพลตฟอร์ม</div>
            <div id="res-fees" class="k-val">0.00 ฿</div>
          </div>
          <div class="kpi-mini">
            <div class="k-lbl">ราคาขายจุดคุ้มทุน (ไม่ขาดทุน)</div>
            <div id="res-breakeven" class="k-val">0.00 ฿</div>
          </div>
          <div class="kpi-mini">
            <div class="k-lbl">ราคาแนะนำบนแพลตฟอร์ม (+30% จากราคาปกติ)</div>
            <div id="res-suggested" class="k-val">0.00 ฿</div>
          </div>
          <div class="kpi-mini">
            <div class="k-lbl">ROAS ขั้นต่ำ / งบแอดสูงสุดต่อชิ้น</div>
            <div id="res-roas" class="k-val">-</div>
          </div>
        </div>

        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px">
          <button type="button" id="copy-summary-btn" class="btn btn-primary">📋 คัดลอกสรุปส่ง LINE</button>
          <button type="button" id="export-csv-btn" class="btn">⬇️ ส่งออก CSV (Excel)</button>
          <button type="button" class="btn" data-copy-link="{_esc(profit_canonical)}">🔗 แชร์เครื่องมือนี้</button>
        </div>

        <div tabindex="0" role="region" aria-labelledby="cmp-caption" class="table-wrapper">
          <table class="data-table stack-mobile">
            <caption id="cmp-caption">เปรียบเทียบกำไรสินค้านี้บน 3 แพลตฟอร์ม (ใช้อัตราค่าธรรมเนียมมาตรฐานโดยประมาณ)</caption>
            <thead>
              <tr>
                <th>แพลตฟอร์ม</th>
                <th class="num">ค่าธรรมเนียม+VAT7%</th>
                <th class="num">กำไรสุทธิ</th>
                <th class="num">Margin %</th>
                <th class="num">จุดคุ้มทุน</th>
              </tr>
            </thead>
            <tbody id="compare-tbody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="pro-banner" style="margin-top:20px">
      <div>
        <span class="tag tag-free">ไฟล์ Excel แท้ (.xlsx) + สคริปต์พร้อมใช้จริง</span>
        <h2>อยากบันทึกหลายร้อย SKU + บัญชีรายรับ-รายจ่าย + แจ้งเตือนสต็อกอัตโนมัติ?</h2>
        <p>รับชุดไฟล์ <strong>ThaiAIHub Seller &amp; SME Pro Pack ({pro_price} บาท)</strong> ได้ครบทั้งไฟล์ Excel แท้ <code>.xlsx</code> (3 ชีตพร้อมสูตรคำนวณจริง), เทมเพลตใบเสนอราคา <code>.xlsx</code>, โค้ด Google Apps Script แจ้งเตือนกำไร/สต็อกทุกเย็น และ n8n Blueprint — โอนพร้อมเพย์แล้วรับไฟล์ ZIP ทางอีเมลอัตโนมัติ 24 ชม.</p>
        <div class="pro-actions">
          <button type="button" class="btn btn-primary" data-open-payment="ชุดไฟล์ Excel &amp; Automation พร้อมใช้จริง ({pro_price} บาท)">สแกน QR PromptPay รับชุดไฟล์ ({pro_price} บาท)</button>
          <a class="btn" href="quotation-maker.html">ลองใช้ตัวสร้างใบเสนอราคา PDF ฟรี →</a>
        </div>
      </div>
      <div class="stat-card">
        <strong>เหมาะกับธุรกิจที่มีทีม/หลายช่องทาง?</strong>
        <p style="margin:6px 0 10px;color:var(--muted);font-size:0.9rem">รับตั้งค่าระบบอัตโนมัติเชื่อมต่อ Google Sheets + สรุปยอดขาย + แจ้งเตือนเข้า Gmail/Telegram แบบต้นทุนรายเดือน 0 บาท (เริ่มต้น {sme_price} บาท/ระบบ)</p>
        <button type="button" class="btn" data-open-payment="บริการติดตั้งระบบ SME Automation (เริ่มต้น {sme_price} บาท)">ดูรายละเอียดชำระเงิน ({sme_price} บาท)</button>
      </div>
    </section>

    {aff_html}
  </main>
  {render_payment_dialog(site_config, monetization, prefix="../")}
  {render_footer(site_config, monetization, updated_th, prefix="../")}
  <script src="../app.js" defer></script>
  <script>{profit_js}</script>
</body>
</html>
"""
    )
    (app_dir / "profit-calculator.html").write_text(profit_html, encoding="utf-8")

    # 2. tools-app/quotation-maker.html
    quote_canonical = f"{site_url}/tools-app/quotation-maker.html" if site_url else "tools-app/quotation-maker.html"
    urls.append(quote_canonical)
    quote_ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "ตัวสร้างใบเสนอราคาและใบแจ้งหนี้ PDF ภาษาไทยฟรี",
        "applicationCategory": "BusinessApplication",
        "operatingSystem": "Web",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "THB"},
        "url": quote_canonical,
    }
    quote_js = THAI_BAHT_TEXT_JS + r"""
(() => {
  const $ = (id) => document.getElementById(id);
  const STORAGE_KEY = "thaiaihub_seller_profile_v1";
  const itemsWrap = $("items-editor");
  if (!itemsWrap) return;

  let items = [
    { desc: "บริการออกแบบและติดตั้งระบบเว็บไซต์ / Automation", qty: 1, price: 3500 },
    { desc: "คู่มือการใช้งานและอบรมทีมงานออนไลน์", qty: 1, price: 1000 },
  ];

  // Restore saved seller info locally
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
    ["seller-name", "seller-tax", "seller-addr", "doc-note"].forEach((id) => {
      if (saved[id] && $(id)) $(id).value = saved[id];
    });
  } catch (_) {}

  // Default date today
  const dEl = $("doc-date");
  if (dEl && !dEl.value) {
    const now = new Date();
    dEl.value = now.toISOString().slice(0, 10);
  }

  function formatThaiDateInput(iso) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return "-";
    const [y, m, d] = iso.split("-").map(Number);
    const months = ["", "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."];
    return d + " " + (months[m] || m) + " " + (y + 543);
  }

  function renderEditorRows() {
    itemsWrap.replaceChildren();
    items.forEach((it, idx) => {
      const row = document.createElement("div");
      row.className = "item-editor-row";

      const desc = document.createElement("input");
      desc.type = "text";
      desc.value = it.desc;
      desc.placeholder = "รายละเอียดสินค้า/บริการ";
      desc.setAttribute("aria-label", "รายการที่ " + (idx + 1));
      desc.style.minHeight = "44px";
      desc.style.padding = "8px 10px";
      desc.style.borderRadius = "9px";
      desc.style.border = "1.5px solid var(--border)";
      desc.style.background = "var(--bg)";
      desc.style.color = "var(--text)";
      desc.addEventListener("input", () => { items[idx].desc = desc.value; renderPreview(); });

      const qty = document.createElement("input");
      qty.type = "text";
      qty.inputMode = "decimal";
      qty.value = String(it.qty);
      qty.setAttribute("aria-label", "จำนวนรายการที่ " + (idx + 1));
      qty.style.minHeight = "44px";
      qty.style.padding = "8px 10px";
      qty.style.borderRadius = "9px";
      qty.style.border = "1.5px solid var(--border)";
      qty.style.background = "var(--bg)";
      qty.style.color = "var(--text)";
      qty.addEventListener("input", () => { items[idx].qty = parseMoney(qty.value); renderPreview(); });

      const price = document.createElement("input");
      price.type = "text";
      price.inputMode = "decimal";
      price.value = String(it.price);
      price.setAttribute("aria-label", "ราคาต่อหน่วยรายการที่ " + (idx + 1));
      price.style.minHeight = "44px";
      price.style.padding = "8px 10px";
      price.style.borderRadius = "9px";
      price.style.border = "1.5px solid var(--border)";
      price.style.background = "var(--bg)";
      price.style.color = "var(--text)";
      price.addEventListener("input", () => { items[idx].price = parseMoney(price.value); renderPreview(); });

      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn";
      del.textContent = "ลบ";
      del.setAttribute("aria-label", "ลบรายการที่ " + (idx + 1));
      del.addEventListener("click", () => {
        if (items.length > 1) {
          items.splice(idx, 1);
          renderEditorRows();
          renderPreview();
        }
      });

      row.append(desc, qty, price, del);
      itemsWrap.appendChild(row);
    });
  }

  function saveSellerProfile() {
    try {
      const payload = {};
      ["seller-name", "seller-tax", "seller-addr", "doc-note"].forEach((id) => {
        if ($(id)) payload[id] = $(id).value;
      });
      localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
    } catch (_) {}
  }

  function renderPreview() {
    saveSellerProfile();
    const titles = {
      quotation: ["ใบเสนอราคา", "QUOTATION"],
      invoice: ["ใบแจ้งหนี้", "INVOICE"],
      receipt: ["ใบเสร็จรับเงิน", "RECEIPT"],
    };
    const [thTitle, enTitle] = titles[$("doc-type").value] || titles.quotation;
    $("pv-title-th").textContent = thTitle;
    $("pv-title-en").textContent = enTitle;
    $("pv-seller-name").textContent = $("seller-name").value || "ชื่อร้าน / ฟรีแลนซ์ของคุณ";
    $("pv-seller-tax").textContent = $("seller-tax").value ? "เลขประจำตัวผู้เสียภาษี: " + $("seller-tax").value : "";
    $("pv-seller-addr").textContent = $("seller-addr").value || "";
    $("pv-doc-no").textContent = $("doc-no").value || "QT-2026-001";
    $("pv-doc-date").textContent = formatThaiDateInput($("doc-date").value);
    $("pv-client-name").textContent = $("client-name").value || "ชื่อลูกค้า / บริษัทผู้ว่าจ้าง";
    $("pv-client-addr").textContent = $("client-addr").value || "";
    $("pv-note").textContent = $("doc-note").value || "";

    const tbody = $("pv-items-tbody");
    tbody.replaceChildren();
    let subtotal = 0;
    items.forEach((it, idx) => {
      const lineTotal = (it.qty || 0) * (it.price || 0);
      subtotal += lineTotal;
      const tr = document.createElement("tr");
      [
        [String(idx + 1), false],
        [it.desc || "-", false],
        [String(it.qty || 0), true],
        [fmtMoney(it.price || 0), true],
        [fmtMoney(lineTotal), true],
      ].forEach(([txt, isNum]) => {
        const td = document.createElement("td");
        td.textContent = txt;
        if (isNum) td.className = "num";
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });

    const discount = parseMoney($("doc-discount").value);
    const afterDiscount = Math.max(0, subtotal - discount);
    const vatOn = $("doc-vat").checked;
    const vatAmt = vatOn ? Math.round(afterDiscount * 7) / 100 : 0;
    const grandTotal = afterDiscount + vatAmt;
    const whtPct = parseMoney($("doc-wht").value);
    const whtAmt = Math.round(afterDiscount * whtPct) / 100;
    const netPayable = Math.max(0, grandTotal - whtAmt);

    $("pv-subtotal").textContent = fmtMoney(subtotal) + " ฿";
    $("pv-discount-row").style.display = discount > 0 ? "flex" : "none";
    $("pv-discount").textContent = "-" + fmtMoney(discount) + " ฿";
    $("pv-vat-row").style.display = vatOn ? "flex" : "none";
    $("pv-vat").textContent = fmtMoney(vatAmt) + " ฿";
    $("pv-grand").textContent = fmtMoney(grandTotal) + " ฿";
    $("pv-wht-row").style.display = whtAmt > 0 ? "flex" : "none";
    $("pv-wht-label").textContent = "หักภาษี ณ ที่จ่าย (" + whtPct + "%)";
    $("pv-wht").textContent = "-" + fmtMoney(whtAmt) + " ฿";
    $("pv-net").textContent = fmtMoney(netPayable) + " ฿";
    $("pv-baht-text").textContent = "(" + thaiBahtText(netPayable) + ")";
  }

  $("add-item-btn").addEventListener("click", () => {
    items.push({ desc: "", qty: 1, price: 0 });
    renderEditorRows();
    renderPreview();
  });

  $("print-pdf-btn").addEventListener("click", () => window.print());

  let qrObjUrl = "";
  $("own-qr-file").addEventListener("change", (e) => {
    const file = e.target.files && e.target.files[0];
    const img = $("pv-qr-img");
    if (qrObjUrl) URL.revokeObjectURL(qrObjUrl);
    if (!file) {
      img.style.display = "none";
      return;
    }
    qrObjUrl = URL.createObjectURL(file);
    img.src = qrObjUrl;
    img.style.display = "block";
  });

  $("quote-form").addEventListener("input", renderPreview);
  $("quote-form").addEventListener("change", renderPreview);

  renderEditorRows();
  renderPreview();
})();
"""

    quote_html = (
        head_with_extra(
            f"ตัวสร้างใบเสนอราคา / ใบแจ้งหนี้ / ใบเสร็จ PDF ภาษาไทยฟรี | {site_name}",
            "สร้างใบเสนอราคา ใบแจ้งหนี้ และใบเสร็จรับเงิน PDF ภาษาไทยฟรี คำนวณ VAT 7% หัก ณ ที่จ่าย 3% แปลงคำอ่านบาทถ้วนอัตโนมัติ และแนบ QR PromptPay ของคุณเองได้ทันที",
            quote_canonical,
            quote_ld,
        )
        + f"""
<body>
  {render_nav(site_config, prefix="../")}
  <main class="container" style="padding-top:20px">
    <p class="no-print"><a href="index.html">← เครื่องมือฟรีทั้งหมด</a> · <a href="../index.html">หน้าแรก</a></p>
    <header class="no-print" style="margin-bottom:14px">
      <div class="badges" style="margin-bottom:8px">
        <span class="tag tag-free">ใช้งานฟรี 100% · พิมพ์ A4 PDF ได้ทันที</span>
        <span class="tag">ข้อมูลอยู่บนเครื่องคุณ 100% (PDPA Safe)</span>
      </div>
      <h1 style="margin:4px 0 8px">📄 ตัวสร้างใบเสนอราคา / ใบแจ้งหนี้ / ใบเสร็จ PDF ภาษาไทย</h1>
      <p style="color:var(--muted);margin:0">กรอกข้อมูลแล้วกดพิมพ์เป็น PDF ขนาด A4 สวยคมทันที คำนวณ VAT 7%, หัก ณ ที่จ่าย 3%, แปลงคำอ่าน "บาทถ้วน" อัตโนมัติ และแนบรูป QR พร้อมเพย์ร้านคุณเองได้ (ข้อมูลไม่ถูกอัปโหลดขึ้นเซิร์ฟเวอร์)</p>
    </header>

    <section class="tool-workspace" aria-label="เครื่องมือสร้างใบเสนอราคาและใบแจ้งหนี้">
      <form id="quote-form" class="panel no-print" onsubmit="return false">
        <h2>1. ข้อมูลเอกสาร &amp; รายการสินค้า</h2>
        <div class="field-grid">
          <div class="field">
            <label for="doc-type">ประเภทเอกสาร</label>
            <select id="doc-type" name="doc_type">
              <option value="quotation">ใบเสนอราคา (Quotation)</option>
              <option value="invoice">ใบแจ้งหนี้ (Invoice)</option>
              <option value="receipt">ใบเสร็จรับเงิน (Receipt)</option>
            </select>
          </div>
          <div class="field">
            <label for="doc-no">เลขที่เอกสาร</label>
            <input type="text" id="doc-no" value="QT-2026-001" autocorrect="off" spellcheck="false">
          </div>
          <div class="field">
            <label for="doc-date">วันที่เอกสาร</label>
            <input type="date" id="doc-date">
          </div>
          <div class="field">
            <label for="seller-tax">เลขประจำตัวผู้เสียภาษีผู้ขาย (ถ้ามี)</label>
            <input type="text" id="seller-tax" inputmode="numeric" placeholder="0-0000-00000-00-0">
          </div>
        </div>

        <div class="field" style="margin-top:12px">
          <label for="seller-name">ชื่อร้าน / บริษัท / ชื่อฟรีแลนซ์ (ระบบจำไว้ให้ครั้งถัดไปอัตโนมัติ)</label>
          <input type="text" id="seller-name" value="ร้านค้า / ฟรีแลนซ์ของคุณ" autocomplete="organization">
        </div>
        <div class="field" style="margin-top:10px">
          <label for="seller-addr">ที่อยู่ / เบอร์โทร / อีเมลผู้ขาย</label>
          <textarea id="seller-addr" placeholder="ระบุที่อยู่ เบอร์โทร หรือ LINE OA ของคุณ"></textarea>
        </div>
        <div class="field" style="margin-top:10px">
          <label for="client-name">ชื่อลูกค้า / บริษัทผู้ว่าจ้าง</label>
          <input type="text" id="client-name" placeholder="บริษัท ตัวอย่าง จำกัด">
        </div>
        <div class="field" style="margin-top:10px">
          <label for="client-addr">ที่อยู่ลูกค้า / เลขผู้เสียภาษีลูกค้า</label>
          <textarea id="client-addr" placeholder="ที่อยู่ลูกค้า (ถ้ามี)"></textarea>
        </div>

        <h3 style="margin:16px 0 8px;font-size:1rem">รายการสินค้า / บริการ (ชื่อรายการ | จำนวน | ราคาต่อหน่วย)</h3>
        <div id="items-editor"></div>
        <button type="button" id="add-item-btn" class="btn" style="margin-top:4px">+ เพิ่มรายการ</button>

        <div class="field-grid" style="margin-top:14px">
          <div class="field">
            <label for="doc-discount">ส่วนลด (บาท)</label>
            <input type="text" id="doc-discount" inputmode="decimal" value="0">
          </div>
          <div class="field">
            <label for="doc-wht">หักภาษี ณ ที่จ่าย (%)</label>
            <select id="doc-wht">
              <option value="0">ไม่หัก ณ ที่จ่าย (0%)</option>
              <option value="1">1% (ค่าขนส่ง)</option>
              <option value="3" selected>3% (ค่าบริการ/ฟรีแลนซ์)</option>
              <option value="5">5% (ค่าเช่า/นักแสดง)</option>
            </select>
          </div>
        </div>
        <div style="margin-top:10px">
          <label class="check-opt"><input type="checkbox" id="doc-vat"> คิดภาษีมูลค่าเพิ่ม VAT 7%</label>
        </div>

        <div class="field" style="margin-top:10px">
          <label for="doc-note">หมายเหตุ / เลขบัญชีรับโอน</label>
          <textarea id="doc-note">ยืนราคา 15 วัน • ชำระเงินผ่านการโอนเข้าบัญชีหรือสแกน Thai QR PromptPay ด้านล่าง</textarea>
        </div>

        <div class="field" style="margin-top:10px">
          <label for="own-qr-file">แนบรูป QR PromptPay ของร้านคุณ (ไม่บังคับ — อยู่เฉพาะในเครื่องคุณ)</label>
          <input type="file" id="own-qr-file" accept="image/*">
        </div>

        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:16px">
          <button type="button" id="print-pdf-btn" class="btn btn-primary" style="flex:1">🖨️ พิมพ์ / บันทึกเป็น PDF (A4)</button>
          <button type="button" class="btn" data-open-payment="ชุดไฟล์ Excel ใบเสนอราคา + บัญชีร้านค้า ({pro_price} บาท)">รับไฟล์ Excel .xlsx ({pro_price}฿)</button>
        </div>
      </form>

      <article class="doc-sheet" aria-label="ตัวอย่างเอกสารสำหรับพิมพ์ A4">
        <div class="doc-head">
          <div>
            <strong id="pv-seller-name" style="font-size:1.15rem;display:block"></strong>
            <div id="pv-seller-tax" style="font-size:0.84rem;color:#475569;margin-top:2px"></div>
            <div id="pv-seller-addr" style="font-size:0.84rem;color:#475569;white-space:pre-line;margin-top:2px"></div>
          </div>
          <div>
            <h2 id="pv-title-th" class="doc-title">ใบเสนอราคา</h2>
            <div id="pv-title-en" style="text-align:right;font-size:0.82rem;letter-spacing:0.08em;color:#64748b;font-weight:700">QUOTATION</div>
            <div style="text-align:right;font-size:0.84rem;margin-top:6px">
              เลขที่: <strong id="pv-doc-no"></strong><br>
              วันที่: <strong id="pv-doc-date"></strong>
            </div>
          </div>
        </div>

        <div style="margin-bottom:12px">
          <div style="font-size:0.82rem;color:#64748b;font-weight:700">ลูกค้า / ผู้ว่าจ้าง:</div>
          <strong id="pv-client-name" style="display:block"></strong>
          <div id="pv-client-addr" style="font-size:0.85rem;color:#475569;white-space:pre-line"></div>
        </div>

        <table class="doc-items-table">
          <thead>
            <tr>
              <th style="width:44px">#</th>
              <th>รายการสินค้า / บริการ</th>
              <th class="num" style="width:72px">จำนวน</th>
              <th class="num" style="width:110px">ราคา/หน่วย</th>
              <th class="num" style="width:116px">รวมเงิน</th>
            </tr>
          </thead>
          <tbody id="pv-items-tbody"></tbody>
        </table>

        <div class="doc-summary">
          <div>
            <div id="pv-baht-text" class="baht-text-box">(ศูนย์บาทถ้วน)</div>
            <div id="pv-note" style="font-size:0.84rem;color:#475569;white-space:pre-line"></div>
            <img id="pv-qr-img" class="doc-qr-preview" alt="QR รับชำระเงินของผู้ขาย" style="display:none">
          </div>
          <div style="font-size:0.9rem">
            <div style="display:flex;justify-content:space-between;padding:4px 0"><span>รวมเป็นเงิน</span><strong id="pv-subtotal">0.00 ฿</strong></div>
            <div id="pv-discount-row" style="display:none;justify-content:space-between;padding:4px 0;color:#b91c1c"><span>ส่วนลด</span><strong id="pv-discount">-0.00 ฿</strong></div>
            <div id="pv-vat-row" style="display:none;justify-content:space-between;padding:4px 0"><span>ภาษีมูลค่าเพิ่ม VAT 7%</span><strong id="pv-vat">0.00 ฿</strong></div>
            <div style="display:flex;justify-content:space-between;padding:6px 0;border-top:1px solid #cbd5e1;font-weight:700"><span>ยอดรวมทั้งสิ้น</span><span id="pv-grand">0.00 ฿</span></div>
            <div id="pv-wht-row" style="display:none;justify-content:space-between;padding:4px 0;color:#92400e"><span id="pv-wht-label">หักภาษี ณ ที่จ่าย</span><strong id="pv-wht">-0.00 ฿</strong></div>
            <div style="display:flex;justify-content:space-between;padding:8px 10px;margin-top:6px;background:#0f766e;color:#ffffff;border-radius:8px;font-weight:800;font-size:1rem">
              <span>ยอดโอนชำระสุทธิ</span><span id="pv-net">0.00 ฿</span>
            </div>
          </div>
        </div>
      </article>
    </section>

    <div class="no-print">{aff_html}</div>
  </main>
  {render_payment_dialog(site_config, monetization, prefix="../")}
  {render_footer(site_config, monetization, updated_th, prefix="../")}
  <script src="../app.js" defer></script>
  <script>{quote_js}</script>
</body>
</html>
"""
    )
    (app_dir / "quotation-maker.html").write_text(quote_html, encoding="utf-8")

    # 3. tools-app/tax-baht-text.html
    tax_canonical = f"{site_url}/tools-app/tax-baht-text.html" if site_url else "tools-app/tax-baht-text.html"
    urls.append(tax_canonical)
    tax_ld = {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": "เครื่องคำนวณ VAT 7% หัก ณ ที่จ่าย 3% และแปลงตัวเลขเป็นบาทถ้วน",
        "applicationCategory": "FinanceApplication",
        "operatingSystem": "Web",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "THB"},
        "url": tax_canonical,
    }
    tax_js = THAI_BAHT_TEXT_JS + r"""
(() => {
  const $ = (id) => document.getElementById(id);
  const form = $("tax-form");
  if (!form) return;

  function render() {
    const raw = parseMoney($("tax-amount").value);
    const mode = (form.querySelector('input[name="vat_mode"]:checked') || {}).value || "exclude";
    const whtPct = parseMoney($("wht-rate").value);

    let beforeVat = raw;
    let vatAmt = 0;
    let totalWithVat = raw;

    if (mode === "exclude") {
      beforeVat = raw;
      vatAmt = Math.round(raw * 7) / 100;
      totalWithVat = beforeVat + vatAmt;
    } else if (mode === "include") {
      totalWithVat = raw;
      beforeVat = Math.round((raw / 1.07) * 100) / 100;
      vatAmt = Math.round((totalWithVat - beforeVat) * 100) / 100;
    }

    const whtAmt = Math.round(beforeVat * whtPct) / 100;
    const netTransfer = Math.max(0, totalWithVat - whtAmt);
    const bahtStr = thaiBahtText(netTransfer);

    $("t-net").textContent = fmtMoney(netTransfer) + " บาท";
    $("t-baht-text").textContent = bahtStr;
    $("t-before-vat").textContent = fmtMoney(beforeVat) + " ฿";
    $("t-vat").textContent = fmtMoney(vatAmt) + " ฿";
    $("t-gross").textContent = fmtMoney(totalWithVat) + " ฿";
    $("t-wht").textContent = "-" + fmtMoney(whtAmt) + " ฿ (" + whtPct + "%)";
  }

  form.addEventListener("input", render);
  form.addEventListener("change", render);

  $("copy-baht-btn").addEventListener("click", () => {
    const txt = $("t-baht-text").textContent || "";
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(txt).then(() => {
      const btn = $("copy-baht-btn");
      const orig = btn.textContent;
      btn.textContent = "✓ คัดลอกคำอ่านแล้ว!";
      setTimeout(() => { btn.textContent = orig; }, 1600);
    });
  });

  render();
})();
"""

    tax_html = (
        head_with_extra(
            f"คำนวณ VAT 7% / หัก ณ ที่จ่าย 3% + แปลงตัวเลขเป็นบาทถ้วน | {site_name}",
            "เครื่องคิดเลขภาษีสำหรับฟรีแลนซ์และบัญชีไทย ถอด VAT 7% ใน/นอก คำนวณภาษีหัก ณ ที่จ่าย 1%-5% หายอดโอนสุทธิ พร้อมแปลงคำอ่านภาษาไทย (บาทถ้วน) ฟรี",
            tax_canonical,
            tax_ld,
        )
        + f"""
<body>
  {render_nav(site_config, prefix="../")}
  <main class="container" style="padding-top:20px">
    <p><a href="index.html">← เครื่องมือฟรีทั้งหมด</a> · <a href="../index.html">หน้าแรก</a></p>
    <header style="margin-bottom:14px">
      <div class="badges" style="margin-bottom:8px">
        <span class="tag tag-free">ใช้งานฟรี 100% · ไม่ต้องสมัครสมาชิก</span>
        <span class="tag">อัปเดตล่าสุด {_esc(updated_th)}</span>
      </div>
      <h1 style="margin:4px 0 8px">🧾 คำนวณ VAT 7% / หัก ณ ที่จ่าย 3% &amp; แปลงบาทถ้วน</h1>
      <p style="color:var(--muted);margin:0">คำนวณยอดโอนจริงสำหรับใบเสนอราคา ใบแจ้งหนี้ และใบหัก ณ ที่จ่าย พร้อมแปลงตัวเลขเป็นคำอ่านภาษาไทยถูกต้องตามหลักเกณฑ์</p>
    </header>

    <section class="tool-workspace" aria-label="เครื่องคำนวณภาษีและคำอ่านบาทถ้วน">
      <form id="tax-form" class="panel" onsubmit="return false">
        <h2>1. กรอกยอดเงินและเงื่อนไขภาษี</h2>
        <div class="field" style="margin-bottom:14px">
          <label for="tax-amount">จำนวนเงิน (บาท)</label>
          <input type="text" id="tax-amount" inputmode="decimal" value="10000" enterkeyhint="done">
        </div>

        <fieldset class="radio-group">
          <legend>รูปแบบภาษีมูลค่าเพิ่ม (VAT 7%)</legend>
          <label class="radio-opt"><input type="radio" name="vat_mode" value="exclude" checked> ราคายังไม่รวม VAT (บวกเพิ่ม 7%)</label>
          <label class="radio-opt"><input type="radio" name="vat_mode" value="include"> ราคารวม VAT 7% แล้ว (ถอด VAT)</label>
          <label class="radio-opt"><input type="radio" name="vat_mode" value="none"> ไม่คิด VAT (บุคคลธรรมดา/ไม่จด VAT)</label>
        </fieldset>

        <div class="field">
          <label for="wht-rate">ภาษีหัก ณ ที่จ่าย (คำนวณจากยอดก่อน VAT)</label>
          <select id="wht-rate">
            <option value="0">ไม่หัก ณ ที่จ่าย (0%)</option>
            <option value="1">1% (ค่าขนส่ง)</option>
            <option value="2">2% (ค่าโฆษณา)</option>
            <option value="3" selected>3% (ค่าบริการ / จ้างทำของ / ฟรีแลนซ์)</option>
            <option value="5">5% (ค่าเช่า / รางวัล / นักแสดง)</option>
          </select>
        </div>
      </form>

      <div class="panel" aria-live="polite" role="status">
        <h2>2. ยอดโอนสุทธิและคำอ่านภาษาไทย</h2>
        <div class="kpi-hero">
          <div style="font-size:0.86rem;color:var(--muted);font-weight:600">ยอดเงินที่ต้องโอนชำระสุทธิ</div>
          <div id="t-net" class="kpi-big">0.00 บาท</div>
          <div id="t-baht-text" style="margin-top:8px;font-weight:700;font-size:1rem">ศูนย์บาทถ้วน</div>
        </div>

        <div class="kpi-grid">
          <div class="kpi-mini">
            <div class="k-lbl">ยอดก่อน VAT (ฐานคำนวณภาษี)</div>
            <div id="t-before-vat" class="k-val">0.00 ฿</div>
          </div>
          <div class="kpi-mini">
            <div class="k-lbl">ภาษีมูลค่าเพิ่ม (VAT 7%)</div>
            <div id="t-vat" class="k-val">0.00 ฿</div>
          </div>
          <div class="kpi-mini">
            <div class="k-lbl">ยอดรวม VAT (ยอดหน้าบิล)</div>
            <div id="t-gross" class="k-val">0.00 ฿</div>
          </div>
          <div class="kpi-mini">
            <div class="k-lbl">ภาษีหัก ณ ที่จ่าย</div>
            <div id="t-wht" class="k-val">-0.00 ฿</div>
          </div>
        </div>

        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" id="copy-baht-btn" class="btn btn-primary">📋 คัดลอกคำอ่าน "บาทถ้วน"</button>
          <a class="btn" href="quotation-maker.html">สร้างใบเสนอราคา PDF ต่อเลย →</a>
        </div>
      </div>
    </section>
  </main>
  {render_payment_dialog(site_config, monetization, prefix="../")}
  {render_footer(site_config, monetization, updated_th, prefix="../")}
  <script src="../app.js" defer></script>
  <script>{tax_js}</script>
</body>
</html>
"""
    )
    (app_dir / "tax-baht-text.html").write_text(tax_html, encoding="utf-8")

    # 4. tools-app/index.html (Hub of all Free Interactive Thai Business Tools)
    hub_canonical = f"{site_url}/tools-app/index.html" if site_url else "tools-app/index.html"
    urls.append(hub_canonical)
    cards_html = "".join(
        f"""<article class="card">
  <div class="card-top">
    <h2 class="card-title"><a href="{_esc(m['slug'])}.html">{m['icon']} {_esc(m['short_title_th'])}</a></h2>
    <span class="score-badge">ฟรี 100%</span>
  </div>
  <div class="badges"><span class="tag tag-free">{_esc(m['badge_th'])}</span><span class="tag">ใช้งานทันทีไม่ต้องล็อกอิน</span></div>
  <p class="card-desc">{_esc(m['description_th'])}</p>
  <div class="card-actions">
    <a class="btn btn-primary" href="{_esc(m['slug'])}.html">เปิดใช้งานฟรี →</a>
  </div>
</article>"""
        for m in WEB_TOOLS_META
    )

    hub_html = (
        head_with_extra(
            f"รวมเครื่องมือคำนวณและสร้างเอกสารฟรีสำหรับแม่ค้าออนไลน์ & ฟรีแลนซ์ไทย | {site_name}",
            "ใช้งานฟรีทันทีไม่ต้องสมัครสมาชิก: คำนวณกำไร Shopee/Lazada/TikTok Shop, สร้างใบเสนอราคา PDF ภาษาไทย, และคำนวณ VAT 7% / หัก ณ ที่จ่าย 3%",
            hub_canonical,
        )
        + f"""
<body>
  {render_nav(site_config, prefix="../")}
  <main class="container" style="padding-top:24px">
    <p><a href="../index.html">← กลับหน้าแรก ThaiAIHub</a></p>
    <h1>🧰 เครื่องมือฟรีสำหรับแม่ค้าออนไลน์ &amp; ฟรีแลนซ์ไทย</h1>
    <p style="color:var(--muted);max-width:740px">เครื่องมือทุกตัวทำงานบนเบราว์เซอร์ของคุณ 100% ฟรี ไม่มีลายน้ำ ไม่บังคับสมัครสมาชิก และไม่ส่งข้อมูลธุรกิจของคุณขึ้นเซิร์ฟเวอร์</p>
    <div class="tool-grid" style="margin-top:18px">
      {cards_html}
    </div>

    <section class="pro-banner" style="margin-top:28px">
      <div>
        <span class="tag tag-free">ชุดไฟล์ระบบพร้อมใช้งานจริง ({pro_price} บาท)</span>
        <h2>ต้องการไฟล์ Excel แท้ (.xlsx) + โค้ดแจ้งเตือนสต็อก/ยอดขายอัตโนมัติ?</h2>
        <p>ครบชุดทั้งไฟล์ Excel คำนวณกำไร-รายรับรายจ่าย 3 ชีต, ใบเสนอราคา <code>.xlsx</code>, Google Apps Script แจ้งเตือน Gmail/Telegram ฟรี และ n8n Blueprint โอนพร้อมเพย์รับไฟล์ ZIP อัตโนมัติ 24 ชม.</p>
        <button type="button" class="btn btn-primary" data-open-payment="ชุดไฟล์ Excel &amp; Automation พร้อมใช้จริง ({pro_price} บาท)">สแกน QR PromptPay รับชุด Pro Pack ({pro_price} บาท)</button>
      </div>
      <div class="stat-card">
        <strong>ได้ไฟล์อะไรบ้างใน ZIP?</strong>
        <ul style="margin:8px 0 0;padding-left:18px;font-size:0.9rem;color:var(--muted)">
          <li><code>01-Shopee-Lazada-TikTok-Profit-Calculator.xlsx</code></li>
          <li><code>02-Thai-Quotation-Invoice-Template.xlsx</code></li>
          <li><code>03-Google-Sheets-Auto-Alert-AppsScript.gs</code></li>
          <li><code>04-n8n-Daily-SME-Summary-Blueprint.json</code></li>
          <li>ฐานข้อมูล AI 28+ รายการ + คู่มือ &amp; 25 Prompt ธุรกิจไทย</li>
        </ul>
      </div>
    </section>

    {aff_html}
  </main>
  {render_payment_dialog(site_config, monetization, prefix="../")}
  {render_footer(site_config, monetization, updated_th, prefix="../")}
  <script src="../app.js" defer></script>
</body>
</html>
"""
    )
    (app_dir / "index.html").write_text(hub_html, encoding="utf-8")
    return urls
