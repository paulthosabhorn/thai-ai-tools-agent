from __future__ import annotations

import html
import json
import shutil
from pathlib import Path
from typing import Any

from agent.ethics import check_tool_record_policy, check_url_policy, verify_payment_lock
from agent.exporter import PRICING_LABELS, THAI_BUSINESS_PROMPTS
from agent.utils import EXPORTS_DIR, ROOT_DIR, SITE_DIR, format_thai_date, is_safe_public_url, iso_now_bkk
from agent.web_tools import WEB_TOOLS_META, render_web_tools

STYLE_CSS = """
:root {
  color-scheme: light dark;
  --bg: #f8fafc;
  --surface: #ffffff;
  --surface-alt: #f1f5f9;
  --text: #0f172a;
  --muted: #475569;
  --border: #e2e8f0;
  --accent: #0f766e;
  --accent-hover: #115e59;
  --accent-soft: #f0fdfa;
  --accent-border: #99f6e4;
  --warn-bg: #fffbeb;
  --warn-text: #92400e;
  --warn-border: #fde68a;
  --shadow: 0 1px 2px rgba(15, 23, 42, 0.05), 0 8px 24px rgba(15, 23, 42, 0.05);
  --radius: 14px;
}

@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0b1120;
    --surface: #111827;
    --surface-alt: #1e293b;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --border: #1f2937;
    --accent: #2dd4bf;
    --accent-hover: #14b8a6;
    --accent-soft: rgba(45, 212, 191, 0.1);
    --accent-border: rgba(45, 212, 191, 0.3);
    --warn-bg: rgba(245, 158, 11, 0.12);
    --warn-text: #fcd34d;
    --warn-border: rgba(245, 158, 11, 0.3);
    --shadow: 0 2px 16px rgba(0, 0, 0, 0.35);
  }
}

:root[data-theme="dark"] {
  --bg: #0b1120;
  --surface: #111827;
  --surface-alt: #1e293b;
  --text: #f1f5f9;
  --muted: #94a3b8;
  --border: #1f2937;
  --accent: #2dd4bf;
  --accent-hover: #14b8a6;
  --accent-soft: rgba(45, 212, 191, 0.1);
  --accent-border: rgba(45, 212, 191, 0.3);
  --warn-bg: rgba(245, 158, 11, 0.12);
  --warn-text: #fcd34d;
  --warn-border: rgba(245, 158, 11, 0.3);
  --shadow: 0 2px 16px rgba(0, 0, 0, 0.35);
}

*, *::before, *::after { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: "IBM Plex Sans Thai", -apple-system, BlinkMacSystemFont, "Sukhumvit Set", "Thonburi", sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.65;
  -webkit-font-smoothing: antialiased;
}

a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; border-radius: 6px; }

.container { width: min(1140px, 100% - 32px); margin-inline: auto; }

.topbar {
  position: sticky; top: 0; z-index: 20;
  background: color-mix(in srgb, var(--surface) 88%, transparent);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
}
.topbar-inner {
  display: flex; align-items: center; justify-content: space-between;
  gap: 12px; min-height: 64px;
}
.brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 1.15rem; color: var(--text); }
.brand-dot {
  width: 32px; height: 32px; border-radius: 9px;
  background: linear-gradient(135deg, #0f766e, #14b8a6);
  color: #fff; display: grid; place-items: center; font-size: 0.95rem;
}
.nav-links { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.nav-links a, .btn-ghost {
  color: var(--muted); font-size: 0.92rem; font-weight: 500;
  padding: 8px 12px; border-radius: 10px; border: 1px solid transparent;
  background: transparent; cursor: pointer; font-family: inherit; min-height: 40px;
  display: inline-flex; align-items: center; gap: 6px;
}
.nav-links a:hover, .btn-ghost:hover { background: var(--surface-alt); color: var(--text); text-decoration: none; }

.hero { padding: 40px 0 24px; }
.status-pill {
  display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap;
  background: var(--accent-soft); border: 1px solid var(--accent-border); color: var(--accent);
  padding: 6px 14px; border-radius: 999px; font-size: 0.85rem; font-weight: 600;
}
.hero h1 { font-size: clamp(1.75rem, 4vw, 2.55rem); line-height: 1.25; margin: 14px 0 10px; letter-spacing: -0.015em; }
.hero p.lead { color: var(--muted); font-size: 1.05rem; max-width: 720px; margin: 0 0 20px; }

.stats-row {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px; margin-top: 16px;
}
.stat-card {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow);
}
.stat-card .num { font-size: 1.45rem; font-weight: 700; color: var(--accent); line-height: 1.2; }
.stat-card .lbl { font-size: 0.85rem; color: var(--muted); margin-top: 2px; }

.controls {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 16px; margin: 20px 0;
  box-shadow: var(--shadow); display: grid; gap: 14px;
}
.search-row { display: grid; grid-template-columns: 1fr auto auto; gap: 10px; }
@media (max-width: 720px) { .search-row { grid-template-columns: 1fr; } }

input[type="search"], select {
  width: 100%; min-height: 44px; padding: 10px 14px;
  border-radius: 10px; border: 1px solid var(--border);
  background: var(--bg); color: var(--text); font-family: inherit; font-size: 0.95rem;
}
.cat-pills { display: flex; flex-wrap: wrap; gap: 8px; }
.pill {
  min-height: 38px; padding: 6px 14px; border-radius: 999px;
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--text);
  cursor: pointer; font-family: inherit; font-size: 0.88rem; font-weight: 500;
  transition: background 0.15s, border-color 0.15s;
}
.pill[aria-pressed="true"] {
  background: var(--accent); color: #ffffff; border-color: var(--accent);
}
:root[data-theme="dark"] .pill[aria-pressed="true"] { color: #042f2e; font-weight: 700; }

.results-meta { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin: 12px 0; color: var(--muted); font-size: 0.9rem; }

.tool-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
  gap: 16px;
}
.card {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 18px;
  display: flex; flex-direction: column; gap: 10px;
  box-shadow: var(--shadow);
  content-visibility: auto; contain-intrinsic-size: 290px;
  transition: transform 0.15s ease, border-color 0.15s ease;
}
.card:hover { transform: translateY(-2px); border-color: var(--accent-border); }
.card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.card-title { margin: 0; font-size: 1.12rem; line-height: 1.3; }
.card-title a { color: var(--text); }
.score-badge {
  flex-shrink: 0; font-size: 0.82rem; font-weight: 700;
  background: var(--accent-soft); color: var(--accent); border: 1px solid var(--accent-border);
  padding: 3px 9px; border-radius: 999px;
}
.badges { display: flex; flex-wrap: wrap; gap: 6px; }
.tag {
  font-size: 0.78rem; padding: 3px 9px; border-radius: 999px;
  background: var(--surface-alt); color: var(--muted); border: 1px solid var(--border);
}
.tag-free { background: var(--accent-soft); color: var(--accent); border-color: var(--accent-border); font-weight: 600; }
.tag-aff { background: var(--warn-bg); color: var(--warn-text); border-color: var(--warn-border); font-weight: 600; }
.card-desc { margin: 0; font-size: 0.93rem; color: var(--muted); flex-grow: 1; }
.card-best { font-size: 0.84rem; color: var(--text); background: var(--surface-alt); padding: 8px 10px; border-radius: 9px; }
.card-actions { display: flex; gap: 8px; margin-top: 4px; }

.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-height: 42px; padding: 8px 14px; border-radius: 10px;
  font-family: inherit; font-size: 0.9rem; font-weight: 600; cursor: pointer;
  border: 1px solid var(--border); background: var(--surface-alt); color: var(--text);
  text-decoration: none;
}
.btn:hover { text-decoration: none; filter: brightness(0.97); }
.btn-primary { background: var(--accent); color: #ffffff; border-color: var(--accent); }
:root[data-theme="dark"] .btn-primary { color: #042f2e; }
.btn-primary:hover { background: var(--accent-hover); }
.card-actions .btn { flex: 1; }

.pro-banner {
  margin: 40px 0 28px;
  background: linear-gradient(135deg, var(--accent-soft), var(--surface));
  border: 1px solid var(--accent-border);
  border-radius: 18px; padding: 26px;
  display: grid; grid-template-columns: 1.5fr 1fr; gap: 20px; align-items: center;
  box-shadow: var(--shadow);
}
@media (max-width: 780px) { .pro-banner { grid-template-columns: 1fr; } }
.pro-banner h2 { margin: 0 0 8px; font-size: 1.45rem; }
.pro-banner p { margin: 0 0 12px; color: var(--muted); }
.pro-actions { display: flex; flex-wrap: wrap; gap: 10px; }

.disclosure-box {
  background: var(--warn-bg); border: 1px solid var(--warn-border); color: var(--warn-text);
  border-radius: 12px; padding: 12px 16px; font-size: 0.88rem; margin: 20px 0;
}

.detail-wrap {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: 18px; padding: 28px; margin: 24px 0; box-shadow: var(--shadow);
}
.pros-cons { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin: 18px 0; }
@media (max-width: 680px) { .pros-cons { grid-template-columns: 1fr; } }
.box-pros, .box-cons {
  border-radius: 12px; padding: 16px; border: 1px solid var(--border); background: var(--surface-alt);
}
.box-pros h3 { margin: 0 0 8px; color: var(--accent); font-size: 1rem; }
.box-cons h3 { margin: 0 0 8px; color: var(--warn-text); font-size: 1rem; }
.box-pros ul, .box-cons ul { margin: 0; padding-left: 20px; }

dialog {
  width: min(680px, calc(100% - 24px));
  max-height: 88vh; overflow-y: auto;
  border: 1px solid var(--border); border-radius: 18px;
  background: var(--surface); color: var(--text);
  padding: 24px; box-shadow: 0 24px 64px rgba(0, 0, 0, 0.35);
}
dialog::backdrop { background: rgba(15, 23, 42, 0.6); backdrop-filter: blur(4px); }
.dialog-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
.dialog-head h2 { margin: 0; font-size: 1.35rem; }

footer {
  border-top: 1px solid var(--border); margin-top: 48px; padding: 28px 0 44px;
  color: var(--muted); font-size: 0.88rem;
}
.footer-grid { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 16px; }
.qr-frame {
  background: #ffffff;
  padding: 12px;
  border-radius: 14px;
  border: 1px solid #cbd5e1;
  display: flex;
  justify-content: center;
  margin: 14px auto;
  max-width: 300px;
}
.qr-frame img {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 8px;
}
.policy-pill {
  display: inline-flex; align-items: center; gap: 6px;
  background: var(--warn-bg); color: var(--warn-text); border: 1px solid var(--warn-border);
  padding: 4px 11px; border-radius: 999px; font-size: 0.8rem; font-weight: 600;
}
.empty-state {
  grid-column: 1 / -1; text-align: center; padding: 40px 20px;
  background: var(--surface); border: 1px dashed var(--border); border-radius: var(--radius); color: var(--muted);
}
"""

APP_JS = r"""
(() => {
  const root = document.documentElement;
  const savedTheme = localStorage.getItem("thaiaihub-theme");
  if (savedTheme === "light" || savedTheme === "dark") {
    root.setAttribute("data-theme", savedTheme);
  }
  const themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const isDark =
        root.getAttribute("data-theme") === "dark" ||
        (!root.getAttribute("data-theme") && window.matchMedia("(prefers-color-scheme: dark)").matches);
      const next = isDark ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("thaiaihub-theme", next);
    });
  }

  document.querySelectorAll("[data-copy-link]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const targetUrl = btn.getAttribute("data-copy-link") || window.location.href;
      const orig = btn.textContent;
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(targetUrl);
          btn.textContent = "✓ คัดลอกแล้ว";
          setTimeout(() => { btn.textContent = orig; }, 2200);
        }
      } catch (_) {}
    });
  });

  const dataEl = document.getElementById("tools-data");
  const grid = document.getElementById("tool-grid");
  const payDialog = document.getElementById("payment-dialog");
  const payClose = document.getElementById("payment-close");
  const payItemLabel = document.getElementById("payment-item-label");
  document.querySelectorAll("[data-open-payment]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!payDialog) return;
      if (payItemLabel) {
        payItemLabel.textContent = btn.getAttribute("data-open-payment") || "ชุดคู่มือ ThaiAIHub Pro Pack (89 บาท)";
      }
      payDialog.showModal();
    });
  });
  if (payDialog && payClose) {
    payClose.addEventListener("click", () => payDialog.close());
    payDialog.addEventListener("click", (e) => {
      if (e.target === payDialog) payDialog.close();
    });
  }

  if (!dataEl || !grid) return;

  const payload = JSON.parse(dataEl.textContent || "{}");
  const tools = payload.tools || [];
  const categories = payload.categories || {};
  const pricingLabels = payload.pricingLabels || {};

  const searchInput = document.getElementById("search-input");
  const pricingSelect = document.getElementById("pricing-filter");
  const sortSelect = document.getElementById("sort-select");
  const countLabel = document.getElementById("results-count");
  const catButtons = Array.from(document.querySelectorAll("[data-cat]"));
  const dialog = document.getElementById("tool-dialog");
  const dialogBody = document.getElementById("dialog-body");
  const dialogTitle = document.getElementById("dialog-title");
  const dialogClose = document.getElementById("dialog-close");

  let activeCat = "all";

  function safeUrl(u) {
    if (typeof u !== "string") return "#";
    const trimmed = u.trim();
    return /^https?:\/\//i.test(trimmed) ? trimmed : "#";
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function openDetail(tool) {
    if (!dialog || !dialogBody || !dialogTitle) return;
    dialogTitle.textContent = tool.name || "";
    dialogBody.replaceChildren();

    const badges = el("div", "badges");
    badges.appendChild(el("span", "tag", categories[tool.category] || tool.category));
    badges.appendChild(
      el(
        "span",
        tool.pricing_tier === "free" || tool.pricing_tier === "opensource" ? "tag tag-free" : "tag",
        pricingLabels[tool.pricing_tier] || tool.pricing_tier
      )
    );
    badges.appendChild(el("span", "tag", "ความคุ้มค่า " + tool.value_score + "/10"));
    if (tool.has_affiliate) {
      badges.appendChild(el("span", "tag tag-aff", "มีลิงก์แนะนำ (Affiliate)"));
    }
    dialogBody.appendChild(badges);

    const summary = el("p", "", tool.summary_th || tool.tagline_th || "");
    summary.style.marginTop = "12px";
    dialogBody.appendChild(summary);

    const pricingP = el("p", "card-best", "เงื่อนไขราคา: " + (tool.pricing_note_th || "ตรวจสอบที่เว็บทางการ"));
    dialogBody.appendChild(pricingP);

    const gridBox = el("div", "pros-cons");
    const prosBox = el("div", "box-pros");
    prosBox.appendChild(el("h3", "", "จุดเด่น"));
    const prosUl = document.createElement("ul");
    (tool.pros_th || []).forEach((p) => prosUl.appendChild(el("li", "", p)));
    prosBox.appendChild(prosUl);

    const consBox = el("div", "box-cons");
    consBox.appendChild(el("h3", "", "ข้อจำกัดที่ควรรู้"));
    const consUl = document.createElement("ul");
    (tool.cons_th || []).forEach((c) => consUl.appendChild(el("li", "", c)));
    consBox.appendChild(consUl);

    gridBox.appendChild(prosBox);
    gridBox.appendChild(consBox);
    dialogBody.appendChild(gridBox);

    dialogBody.appendChild(el("p", "", "เหมาะกับใคร: " + (tool.best_for_th || "-")));
    dialogBody.appendChild(el("p", "", "การรองรับภาษาไทย: " + (tool.thai_support || "-")));
    dialogBody.appendChild(el("p", "", "แหล่งที่มา/ตรวจพบจาก: " + (tool.source_name || "-")));

    const actions = el("div", "card-actions");
    actions.style.marginTop = "16px";
    const visit = el("a", "btn btn-primary", tool.has_affiliate ? "ไปที่เว็บเครื่องมือ (Affiliate) ↗" : "เปิดเว็บทางการ ↗");
    visit.href = safeUrl(tool.outbound_url || tool.url);
    visit.target = "_blank";
    visit.rel = tool.has_affiliate ? "sponsored noopener noreferrer" : "noopener noreferrer";

    const fullPage = el("a", "btn", "เปิดหน้ารีวิวเต็ม");
    fullPage.href = "tools/" + encodeURIComponent(tool.slug) + ".html";

    actions.appendChild(visit);
    actions.appendChild(fullPage);
    dialogBody.appendChild(actions);

    dialog.showModal();
  }

  if (dialog && dialogClose) {
    dialogClose.addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", (e) => {
      if (e.target === dialog) dialog.close();
    });
  }

  function render() {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    const pricing = pricingSelect ? pricingSelect.value : "all";
    const sortBy = sortSelect ? sortSelect.value : "score";

    let list = tools.filter((t) => {
      if (activeCat !== "all" && t.category !== activeCat) return false;
      if (pricing === "free_any" && !["free", "opensource"].includes(t.pricing_tier)) return false;
      if (pricing !== "all" && pricing !== "free_any" && t.pricing_tier !== pricing) return false;
      if (q) {
        const hay = [t.name, t.tagline_th, t.summary_th, t.best_for_th, categories[t.category] || ""]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (sortBy === "score") {
      list.sort((a, b) => (b.value_score || 0) - (a.value_score || 0));
    } else if (sortBy === "newest") {
      list.sort((a, b) => String(b.added_at || "").localeCompare(String(a.added_at || "")));
    } else if (sortBy === "name") {
      list.sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
    }

    if (countLabel) {
      countLabel.textContent = "แสดง " + list.length + " จากทั้งหมด " + tools.length + " เครื่องมือที่ตรวจสอบแล้ว";
    }

    grid.replaceChildren();
    if (!list.length) {
      grid.appendChild(el("div", "empty-state", "ไม่พบเครื่องมือที่ตรงกับเงื่อนไข ลองเปลี่ยนคำค้นหาหรือเลือกหมวดหมู่ทั้งหมดครับ"));
      return;
    }

    const frag = document.createDocumentFragment();
    list.forEach((t) => {
      const card = el("article", "card");

      const top = el("div", "card-top");
      const h3 = el("h3", "card-title");
      const link = el("a", "", t.name);
      link.href = "tools/" + encodeURIComponent(t.slug) + ".html";
      h3.appendChild(link);
      top.appendChild(h3);
      top.appendChild(el("span", "score-badge", t.value_score + "/10"));
      card.appendChild(top);

      const badges = el("div", "badges");
      badges.appendChild(el("span", "tag", categories[t.category] || t.category));
      badges.appendChild(
        el(
          "span",
          t.pricing_tier === "free" || t.pricing_tier === "opensource" ? "tag tag-free" : "tag",
          pricingLabels[t.pricing_tier] || t.pricing_tier
        )
      );
      if (t.has_affiliate) {
        badges.appendChild(el("span", "tag tag-aff", "Affiliate"));
      }
      card.appendChild(badges);

      card.appendChild(el("p", "card-desc", t.tagline_th || ""));
      card.appendChild(el("div", "card-best", "เหมาะกับ: " + (t.best_for_th || "-")));

      const actions = el("div", "card-actions");
      const detailBtn = el("button", "btn", "อ่านสรุปข้อดี-ข้อเสีย");
      detailBtn.type = "button";
      detailBtn.addEventListener("click", () => openDetail(t));

      const visit = el("a", "btn btn-primary", t.has_affiliate ? "ไปที่เว็บ (Affiliate) ↗" : "เปิดเว็บ ↗");
      visit.href = safeUrl(t.outbound_url || t.url);
      visit.target = "_blank";
      visit.rel = t.has_affiliate ? "sponsored noopener noreferrer" : "noopener noreferrer";

      actions.appendChild(detailBtn);
      actions.appendChild(visit);
      card.appendChild(actions);

      frag.appendChild(card);
    });
    grid.appendChild(frag);
  }

  catButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeCat = btn.getAttribute("data-cat") || "all";
      catButtons.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      render();
    });
  });
  if (searchInput) searchInput.addEventListener("input", render);
  if (pricingSelect) pricingSelect.addEventListener("change", render);
  if (sortSelect) sortSelect.addEventListener("change", render);

  render();
})();
"""


def _resolve_outbound(tool: dict[str, Any], monetization: dict[str, Any]) -> tuple[str, bool]:
    affiliates = monetization.get("tool_affiliates", {})
    aff = affiliates.get(tool.get("slug", ""), {})
    aff_url = (aff.get("affiliate_url") or "").strip() if isinstance(aff, dict) else ""
    if aff_url and check_url_policy(aff_url).accepted:
        return aff_url, True
    return str(tool.get("url", "")), False


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def _safe_json_for_script(obj: Any) -> str:
    # Prevent </script> breakout inside <script type="application/json">
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def _render_head(
    title: str,
    description: str,
    canonical: str,
    css_path: str,
    json_ld: dict[str, Any] | None = None,
    prefix: str = "",
    google_verification: str = "",
    og_image_url: str = "",
    site_name: str = "ThaiAIHub",
) -> str:
    ld_html = ""
    if json_ld:
        ld_html = f'<script type="application/ld+json">{_safe_json_for_script(json_ld)}</script>'
    gsc_meta = (
        f'\n  <meta name="google-site-verification" content="{_esc(google_verification)}">'
        if google_verification
        else ""
    )
    og_img_meta = ""
    if og_image_url:
        og_img_meta = (
            f'\n  <meta property="og:image" content="{_esc(og_image_url)}">'
            f'\n  <meta property="og:image:width" content="1200">'
            f'\n  <meta property="og:image:height" content="630">'
            f'\n  <meta name="twitter:card" content="summary_large_image">'
            f'\n  <meta name="twitter:title" content="{_esc(title)}">'
            f'\n  <meta name="twitter:description" content="{_esc(description)}">'
            f'\n  <meta name="twitter:image" content="{_esc(og_image_url)}">'
        )
    return f"""<!doctype html>
<html lang="th">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)}</title>
  <meta name="description" content="{_esc(description)}">{gsc_meta}
  <link rel="canonical" href="{_esc(canonical)}">
  <meta property="og:site_name" content="{_esc(site_name)}">
  <meta property="og:url" content="{_esc(canonical)}">
  <meta property="og:title" content="{_esc(title)}">
  <meta property="og:description" content="{_esc(description)}">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="th_TH">{og_img_meta}
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Thai:wght@400;500;600;700&display=swap" rel="stylesheet">
  <link rel="alternate" type="application/rss+xml" title="{_esc(title)}" href="{prefix}feed.xml">
  <link rel="stylesheet" href="{_esc(css_path)}">
  {ld_html}
</head>"""


def _render_nav(site_config: dict[str, Any], prefix: str = "") -> str:
    name = _esc(site_config.get("site_name", "ThaiAIHub"))
    fb_url = str(site_config.get("facebook_page_url") or "").strip()
    fb_nav = (
        f'\n      <a href="{_esc(fb_url)}" target="_blank" rel="noopener noreferrer">Facebook</a>'
        if fb_url and check_url_policy(fb_url).accepted
        else ""
    )
    return f"""<header class="topbar">
  <div class="container topbar-inner">
    <a class="brand" href="{prefix}index.html">
      <span class="brand-dot" aria-hidden="true">AI</span>
      <span>{name}</span>
    </a>
    <nav class="nav-links" aria-label="เมนูหลัก">
      <a href="{prefix}tools-app/index.html">เครื่องมือคำนวณฟรี</a>
      <a href="{prefix}index.html#directory">คลัง AI</a>
      <a href="{prefix}guides/index.html">คู่มือเลือกใช้</a>
      <a href="{prefix}index.html#pro-pack">ชุดไฟล์ Pro</a>
      <a href="{prefix}updates.html">อัปเดต</a>{fb_nav}
      <a href="{prefix}feed.xml">RSS</a>
      <button type="button" id="theme-toggle" class="btn-ghost" aria-label="สลับโหมดสว่าง/มืด">🌓 ธีม</button>
    </nav>
  </div>
</header>"""


def _render_payment_dialog(
    site_config: dict[str, Any], monetization: dict[str, Any], prefix: str = ""
) -> str:
    lock_cfg = monetization.get("payment_lock", {})
    pro_cfg = monetization.get("digital_product", {})
    price_thb = _esc(pro_cfg.get("price_thb", 89))
    email = _esc(site_config.get("contact_email", "paulthosabhorn@gmail.com"))
    return f"""<dialog id="payment-dialog" aria-labelledby="payment-title">
    <div class="dialog-head">
      <h2 id="payment-title">ชำระเงินผ่าน Thai QR PromptPay เท่านั้น</h2>
      <button type="button" id="payment-close" class="btn-ghost" aria-label="ปิดหน้าต่างชำระเงิน">✕ ปิด</button>
    </div>
    <div>
      <p style="margin:0 0 8px"><strong>รายการ:</strong> <span id="payment-item-label">ชุดคู่มือ ThaiAIHub Pro Pack ({price_thb} บาท)</span></p>
      <div class="qr-frame">
        <img src="{prefix}assets/promptpay-qr.jpg" alt="Thai QR Payment PromptPay ธนาคารกรุงไทย บัญชี {_esc(lock_cfg.get('account_name_th', ''))}" loading="lazy">
      </div>
      <div class="stat-card" style="margin-bottom:12px">
        <p style="margin:0 0 4px"><strong>ธนาคาร:</strong> {_esc(lock_cfg.get("bank_name_th", ""))}</p>
        <p style="margin:0"><strong>ชื่อบัญชี:</strong> {_esc(lock_cfg.get("account_name_th", ""))}</p>
      </div>
      <div class="disclosure-box" style="margin:10px 0">
        <strong>{_esc(lock_cfg.get("warning_th", ""))}</strong>
      </div>
      <p style="font-size:0.9rem;color:var(--muted);margin:8px 0 14px">{_esc(lock_cfg.get("slip_confirm_instruction_th", ""))}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="btn btn-primary" style="flex:1" href="mailto:{email}?subject=แจ้งสลิปโอนเงิน%20ThaiAIHub">เปิดแอปอีเมลส่งสลิป ({email})</a>
        <button type="button" class="btn" data-copy-link="{email}">📋 คัดลอกอีเมล</button>
      </div>
    </div>
  </dialog>"""


def _render_footer(
    site_config: dict[str, Any], monetization: dict[str, Any], updated_th: str, prefix: str = ""
) -> str:
    name = _esc(site_config.get("site_name", "ThaiAIHub"))
    email = _esc(site_config.get("contact_email", "hello@example.com"))
    disclosure = _esc(monetization.get("disclosure_th", ""))
    zero_tol = _esc(monetization.get("zero_tolerance_policy_th", ""))
    lock = monetization.get("payment_lock", {})
    acct = _esc(lock.get("account_name_th", ""))
    fb_url = str(site_config.get("facebook_page_url") or "").strip()
    fb_name = _esc(site_config.get("facebook_page_name") or name)
    fb_line = (
        f'ติดตามเพจ Facebook: <a href="{_esc(fb_url)}" target="_blank" rel="noopener noreferrer">{fb_name} ↗</a><br>\n        '
        if fb_url and check_url_policy(fb_url).accepted
        else ""
    )
    return f"""<footer>
  <div class="container">
    <div class="disclosure-box">
      <div><strong>{zero_tol}</strong></div>
      <div style="margin-top:6px">{disclosure}</div>
    </div>
    <div class="footer-grid">
      <div>
        <strong>{name}</strong> — ระบบค้นหาและตรวจสอบเครื่องมือ AI อัตโนมัติ (สุจริต โปร่งใส อ้างอิงแหล่งที่มาจริง)<br>
        ช่องทางรับชำระเงินอย่างเป็นทางการช่องทางเดียว: PromptPay ธนาคารกรุงไทย ({acct})<br>
        อัปเดตและตรวจลิงก์ล่าสุด: {_esc(updated_th)}
      </div>
      <div>
        {fb_line}ติดต่อเสนอเครื่องมือ / ส่งสลิป / แจ้งแก้ไขข้อมูล / ขอถอดรายการ: <a href="mailto:{email}">{email}</a><br>
        <a href="{prefix}privacy.html">นโยบายความเป็นส่วนตัว (PDPA)</a> · <a href="{prefix}tools.json">JSON API</a> · <a href="{prefix}llms.txt">llms.txt</a> · <a href="{prefix}sitemap.xml">Sitemap</a>
      </div>
    </div>
  </div>
</footer>"""


SEO_GUIDES = [
    {
        "slug": "free-ai-tools-thailand",
        "title_th": "รวมเครื่องมือ AI ฟรี 100% และ Open-Source ที่ใช้งานได้จริงสำหรับคนไทย",
        "description_th": "คัดเฉพาะซอฟต์แวร์ AI ที่ใช้งานฟรีจริงหรือเป็น Open-Source ไม่มีค่ารายเดือนแอบแฝง พร้อมจุดเด่นและข้อจำกัดตามจริง",
        "intro_th": "หากคุณมีงบจำกัดหรือไม่อยากผูกมัดกับค่ารายเดือนหลายแพลตฟอร์ม หน้านี้รวมเฉพาะเครื่องมือที่เปิดให้ใช้งานฟรีจริงหรือเป็น Open-Source ซึ่งระบบตรวจสอบลิงก์ให้อัตโนมัติทุกวัน",
        "filter_type": "free_only",
        "faqs": [
            (
                "เครื่องมือ AI ฟรีและ Open-Source ปลอดภัยไหม?",
                "ซอฟต์แวร์ Open-Source ที่มีผู้ใช้งานและชุมชนตรวจสอบโค้ดจำนวนมาก (เช่น Ollama, Whisper.cpp, Excalidraw) มีความโปร่งใสสูง และหลายตัวรันออฟไลน์บนเครื่องตัวเองได้โดยไม่ต้องส่งข้อมูลขึ้นคลาวด์",
            ),
            (
                "จำเป็นต้องจ่ายเงินซื้อ AI รายเดือนตั้งแต่วันแรกหรือไม่?",
                "ไม่จำเป็นครับ แนะนำให้เริ่มจากแพ็กเกจฟรีและเครื่องมือ Open-Source เพื่อพิสูจน์ว่าช่วยลดเวลางานประจำของคุณได้จริงก่อน แล้วค่อยพิจารณาอัปเกรดเฉพาะตัวที่ใช้งานหนักจริง ๆ",
            ),
        ],
    },
    {
        "slug": "ai-for-documents-and-research",
        "title_th": "รวม AI ช่วยสรุปเอกสาร PDF, ค้นคว้า และงานเขียนภาษาไทย",
        "description_th": "เปรียบเทียบเครื่องมือ AI สำหรับอ่านเอกสารยาว สรุปรายงาน ค้นหาข้อมูลอ้างอิง และร่างงานเขียนภาษาไทยอย่างแม่นยำ",
        "intro_th": "สำหรับพนักงานออฟฟิศ นักศึกษา นักวิจัย และเจ้าของธุรกิจที่ต้องอ่านรายงาน PDF สัญญา หรือบทความต่างประเทศจำนวนมาก เครื่องมือกลุ่มนี้ช่วยย่นเวลาค้นคว้าโดยยังตรวจสอบแหล่งที่มาได้",
        "filter_type": "categories",
        "categories": ("research", "writing"),
        "faqs": [
            (
                "ใช้ AI ตัวไหนสรุปไฟล์ PDF ภาษาไทยแล้วไม่ค่อยมั่วข้อมูล?",
                "Google NotebookLM เด่นมากในเรื่องนี้เพราะตอบคำถามโดยอ้างอิงเฉพาะเอกสารที่คุณอัปโหลดพร้อมระบุจุดอ้างอิงกลับไปตรวจในต้นฉบับได้ทันที",
            ),
            (
                "ควรอัปโหลดเอกสารความลับบริษัทขึ้นเว็บ AI หรือไม่?",
                "ไม่ควรอัปโหลดข้อมูลส่วนบุคคล (PDPA) หรือความลับทางการค้าขึ้นบริการฟรีบนคลาวด์ ควรใช้โมเดลรันออฟไลน์บนเครื่อง (เช่น Ollama + Open WebUI) หรือแพ็กเกจองค์กรที่มีข้อตกลงไม่นำข้อมูลไปเทรน",
            ),
        ],
    },
    {
        "slug": "ai-automation-for-sme",
        "title_th": "รวมเครื่องมือสร้างระบบอัตโนมัติ (Automation) ลดต้นทุนสำหรับ SME ไทย",
        "description_th": "เครื่องมือเชื่อมระบบและสร้าง AI Agent ทำงานซ้ำซ้อนอัตโนมัติ 24 ชั่วโมงสำหรับธุรกิจขนาดเล็กและฟรีแลนซ์งบประหยัด",
        "intro_th": "ธุรกิจขนาดเล็กและคนทำโปรเจกต์คนเดียวสามารถประหยัดแรงงานได้มหาศาลด้วยการเชื่อมแอปที่ใช้ประจำให้ทำงานอัตโนมัติ หน้านี้เทียบทั้งสายไม่ต้องเขียนโค้ด (Make) และสายประหยัดงบ (n8n, GitHub Actions)",
        "filter_type": "categories",
        "categories": ("automation", "business", "coding"),
        "faqs": [
            (
                "SME งบจำกัดควรเลือก Make หรือ n8n ดี?",
                "ถ้าไม่อยากดูแลเซิร์ฟเวอร์และรันงานไม่ถี่มาก เริ่มจาก Make แพ็กเกจฟรีจะเร็วที่สุด แต่ถ้ารันงานจำนวนมากและอยากคุมต้นทุนระยะยาว n8n แบบ Self-host จะประหยัดกว่ามาก",
            ),
            (
                "สามารถรันบอทหรือ Agent อัตโนมัติแบบต้นทุน 0 บาทได้จริงไหม?",
                "ได้จริงสำหรับงานตั้งเวลา (เช่น ดึงข้อมูล สรุปรายงาน อัปเดตเว็บทุกเช้า) โดยใช้ GitHub Actions คู่กับ GitHub Pages และ AI API โควต้าฟรี",
            ),
        ],
    },
    {
        "slug": "ai-design-and-slides",
        "title_th": "รวม AI ออกแบบกราฟิกและทำสไลด์นำเสนอสวย ๆ สำหรับคนทำงาน",
        "description_th": "คัดเครื่องมือสร้างสไลด์ พรีเซนเทชัน กราฟิกโซเชียล และแผนภาพ Workflow ที่ใช้งานง่ายและรองรับภาษาไทย",
        "intro_th": "ไม่ต้องมีพื้นฐานกราฟิกก็สร้างสไลด์นำเสนอ ภาพประกอบคอนเทนต์ และผังกระบวนการทำงานที่ดูเป็นมืออาชีพได้ภายในไม่กี่นาที",
        "filter_type": "categories",
        "categories": ("design",),
        "faqs": [
            (
                "ทำสไลด์นำเสนอภาษาไทยด้วย AI ตัวไหนเร็วและสวยสุด?",
                "Gamma ช่วยจัดโครงสไลด์ภาษาไทยจากข้อความสรุปได้เร็วมากและส่งออกเป็นไฟล์ PowerPoint มาปรับต่อได้ ส่วน Canva เด่นเรื่องฟอนต์ไทยและภาพกราฟิกโซเชียล",
            ),
        ],
    },
    {
        "slug": "offline-local-ai-privacy",
        "title_th": "รวม AI รันออฟไลน์บนเครื่องตัวเอง ฟรี ไม่มีค่ารายเดือน รักษาความลับข้อมูล",
        "description_th": "แนวทางและเครื่องมือ Open-Source สำหรับรัน AI แชตและถอดเสียงประชุมแบบออฟไลน์ 100% บน Mac/Windows",
        "intro_th": "หากงานของคุณเกี่ยวข้องกับเอกสารสัญญา ข้อมูลลูกค้า หรือเสียงประชุมที่ห้ามหลุดออกนอกเครื่อง เครื่องมือ Local AI กลุ่มนี้ให้คุณใช้งานได้ฟรี 100% แบบออฟไลน์",
        "filter_type": "opensource_only",
        "faqs": [
            (
                "คอมพิวเตอร์สเปกเท่าไหร่ถึงจะรัน AI ออฟไลน์ได้ลื่น?",
                "แนะนำ RAM 16GB ขึ้นไป (เช่น Mac Apple Silicon หรือ PC ที่มีการ์ดจอ VRAM 8GB+) จะรันโมเดลขนาด 7B–14B และถอดเสียง Whisper ได้สะดวก",
            ),
        ],
    },
]


def _filter_tools_for_guide(public_tools: list[dict[str, Any]], guide: dict[str, Any]) -> list[dict[str, Any]]:
    ftype = guide.get("filter_type")
    if ftype == "free_only":
        return [t for t in public_tools if t.get("pricing_tier") in ("free", "opensource")]
    if ftype == "opensource_only":
        return [t for t in public_tools if t.get("is_open_source") or t.get("pricing_tier") == "free"]
    cats = set(guide.get("categories") or ())
    return [t for t in public_tools if t.get("category") in cats]


def _render_seo_guides(
    public_tools: list[dict[str, Any]],
    site_config: dict[str, Any],
    monetization: dict[str, Any],
    cat_map: dict[str, str],
    updated_th: str,
    out_dir: Path,
) -> list[str]:
    guides_dir = out_dir / "guides"
    guides_dir.mkdir(parents=True, exist_ok=True)
    site_name = site_config.get("site_name", "ThaiAIHub")
    site_url = site_config.get("site_url", "").rstrip("/")
    og_image_url = f"{site_url}/assets/og-cover.png" if site_url else ""
    pro_price = (monetization.get("digital_product") or {}).get("price_thb", 89)

    guide_urls: list[str] = [f"{site_url}/guides/index.html" if site_url else "guides/index.html"]
    guide_cards_index = []

    for g in SEO_GUIDES:
        matched = _filter_tools_for_guide(public_tools, g)
        slug = g["slug"]
        canonical = f"{site_url}/guides/{slug}.html" if site_url else f"guides/{slug}.html"
        guide_urls.append(canonical)

        guide_cards_index.append(
            f"""<article class="card">
  <div class="card-top">
    <h2 class="card-title" style="font-size:1.15rem"><a href="{_esc(slug)}.html">{_esc(g['title_th'])}</a></h2>
    <span class="score-badge">{len(matched)} ตัว</span>
  </div>
  <p class="card-desc">{_esc(g['description_th'])}</p>
  <div class="card-actions">
    <a class="btn btn-primary" href="{_esc(slug)}.html">อ่านคู่มือเปรียบเทียบ →</a>
  </div>
</article>"""
        )

        tool_items_html = []
        for idx, t in enumerate(matched, 1):
            pros = "".join(f"<li>{_esc(p)}</li>" for p in t.get("pros_th", []))
            cons = "".join(f"<li>{_esc(c)}</li>" for c in t.get("cons_th", []))
            rel_attr = "sponsored noopener noreferrer" if t["has_affiliate"] else "noopener noreferrer"
            aff_tag = '<span class="tag tag-aff">Affiliate</span>' if t["has_affiliate"] else ""
            tool_items_html.append(
                f"""<article class="detail-wrap" style="padding:20px;margin:16px 0">
  <div class="badges" style="margin-bottom:8px">
    <span class="tag">อันดับ {idx}</span>
    <span class="tag">{_esc(cat_map.get(t.get('category', ''), ''))}</span>
    <span class="tag tag-free">{_esc(PRICING_LABELS.get(t.get('pricing_tier', ''), ''))}</span>
    <span class="tag">ความคุ้มค่า {_esc(t.get('value_score'))}/10</span>
    {aff_tag}
  </div>
  <h2 style="margin:4px 0 6px;font-size:1.3rem"><a href="../tools/{_esc(t['slug'])}.html">{_esc(t['name'])}</a></h2>
  <p style="margin:0 0 10px;font-weight:500">{_esc(t.get('tagline_th', ''))}</p>
  <p style="margin:0 0 12px;color:var(--muted)">{_esc(t.get('summary_th', ''))}</p>
  <div class="pros-cons">
    <div class="box-pros"><h3>จุดเด่น</h3><ul>{pros}</ul></div>
    <div class="box-cons"><h3>ข้อจำกัดที่ควรรู้</h3><ul>{cons}</ul></div>
  </div>
  <p style="font-size:0.9rem;color:var(--muted);margin:10px 0"><strong>เงื่อนไขราคา:</strong> {_esc(t.get('pricing_note_th', ''))}</p>
  <div style="display:flex;gap:8px;flex-wrap:wrap">
    <a class="btn btn-primary" href="{_esc(t['outbound_url'])}" target="_blank" rel="{rel_attr}">เปิดเว็บเครื่องมือ ↗</a>
    <a class="btn" href="../tools/{_esc(t['slug'])}.html">อ่านรีวิวฉบับเต็ม</a>
  </div>
</article>"""
            )

        faqs = g.get("faqs") or []
        faq_html = "".join(
            f"""<div class="stat-card" style="margin-bottom:10px">
  <strong>ถาม: {_esc(q)}</strong>
  <p style="margin:6px 0 0;color:var(--muted)">ตอบ: {_esc(a)}</p>
</div>"""
            for q, a in faqs
        )
        faq_ld = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": a},
                }
                for q, a in faqs
            ],
        }

        page_html = (
            _render_head(
                f"{g['title_th']} | {site_name}",
                g["description_th"],
                canonical,
                "../styles.css",
                faq_ld,
                prefix="../",
                og_image_url=og_image_url,
                site_name=site_name,
            )
            + f"""
<body>
  {_render_nav(site_config, prefix="../")}
  <main class="container" style="padding-top:20px">
    <p><a href="index.html">← คู่มือเลือกใช้ทั้งหมด</a> · <a href="../index.html">หน้าแรก</a></p>
    <header class="detail-wrap">
      <div class="badges" style="margin-bottom:10px">
        <span class="tag tag-free">อัปเดตอัตโนมัติ {_esc(updated_th)}</span>
        <span class="tag">รวม {len(matched)} เครื่องมือที่ตรวจลิงก์แล้ว</span>
      </div>
      <h1 style="margin:6px 0 10px">{_esc(g['title_th'])}</h1>
      <p style="color:var(--muted);margin:0 0 14px">{_esc(g['intro_th'])}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn btn-primary" data-open-payment="ชุดคู่มือ &amp; ฐานข้อมูล ThaiAIHub Pro Pack ({_esc(pro_price)} บาท)">สแกน QR PromptPay รับชุด Pro Pack ({_esc(pro_price)} บาท)</button>
        <a class="btn" href="../exports/thai-ai-tools-sample.csv" download>โหลดตัวอย่าง CSV ฟรี</a>
        <button type="button" class="btn" data-copy-link="{_esc(canonical)}">🔗 แชร์คู่มือนี้</button>
      </div>
    </header>

    <section aria-label="รายการเครื่องมือที่แนะนำ">
      {"".join(tool_items_html)}
    </section>

    <section style="margin-top:28px" aria-label="คำถามที่พบบ่อย">
      <h2>คำถามที่พบบ่อย (FAQ)</h2>
      {faq_html}
    </section>
  </main>
  {_render_payment_dialog(site_config, monetization, prefix="../")}
  {_render_footer(site_config, monetization, updated_th, prefix="../")}
  <script src="../app.js" defer></script>
</body>
</html>
"""
        )
        (guides_dir / f"{slug}.html").write_text(page_html, encoding="utf-8")

    # guides/index.html
    index_canonical = f"{site_url}/guides/index.html" if site_url else "guides/index.html"
    guides_index_html = (
        _render_head(
            f"คู่มือเลือกใช้เครื่องมือ AI ตามโจทย์งาน | {site_name}",
            "รวมคู่มือเปรียบเทียบเครื่องมือ AI ภาษาไทย แยกตามปัญหาการใช้งานจริง ฟรี ออฟไลน์ เอกสาร และระบบอัตโนมัติสำหรับ SME",
            index_canonical,
            "../styles.css",
            prefix="../",
            og_image_url=og_image_url,
            site_name=site_name,
        )
        + f"""
<body>
  {_render_nav(site_config, prefix="../")}
  <main class="container" style="padding-top:24px">
    <h1>คู่มือเลือกใช้เครื่องมือ AI ตามโจทย์งานจริง</h1>
    <p style="color:var(--muted)">หน้าคู่มือเหล่านี้อัปเดตข้อมูลเครื่องมือใหม่และตรวจสอบลิงก์อัตโนมัติทุกวัน เพื่อช่วยคุณเลือกซอฟต์แวร์ได้ตรงงานโดยไม่เสียเงินเกินจำเป็น</p>
    <div class="tool-grid" style="margin-top:20px">
      {"".join(guide_cards_index)}
    </div>
  </main>
  {_render_footer(site_config, monetization, updated_th, prefix="../")}
  <script src="../app.js" defer></script>
</body>
</html>
"""
    )
    (guides_dir / "index.html").write_text(guides_index_html, encoding="utf-8")
    return guide_urls


def build_site(
    tools: list[dict[str, Any]],
    run_history: list[dict[str, Any]],
    site_config: dict[str, Any],
    monetization: dict[str, Any],
    budget_summary: dict[str, Any],
    site_dir: Path | None = None,
    exports_dir: Path | None = None,
    root_dir: Path | None = None,
) -> dict[str, Any]:
    # Mandatory build-time payment channel lock & anti-tamper SHA-256 verification
    qr_source_path = verify_payment_lock(monetization, root_dir=root_dir or ROOT_DIR)

    out_dir = site_dir or SITE_DIR
    exp_dir = exports_dir or EXPORTS_DIR
    tools_dir = out_dir / "tools"
    site_exports_dir = out_dir / "exports"
    site_assets_dir = out_dir / "assets"

    if out_dir.exists():
        shutil.rmtree(out_dir)
    tools_dir.mkdir(parents=True, exist_ok=True)
    site_exports_dir.mkdir(parents=True, exist_ok=True)
    site_assets_dir.mkdir(parents=True, exist_ok=True)

    # Copy verified PromptPay QR image, OG cover, weekday social cards, GSC verification files & free sample CSV
    shutil.copy2(qr_source_path, site_assets_dir / "promptpay-qr.jpg")
    assets_root = (root_dir or ROOT_DIR) / "assets"
    if assets_root.exists():
        for verify_file in sorted(assets_root.glob("google*.html")):
            shutil.copy2(verify_file, out_dir / verify_file.name)
        og_src = assets_root / "og-cover.png"
        if og_src.exists():
            shutil.copy2(og_src, site_assets_dir / "og-cover.png")
        cards_src = assets_root / "cards"
        if cards_src.exists():
            site_cards_dir = site_assets_dir / "cards"
            site_cards_dir.mkdir(parents=True, exist_ok=True)
            for card_img in sorted(cards_src.glob("*.png")):
                shutil.copy2(card_img, site_cards_dir / card_img.name)
    indexnow_key = str(site_config.get("indexnow_key") or "").strip()
    if indexnow_key:
        (out_dir / f"{indexnow_key}.txt").write_text(indexnow_key + "\n", encoding="utf-8")
    sample_src = exp_dir / "thai-ai-tools-sample.csv"
    if sample_src.exists():
        shutil.copy2(sample_src, site_exports_dir / "thai-ai-tools-sample.csv")

    (out_dir / "styles.css").write_text(STYLE_CSS.strip() + "\n", encoding="utf-8")
    (out_dir / "app.js").write_text(APP_JS.strip() + "\n", encoding="utf-8")

    site_name = site_config.get("site_name", "ThaiAIHub")
    site_url = site_config.get("site_url", "").rstrip("/")
    og_image_url = f"{site_url}/assets/og-cover.png" if site_url and (site_assets_dir / "og-cover.png").exists() else ""
    updated_iso = iso_now_bkk()
    updated_th = format_thai_date(updated_iso)
    categories = site_config.get("categories", [])
    cat_map = {c["id"]: f"{c.get('icon', '')} {c['name_th']}".strip() for c in categories}

    # Final zero-tolerance policy gate before publishing any tool
    public_tools: list[dict[str, Any]] = []
    for t in sorted(tools, key=lambda x: (-float(x.get("value_score", 0)), x.get("name", ""))):
        if t.get("verified_status") in ("unreachable", "blocked_policy"):
            continue
        if not check_tool_record_policy(t).accepted:
            continue
        outbound_url, has_aff = _resolve_outbound(t, monetization)
        entry = dict(t)
        entry["outbound_url"] = outbound_url
        entry["has_affiliate"] = has_aff
        public_tools.append(entry)

    # 1. index.html
    free_count = sum(1 for t in public_tools if t.get("pricing_tier") in ("free", "opensource"))
    os_count = sum(1 for t in public_tools if t.get("is_open_source"))
    cat_pills = ['<button type="button" class="pill" data-cat="all" aria-pressed="true">ทั้งหมด</button>']
    for c in categories:
        cat_pills.append(
            f'<button type="button" class="pill" data-cat="{_esc(c["id"])}" aria-pressed="false">'
            f'{_esc(c.get("icon", ""))} {_esc(c["name_th"])}</button>'
        )

    pro_cfg = monetization.get("digital_product", {})
    lock_cfg = monetization.get("payment_lock", {})
    price_thb = _esc(pro_cfg.get("price_thb", 89))
    email = _esc(site_config.get("contact_email", "hello@example.com"))
    pro_cta = (
        f'<button type="button" class="btn btn-primary" '
        f'data-open-payment="ชุดคู่มือ & ฐานข้อมูล ThaiAIHub Pro Pack ({price_thb} บาท)">'
        f'สแกน QR PromptPay รับชุด Pro Pack ({price_thb} บาท)</button>'
    )

    sme_cfg = monetization.get("sme_service", {})
    sme_section = ""
    if sme_cfg.get("enabled"):
        sme_price = _esc(sme_cfg.get("price_thb", 990))
        sme_section = f"""
        <section class="stat-card" style="margin-top:14px;border-color:var(--accent-border)">
          <span class="tag tag-free">บริการติดตั้งสำหรับธุรกิจ</span>
          <strong style="display:block;margin-top:6px">{_esc(sme_cfg.get("title_th", ""))}</strong>
          <p style="margin:6px 0 10px;color:var(--muted);font-size:0.9rem">{_esc(sme_cfg.get("price_note_th", ""))}</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn btn-primary" data-open-payment="จองคิวตั้งค่าระบบ AI Automation สำหรับ SME (เริ่มต้น {sme_price} บาท)">ดู QR PromptPay ({sme_price} บาท)</button>
            <a class="btn" href="{_esc(sme_cfg.get('contact_url', '#'))}">ส่งโจทย์งานทางอีเมล</a>
          </div>
        </section>"""

    sample_prompts_html = "".join(
        f"""<div style="padding:10px 12px;border:1px solid var(--border);border-radius:10px;background:var(--surface);margin-top:8px">
  <strong style="font-size:0.9rem">{i}. {_esc(title)}</strong>
  <p style="margin:4px 0 0;font-size:0.84rem;color:var(--muted)">{_esc(body)}</p>
</div>"""
        for i, (title, body) in enumerate(THAI_BUSINESS_PROMPTS[:3], 1)
    )

    sponsor_cfg = monetization.get("sponsor", {})
    sponsor_section = ""
    if sponsor_cfg.get("enabled"):
        sponsor_section = f"""
        <section class="stat-card" style="margin-top:16px">
          <strong>{_esc(sponsor_cfg.get("title_th", ""))}</strong>
          <p style="margin:6px 0 10px;color:var(--muted);font-size:0.9rem">{_esc(sponsor_cfg.get("price_note_th", ""))}</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn" data-open-payment="ลงโปรโมตซอฟต์แวร์สุจริต (Sponsored — เริ่มต้น 490 บาท/เดือน)">ดู QR PromptPay สำหรับ Sponsor</button>
            <a class="btn" href="{_esc(sponsor_cfg.get('contact_url', '#'))}">ติดต่อส่งรายละเอียดตรวจสอบ</a>
          </div>
        </section>"""

    index_ld = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": site_name,
        "description": site_config.get("site_description", ""),
        "url": site_url or "./",
        "inLanguage": "th",
    }

    client_payload = {
        "tools": public_tools,
        "categories": cat_map,
        "pricingLabels": PRICING_LABELS,
    }

    index_html = (
        _render_head(
            f"{site_name} — {site_config.get('site_tagline', '')}",
            site_config.get("site_description", ""),
            f"{site_url}/" if site_url else "./",
            "styles.css",
            index_ld,
            google_verification=str(site_config.get("google_site_verification") or "").strip(),
            og_image_url=og_image_url,
            site_name=site_name,
        )
        + f"""
<body>
  {_render_nav(site_config)}
  <main class="container">
    <section class="hero">
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <div class="status-pill">🤖 ค้นคว้าและตรวจสอบลิงก์อัตโนมัติทุกวัน • อัปเดตล่าสุด {_esc(updated_th)}</div>
        <span class="policy-pill">🛡️ ห้ามเว็บพนันออนไลน์และสิ่งผิดกฎหมาย 100%</span>
      </div>
      <h1>{_esc(site_config.get("site_tagline", ""))}</h1>
      <p class="lead">{_esc(site_config.get("site_description", ""))}</p>
      <div class="stats-row">
        <div class="stat-card">
          <div class="num">{len(public_tools)}</div>
          <div class="lbl">เครื่องมือที่ผ่านการคัดกรองและตรวจลิงก์แล้ว</div>
        </div>
        <div class="stat-card">
          <div class="num">{free_count}</div>
          <div class="lbl">เครื่องมือฟรี 100% / Open-Source</div>
        </div>
        <div class="stat-card">
          <div class="num">{os_count}</div>
          <div class="lbl">ซอฟต์แวร์ Open-Source โปร่งใส</div>
        </div>
        <div class="stat-card">
          <div class="num">ทุกวัน</div>
          <div class="lbl">ตรวจลิงก์และอัปเดตข้อมูลอัตโนมัติ (07:00 น.)</div>
        </div>
      </div>
    </section>

    <section id="free-web-tools" style="margin:12px 0 28px" aria-label="เครื่องมือธุรกิจใช้งานฟรีทันที">
      <div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px;margin-bottom:12px">
        <h2 style="margin:0;font-size:1.35rem">🧰 เครื่องมือฟรีสำหรับแม่ค้าออนไลน์ &amp; ฟรีแลนซ์ไทย (ใช้งานทันทีไม่ต้องล็อกอิน)</h2>
        <a href="tools-app/index.html" style="font-weight:600;font-size:0.92rem">เปิดดูทั้งหมด →</a>
      </div>
      <div class="tool-grid">
        {"".join(
            f'''<article class="card">
          <div class="card-top">
            <h3 class="card-title"><a href="tools-app/{_esc(m['slug'])}.html">{m['icon']} {_esc(m['short_title_th'])}</a></h3>
            <span class="score-badge">ฟรี 100%</span>
          </div>
          <div class="badges"><span class="tag tag-free">{_esc(m['badge_th'])}</span><span class="tag">ทำงานบนเครื่อง 100%</span></div>
          <p class="card-desc">{_esc(m['description_th'])}</p>
          <div class="card-actions">
            <a class="btn btn-primary" href="tools-app/{_esc(m['slug'])}.html">เปิดใช้งานฟรีทันที →</a>
          </div>
        </article>'''
            for m in WEB_TOOLS_META
        )}
      </div>
    </section>

    <section id="directory" aria-label="ค้นหาและกรองเครื่องมือ">
      <div class="controls">
        <div class="search-row">
          <input type="search" id="search-input" placeholder="ค้นหาเครื่องมือ เช่น สรุปเอกสาร, อัตโนมัติ, แปลภาษา, ออฟไลน์..." aria-label="ค้นหาเครื่องมือ AI">
          <select id="pricing-filter" aria-label="กรองตามระดับราคา">
            <option value="all">ทุกระดับราคา</option>
            <option value="free_any">ฟรี 100% และ Open-Source</option>
            <option value="freemium">มีแพ็กเกจฟรี (Freemium)</option>
            <option value="opensource">เฉพาะ Open-Source</option>
          </select>
          <select id="sort-select" aria-label="เรียงลำดับ">
            <option value="score">เรียงตามความคุ้มค่า</option>
            <option value="newest">เพิ่มใหม่ล่าสุด</option>
            <option value="name">เรียงตามชื่อ A-Z</option>
          </select>
        </div>
        <div class="cat-pills" role="group" aria-label="หมวดหมู่เครื่องมือ">
          {"".join(cat_pills)}
        </div>
      </div>

      <div class="results-meta">
        <span id="results-count">แสดงทั้งหมด {len(public_tools)} เครื่องมือ</span>
        <span>ทุกเครื่องมือระบุทั้งจุดเด่นและข้อจำกัดจริง ไม่มีรีวิวปลอม</span>
      </div>

      <div id="tool-grid" class="tool-grid"></div>
    </section>

    <section id="pro-pack" class="pro-banner" aria-label="สินค้าดิจิทัลและคู่มือ">
      <div>
        <span class="tag tag-free">สินค้าดิจิทัลอัปเดตอัตโนมัติ</span>
        <h2>{_esc(pro_cfg.get("title_th", ""))}</h2>
        <p>{_esc(pro_cfg.get("subtitle_th", ""))}</p>
        <div class="pro-actions">
          {pro_cta}
          <a class="btn" href="exports/thai-ai-tools-sample.csv" download>ดาวน์โหลดไฟล์ตัวอย่าง CSV ฟรี (5 รายการ)</a>
        </div>
        <details style="margin-top:14px">
          <summary style="cursor:pointer;font-weight:600;color:var(--accent)">👀 คลิกดูตัวอย่าง 3 จาก {len(THAI_BUSINESS_PROMPTS)} ชุด Prompt ภาษาไทยฟรี</summary>
          {sample_prompts_html}
        </details>
      </div>
      <div>
        <div class="stat-card">
          <strong>ไฟล์ระบบพร้อมใช้งานจริงในชุด Pro Pack ({price_thb} บาท — ส่ง ZIP อัตโนมัติ 24 ชม.):</strong>
          <ul style="margin:8px 0 0;padding-left:18px;font-size:0.9rem;color:var(--muted)">
            <li><strong>Excel แท้ (.xlsx) 3 ชีต:</strong> คำนวณกำไร Shopee/Lazada/TikTok + บัญชีรายรับ-รายจ่าย (สูตรทำงานจริง)</li>
            <li><strong>Excel แท้ (.xlsx):</strong> เทมเพลตใบเสนอราคา/ใบแจ้งหนี้ พร้อมสูตร VAT 7% และหัก ณ ที่จ่าย 3%</li>
            <li><strong>Google Apps Script (.gs):</strong> โค้ดแจ้งเตือนยอดขายรายวัน &amp; สต็อกใกล้หมดเข้า Gmail/Telegram (0 บาท)</li>
            <li><strong>n8n Blueprint (.json):</strong> Workflow พร้อม Import สรุปรายงานธุรกิจด้วย AI ฟรีทุกเย็น</li>
            <li>ฐานข้อมูล AI ครบ {len(public_tools)} เครื่องมือ (Excel + Notion CSV) + คู่มือ PDF &amp; {len(THAI_BUSINESS_PROMPTS)} ชุด Prompt ไทย</li>
          </ul>
        </div>
        {sme_section}
        {sponsor_section}
      </div>
    </section>
  </main>

  <dialog id="tool-dialog" aria-labelledby="dialog-title">
    <div class="dialog-head">
      <h2 id="dialog-title"></h2>
      <button type="button" id="dialog-close" class="btn-ghost" aria-label="ปิดหน้าต่าง">✕ ปิด</button>
    </div>
    <div id="dialog-body"></div>
  </dialog>

  {_render_payment_dialog(site_config, monetization, prefix="")}

  {_render_footer(site_config, monetization, updated_th)}
  <script id="tools-data" type="application/json">{_safe_json_for_script(client_payload)}</script>
  <script src="app.js" defer></script>
</body>
</html>
"""
    )
    (out_dir / "index.html").write_text(index_html, encoding="utf-8")

    # 2. Individual SEO pages: site/tools/<slug>.html
    gear_items = monetization.get("thai_gear_recommendations", [])
    sitemap_urls = [
        f"{site_url}/" if site_url else "index.html",
        f"{site_url}/updates.html" if site_url else "updates.html",
        f"{site_url}/privacy.html" if site_url else "privacy.html",
    ]

    for t in public_tools:
        slug = t["slug"]
        page_url = f"{site_url}/tools/{slug}.html" if site_url else f"tools/{slug}.html"
        sitemap_urls.append(page_url)
        pros_li = "".join(f"<li>{_esc(p)}</li>" for p in t.get("pros_th", []))
        cons_li = "".join(f"<li>{_esc(c)}</li>" for c in t.get("cons_th", []))
        aff_badge = '<span class="tag tag-aff">มีลิงก์แนะนำ (Affiliate)</span>' if t["has_affiliate"] else ""
        rel_attr = "sponsored noopener noreferrer" if t["has_affiliate"] else "noopener noreferrer"
        btn_label = "ไปที่เว็บไซต์เครื่องมือ (ลิงก์ Affiliate) ↗" if t["has_affiliate"] else "ไปที่เว็บไซต์ทางการ ↗"

        related_gear_html = ""
        matched_gear = [
            g for g in gear_items
            if g.get("category") == t.get("category")
            and (check_url_policy(g.get("shopee_affiliate_url", "")).accepted or check_url_policy(g.get("lazada_affiliate_url", "")).accepted)
        ]
        if matched_gear:
            g = matched_gear[0]
            links = []
            if check_url_policy(g.get("shopee_affiliate_url", "")).accepted:
                links.append(
                    f'<a class="btn" href="{_esc(g["shopee_affiliate_url"])}" target="_blank" rel="sponsored noopener noreferrer">ดูบน Shopee (Affiliate) ↗</a>'
                )
            if check_url_policy(g.get("lazada_affiliate_url", "")).accepted:
                links.append(
                    f'<a class="btn" href="{_esc(g["lazada_affiliate_url"])}" target="_blank" rel="sponsored noopener noreferrer">ดูบน Lazada (Affiliate) ↗</a>'
                )
            related_gear_html = f"""
            <aside class="stat-card" style="margin-top:20px">
              <span class="tag tag-aff">อุปกรณ์/หนังสือแนะนำเพิ่มเติม (Affiliate)</span>
              <h3 style="margin:8px 0 4px">{_esc(g.get("title_th", ""))}</h3>
              <p style="margin:0 0 12px;color:var(--muted);font-size:0.92rem">{_esc(g.get("note_th", ""))}</p>
              <div style="display:flex;gap:10px;flex-wrap:wrap">{"".join(links)}</div>
            </aside>"""

        tool_ld = {
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            "name": t.get("name", ""),
            "applicationCategory": cat_map.get(t.get("category", ""), "BusinessApplication"),
            "description": t.get("summary_th", ""),
            "url": t.get("url", ""),
        }

        detail_html = (
            _render_head(
                f"{t.get('name')} รีวิวข้อดี-ข้อเสีย และแพ็กเกจฟรี | {site_name}",
                t.get("tagline_th", ""),
                page_url,
                "../styles.css",
                tool_ld,
                prefix="../",
                og_image_url=og_image_url,
                site_name=site_name,
            )
            + f"""
<body>
  {_render_nav(site_config, prefix="../")}
  <main class="container">
    <p style="margin-top:20px"><a href="../index.html">← กลับไปหน้ารวมเครื่องมือทั้งหมด</a></p>
    <article class="detail-wrap">
      <div class="badges" style="margin-bottom:10px">
        <span class="tag">{_esc(cat_map.get(t.get("category", ""), t.get("category", "")))}</span>
        <span class="tag tag-free">{_esc(PRICING_LABELS.get(t.get("pricing_tier", ""), ""))}</span>
        <span class="tag">ความคุ้มค่า {_esc(t.get("value_score"))}/10</span>
        {aff_badge}
      </div>
      <h1 style="margin:6px 0 8px">{_esc(t.get("name"))}</h1>
      <p style="font-size:1.1rem;font-weight:500;margin:0 0 12px">{_esc(t.get("tagline_th"))}</p>
      <p style="color:var(--muted)">{_esc(t.get("summary_th"))}</p>

      <div class="pros-cons">
        <div class="box-pros">
          <h3>จุดเด่นจากการใช้งานจริง</h3>
          <ul>{pros_li}</ul>
        </div>
        <div class="box-cons">
          <h3>ข้อจำกัด / ข้อควรรู้ก่อนใช้</h3>
          <ul>{cons_li}</ul>
        </div>
      </div>

      <div class="stat-card" style="margin-bottom:18px">
        <p style="margin:0 0 6px"><strong>เหมาะกับใคร:</strong> {_esc(t.get("best_for_th"))}</p>
        <p style="margin:0 0 6px"><strong>การรองรับภาษาไทย:</strong> {_esc(t.get("thai_support"))}</p>
        <p style="margin:0 0 6px"><strong>เงื่อนไขราคา:</strong> {_esc(t.get("pricing_note_th"))}</p>
        <p style="margin:0;font-size:0.86rem;color:var(--muted)">
          แหล่งที่มา: <a href="{_esc(t.get('source_url') or t.get('url'))}" target="_blank" rel="noopener noreferrer">{_esc(t.get("source_name"))}</a>
          · ตรวจลิงก์ล่าสุด: {_esc(format_thai_date(t.get("last_verified_at")))}
        </p>
      </div>

      <div style="display:flex;gap:10px;flex-wrap:wrap">
        <a class="btn btn-primary" href="{_esc(t['outbound_url'])}" target="_blank" rel="{rel_attr}">{btn_label}</a>
        <button type="button" class="btn" data-open-payment="ชุดคู่มือ &amp; ฐานข้อมูล ThaiAIHub Pro Pack ({price_thb} บาท)">สแกน QR รับ Pro Pack ({price_thb} บาท)</button>
        <button type="button" class="btn" data-copy-link="{_esc(page_url)}">🔗 แชร์หน้านี้</button>
      </div>
      {related_gear_html}
    </article>
  </main>
  {_render_payment_dialog(site_config, monetization, prefix="../")}
  {_render_footer(site_config, monetization, updated_th, prefix="../")}
  <script src="../app.js" defer></script>
</body>
</html>
"""
        )
        (tools_dir / f"{slug}.html").write_text(detail_html, encoding="utf-8")

    # 2.5 Programmatic Thai SEO Guides (site/guides/*.html)
    guide_urls = _render_seo_guides(
        public_tools=public_tools,
        site_config=site_config,
        monetization=monetization,
        cat_map=cat_map,
        updated_th=updated_th,
        out_dir=out_dir,
    )
    sitemap_urls.extend(guide_urls)

    # 2.6 Free Interactive Thai Business Web Utilities (site/tools-app/*.html)
    web_tool_urls = render_web_tools(
        site_config=site_config,
        monetization=monetization,
        updated_th=updated_th,
        out_dir=out_dir,
        render_head=_render_head,
        render_nav=_render_nav,
        render_payment_dialog=_render_payment_dialog,
        render_footer=_render_footer,
    )
    sitemap_urls.extend(web_tool_urls)

    # 3. updates.html (Clean public Changelog — hides internal offline builds & budget figures)
    slug_by_name = {t.get("name", ""): t.get("slug", "") for t in public_tools}
    live_runs = [r for r in run_history if r.get("mode") == "live-autonomous"]
    history_cards = []
    for run in reversed(live_runs[-20:]):
        added = run.get("newly_added_names", [])
        if added:
            links = []
            for nm in added:
                sl = slug_by_name.get(nm)
                if sl:
                    links.append(f'<a href="tools/{_esc(sl)}.html">{_esc(nm)}</a>')
                else:
                    links.append(_esc(nm))
            added_html = " · ".join(links)
        else:
            added_html = "ตรวจสอบความพร้อมใช้งานของลิงก์เดิมและอัปเดตข้อมูลเรียบร้อย"
        checked_n = int(run.get("checked_existing", 0))
        history_cards.append(
            f"""<article class="stat-card" style="margin-bottom:12px">
  <div class="badges" style="margin-bottom:6px">
    <span class="tag tag-free">อัปเดตเมื่อ {_esc(format_thai_date(run.get('at')))}</span>
    <span class="tag">รวม {_esc(run.get('total_tools', len(public_tools)))} เครื่องมือ</span>
    <span class="tag">ตรวจลิงก์แล้ว {checked_n} รายการ</span>
  </div>
  <p style="margin:6px 0 0;font-size:0.95rem"><strong>เครื่องมือที่เพิ่มใหม่:</strong> {added_html}</p>
</article>"""
        )
    if not history_cards:
        history_cards.append(
            f'<article class="stat-card"><p style="margin:0">คลังข้อมูลปัจจุบันพร้อมใช้งานแล้ว รวม {len(public_tools)} เครื่องมือที่ตรวจสอบลิงก์เรียบร้อย</p></article>'
        )

    updates_html = (
        _render_head(
            f"บันทึกการอัปเดตเครื่องมือใหม่ | {site_name}",
            "ติดตามรายการเครื่องมือ AI ที่เพิ่มใหม่และการตรวจสอบลิงก์ประจำวันบน ThaiAIHub",
            f"{site_url}/updates.html" if site_url else "updates.html",
            "styles.css",
            og_image_url=og_image_url,
            site_name=site_name,
        )
        + f"""
<body>
  {_render_nav(site_config)}
  <main class="container" style="padding-top:24px">
    <h1>บันทึกการอัปเดตเครื่องมือใหม่ (Changelog)</h1>
    <p style="color:var(--muted)">สรุปรายการเครื่องมือ AI ที่ผ่านการคัดกรองและตรวจสอบลิงก์ทางการในแต่ละรอบการอัปเดตประจำวัน</p>
    {"".join(history_cards)}
  </main>
  {_render_footer(site_config, monetization, updated_th)}
  <script src="app.js" defer></script>
</body>
</html>
"""
    )
    (out_dir / "updates.html").write_text(updates_html, encoding="utf-8")

    # 3.5 privacy.html (Thai PDPA & Meta App Privacy Policy + Data Deletion Instructions)
    privacy_canonical = f"{site_url}/privacy.html" if site_url else "privacy.html"
    acct_name = _esc(lock_cfg.get("account_name_th", ""))
    bank_name = _esc(lock_cfg.get("bank_name_th", ""))
    privacy_html = (
        _render_head(
            f"นโยบายความเป็นส่วนตัว (Privacy Policy & PDPA) | {site_name}",
            f"นโยบายคุ้มครองข้อมูลส่วนบุคคล (PDPA) และคำแนะนำการขอลบข้อมูลของ {site_name}",
            privacy_canonical,
            "styles.css",
            og_image_url=og_image_url,
            site_name=site_name,
        )
        + f"""
<body>
  {_render_nav(site_config)}
  <main class="container" style="padding-top:24px">
    <p><a href="index.html">← กลับหน้าแรก</a></p>
    <article class="detail-wrap">
      <div class="badges" style="margin-bottom:10px">
        <span class="tag tag-free">PDPA Compliant</span>
        <span class="tag">อัปเดตล่าสุด {_esc(updated_th)}</span>
      </div>
      <h1 style="margin:6px 0 12px">นโยบายความเป็นส่วนตัว (Privacy Policy &amp; PDPA)</h1>
      <p style="color:var(--muted)">เว็บไซต์ <strong>{_esc(site_name)}</strong> เคารพความเป็นส่วนตัวของผู้ใช้งานทุกคนตาม พ.ร.บ. คุ้มครองข้อมูลส่วนบุคคล (PDPA) และดำเนินงานด้วยความสุจริต โปร่งใส 100%</p>

      <h2>1. ข้อมูลที่เราเก็บรวบรวม</h2>
      <ul>
        <li><strong>การเข้าชมเว็บไซต์ทั่วไป:</strong> ไม่มีการบังคับสมัครสมาชิก ไม่มีการเก็บคุกกี้ติดตามโฆษณาข้ามเว็บไซต์ และบันทึกเฉพาะค่าธีมสว่าง/มืดในเบราว์เซอร์ของคุณเอง</li>
        <li><strong>การสั่งซื้อชุดคู่มือ Pro Pack หรือบริการติดตั้ง SME:</strong> ระบบจะได้รับเฉพาะอีเมลและภาพหลักฐานการโอนเงิน (สลิป PromptPay) ที่คุณส่งมาด้วยความสมัครใจทางอีเมล <a href="mailto:{email}">{email}</a> เท่านั้น</li>
      </ul>

      <h2>2. วัตถุประสงค์การใช้และการคุ้มครองข้อมูล</h2>
      <ul>
        <li>ใช้เพื่อตรวจสอบยอดชำระเงินเข้าบัญชี <strong>{bank_name} ({acct_name})</strong> และจัดส่งไฟล์ชุดคู่มือดิจิทัลกลับไปยังอีเมลของคุณโดยอัตโนมัติ</li>
        <li><strong>ไม่ขาย ไม่แลกเปลี่ยน และไม่เปิดเผย</strong> อีเมลหรือภาพสลิปของลูกค้าแก่บุคคลภายนอก</li>
        <li>บันทึกตรวจสอบรายการซ้ำ (Ledger) ในระบบจะเก็บเฉพาะค่ารหัสย่อทางคณิตศาสตร์แบบทางเดียว (SHA-256 Hash) เท่านั้น ไม่มีการบันทึกอีเมลจริงหรือภาพสลิปในที่เก็บข้อมูลสาธารณะ</li>
      </ul>

      <h2>3. การเชื่อมต่อกับแพลตฟอร์มภายนอก (Meta / Facebook Page)</h2>
      <p>ระบบอัตโนมัติของ {_esc(site_name)} ใช้ Facebook Graph API เพื่อเผยแพร่บทความรีวิวเครื่องมือ AI และลิงก์ความรู้ไปยังเพจทางการของ {_esc(site_name)} เท่านั้น ไม่มีการดึง เก็บ หรือประมวลผลข้อมูลส่วนตัวของผู้ติดตามเพจ</p>

      <h2>4. นโยบายความสุจริต</h2>
      <p>{_esc(monetization.get("zero_tolerance_policy_th", ""))} และเปิดเผยลิงก์แนะนำ (Affiliate) ทุกจุดอย่างชัดเจน</p>

      <h2>5. สิทธิและวิธีขอลบข้อมูล (Data Deletion Instructions)</h2>
      <p>คุณสามารถขอเข้าถึง แก้ไข หรือลบประวัติอีเมล/สลิปการสั่งซื้อของคุณออกจากกล่องจดหมายของเราได้ทุกเมื่อ โดยส่งอีเมลมาที่ <a href="mailto:{email}?subject=Data%20Deletion%20Request%20-%20ThaiAIHub">{email}</a> พร้อมระบุหัวข้อ <code>Data Deletion Request</code> เราจะดำเนินการลบข้อมูลให้ภายใน 7 วันทำการ</p>

      <hr style="border:none;border-top:1px solid var(--border);margin:24px 0">
      <p style="font-size:0.88rem;color:var(--muted)">
        <strong>English Summary (Privacy Policy &amp; Data Deletion):</strong> {_esc(site_name)} is a public Thai AI software directory. We do not require user accounts or sell personal data. Emails and Thai PromptPay payment slips voluntarily sent to <a href="mailto:{email}">{email}</a> are used strictly to verify orders and deliver digital products. Our Facebook Page automation only publishes editorial AI tool updates to our own official Page and does not collect user data. To request data deletion at any time, email <a href="mailto:{email}?subject=Data%20Deletion%20Request%20-%20ThaiAIHub">{email}</a> with subject "Data Deletion Request" and your request will be fulfilled within 7 business days.
      </p>
    </article>
  </main>
  {_render_footer(site_config, monetization, updated_th)}
  <script src="app.js" defer></script>
</body>
</html>
"""
    )
    (out_dir / "privacy.html").write_text(privacy_html, encoding="utf-8")

    # 4. Machine-readable files: tools.json, sitemap.xml, robots.txt, feed.xml, llms.txt
    (out_dir / "tools.json").write_text(
        json.dumps(
            {
                "site_name": site_name,
                "updated_at": updated_iso,
                "count": len(public_tools),
                "tools": public_tools,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    sitemap_entries = "\n".join(f"  <url><loc>{_esc(u)}</loc></url>" for u in sitemap_urls)
    (out_dir / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{sitemap_entries}\n"
        f"</urlset>\n",
        encoding="utf-8",
    )

    robots_txt = f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n" if site_url else "User-agent: *\nAllow: /\n"
    (out_dir / "robots.txt").write_text(robots_txt, encoding="utf-8")

    rss_items = []
    for t in public_tools[:20]:
        link = f"{site_url}/tools/{t['slug']}.html" if site_url else t["url"]
        rss_items.append(
            f"    <item>\n"
            f"      <title>{_esc(t['name'])} — {_esc(PRICING_LABELS.get(t['pricing_tier'], ''))}</title>\n"
            f"      <link>{_esc(link)}</link>\n"
            f"      <guid>{_esc(link)}</guid>\n"
            f"      <description>{_esc(t.get('tagline_th', ''))}</description>\n"
            f"    </item>"
        )
    (out_dir / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<rss version="2.0">\n'
        f"  <channel>\n"
        f"    <title>{_esc(site_name)}</title>\n"
        f"    <link>{_esc(site_url or 'https://example.com')}</link>\n"
        f"    <description>{_esc(site_config.get('site_description', ''))}</description>\n"
        f"    <language>th</language>\n"
        f"{chr(10).join(rss_items)}\n"
        f"  </channel>\n"
        f"</rss>\n",
        encoding="utf-8",
    )

    llms_lines = [
        f"# {site_name}",
        f"> {site_config.get('site_description', '')}",
        "",
        f"Updated: {updated_iso}",
        f"Total verified tools: {len(public_tools)}",
        "",
        "## Free Thai Business Web Utilities",
        *[
            f"- [{m['title_th']}]({f'{site_url}/tools-app/{m['slug']}.html' if site_url else f'tools-app/{m['slug']}.html'}): {m['description_th']}"
            for m in WEB_TOOLS_META
        ],
        "",
        "## Thai Comparison Guides",
    ]
    for g in SEO_GUIDES:
        g_url = f"{site_url}/guides/{g['slug']}.html" if site_url else f"guides/{g['slug']}.html"
        llms_lines.append(f"- [{g['title_th']}]({g_url}): {g['description_th']}")
    llms_lines.extend(["", "## Verified Tools"])
    for t in public_tools:
        llms_lines.append(
            f"- [{t['name']}]({t['url']}) ({PRICING_LABELS.get(t['pricing_tier'], '')}): {t.get('tagline_th', '')}"
        )
    (out_dir / "llms.txt").write_text("\n".join(llms_lines) + "\n", encoding="utf-8")

    return {
        "site_dir": str(out_dir),
        "published_tools": len(public_tools),
        "seo_guides_generated": len(SEO_GUIDES) + 1,
        "web_utilities_generated": len(WEB_TOOLS_META) + 1,
        "pages_generated": len(public_tools) + len(SEO_GUIDES) + len(WEB_TOOLS_META) + 5,
    }
