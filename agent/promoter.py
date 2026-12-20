from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from agent.ethics import check_text_policy, check_tool_record_policy
from agent.exporter import PRICING_LABELS
from agent.utils import (
    DATA_DIR,
    EXPORTS_DIR,
    USER_AGENT,
    format_thai_date,
    iso_now_bkk,
    load_json,
    now_bkk,
    save_json,
)

DAY_THEMES_TH = [
    ("วันจันทร์ — เครื่องมือลดเวลาทำงานออฟฟิศ", ("writing", "research")),
    ("วันอังคาร — ระบบอัตโนมัติทำงานแทนคน (Automation)", ("automation", "business")),
    ("วันพุธ — ซอฟต์แวร์ฟรี 100% & Open-Source ประหยัดงบ", ("opensource", "coding")),
    ("วันพฤหัสบดี — ออกแบบกราฟิกและทำสไลด์ไวขึ้น 5 เท่า", ("design", "writing")),
    ("วันศุกร์ — รวมเครื่องมือช่วยทำธุรกิจและสร้างรายได้สุจริต", ("business", "automation")),
    ("วันเสาร์ — เครื่องมือค้นคว้าและเรียนรู้ทักษะใหม่", ("research", "opensource")),
    ("วันอาทิตย์ — สรุปเครื่องมือ AI คุ้มค่าประจำสัปดาห์", ("writing", "research", "automation", "opensource")),
]


def _pick_daily_spotlight(
    tools: list[dict[str, Any]], newly_added: list[dict[str, Any]], count: int = 3
) -> tuple[str, list[dict[str, Any]]]:
    safe_tools = [
        t for t in tools
        if t.get("verified_status") not in ("unreachable", "blocked_policy")
        and check_tool_record_policy(t).accepted
    ]
    weekday = now_bkk().weekday()  # 0=Mon .. 6=Sun
    day_of_year = now_bkk().timetuple().tm_yday
    theme_title, preferred_cats = DAY_THEMES_TH[weekday]

    picked: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    # Priority 1: Newly discovered verified tools from today's run
    for t in newly_added:
        if t.get("slug") not in seen_slugs and check_tool_record_policy(t).accepted:
            picked.append(t)
            seen_slugs.add(t["slug"])
            if len(picked) >= count:
                return f"อัปเดตเครื่องมือใหม่ประจำวัน — {theme_title}", picked

    # Priority 2: Rotate among theme-matching tools so daily posts stay varied & non-repetitive
    themed = [t for t in safe_tools if t.get("category") in preferred_cats and t.get("slug") not in seen_slugs]
    themed.sort(key=lambda x: (-float(x.get("value_score", 0)), x.get("slug", "")))
    if themed:
        offset = day_of_year % len(themed)
        rotated = themed[offset:] + themed[:offset]
        for t in rotated:
            picked.append(t)
            seen_slugs.add(t["slug"])
            if len(picked) >= count:
                return theme_title, picked

    # Priority 3: Fill remaining from highest-value tools
    rest = [t for t in safe_tools if t.get("slug") not in seen_slugs]
    rest.sort(key=lambda x: (-float(x.get("value_score", 0)), x.get("slug", "")))
    for t in rest:
        picked.append(t)
        seen_slugs.add(t["slug"])
        if len(picked) >= count:
            break

    return theme_title, picked


def _safe_join_url(base: str, path: str) -> str:
    clean_base = (base or "").rstrip("/")
    clean_path = path.lstrip("/")
    return f"{clean_base}/{clean_path}" if clean_base else clean_path


def build_promo_bundle(
    tools: list[dict[str, Any]],
    newly_added: list[dict[str, Any]],
    site_config: dict[str, Any],
    monetization: dict[str, Any],
    exports_dir: Path | None = None,
) -> dict[str, Any]:
    """Generate channel-specific, non-spam Thai promotion assets automatically on every run."""
    out_dir = (exports_dir or EXPORTS_DIR) / "promo"
    out_dir.mkdir(parents=True, exist_ok=True)

    site_name = site_config.get("site_name", "ThaiAIHub")
    site_url = site_config.get("site_url", "").rstrip("/")
    pro_price = (monetization.get("digital_product") or {}).get("price_thb", 89)
    updated_th = format_thai_date()
    today_dt = now_bkk()
    today_str = today_dt.strftime("%Y-%m-%d")
    fb_image_url = (
        _safe_join_url(site_url, f"assets/cards/day-{today_dt.weekday()}.png")
        if site_url.startswith("https://")
        else ""
    )

    theme_title, spotlight = _pick_daily_spotlight(tools, newly_added, count=3)
    if not spotlight:
        return {"generated": False, "files": {}, "reason": "ไม่มีเครื่องมือที่ผ่านเกณฑ์สำหรับสร้างคอนเทนต์"}

    lead = spotlight[0]
    lead_tier = PRICING_LABELS.get(lead.get("pricing_tier", ""), "")
    lead_url = _safe_join_url(site_url, f"tools/{lead['slug']}.html")
    guide_url = _safe_join_url(site_url, "guides/free-ai-tools-thailand.html")
    profit_tool_url = _safe_join_url(site_url, "tools-app/profit-calculator.html")
    quote_tool_url = _safe_join_url(site_url, "tools-app/quotation-maker.html")
    tax_tool_url = _safe_join_url(site_url, "tools-app/tax-baht-text.html")
    tools_hub_url = _safe_join_url(site_url, "tools-app/index.html")

    # 1. Facebook Page / Group Post (Algorithm-safe: NO link in main caption, link in First Comment!)
    fb_items = []
    carousel_slides = [
        f"สไลด์ 1 (ปก): {theme_title}\nคัดมาแล้ว {len(spotlight)} ตัวที่ใช้งานได้จริง บอกทั้งข้อดีและข้อจำกัดตรงไปตรงมา",
    ]
    for idx, t in enumerate(spotlight, 1):
        tier = PRICING_LABELS.get(t.get("pricing_tier", ""), "")
        pro_1 = (t.get("pros_th") or ["ใช้งานได้จริง"])[0]
        con_1 = (t.get("cons_th") or ["ควรตรวจสอบเงื่อนไขล่าสุดที่เว็บทางการ"])[0]
        fb_items.append(
            f"{idx}) {t['name']} ({tier})\n"
            f"   ✅ เด่น: {pro_1}\n"
            f"   ⚠️ ข้อควรรู้: {con_1}\n"
            f"   👤 เหมาะกับ: {t.get('best_for_th', '-')}"
        )
        carousel_slides.append(
            f"สไลด์ {idx + 1}: {t['name']} ({tier})\n"
            f"• ทำอะไรได้: {t.get('tagline_th', '')}\n"
            f"• จุดเด่น: {pro_1}\n"
            f"• ข้อจำกัดจริง: {con_1}"
        )
    carousel_slides.append(
        f"สไลด์ {len(spotlight) + 2} (ปิดท้าย): อยากได้ตารางเปรียบเทียบครบทั้ง {len(tools)} ตัว + ชุด Prompt ภาษาไทย?\n"
        f"ดูเว็บฟรี + โหลดตัวอย่าง CSV ฟรีได้ที่ลิงก์ในคอมเมนต์แรก ({site_name})"
    )

    weekday = today_dt.weekday()
    if weekday == 0:
        fb_image_url = _safe_join_url(site_url, "assets/cards/utility-profit.png") if site_url.startswith("https://") else ""
        fb_caption = (
            "🔥 แม่ค้าออนไลน์รู้ไหม? ขายบน Shopee / Lazada / TikTok ถ้าไม่บวกเพิ่ม ~30% จากราคาขายตรง โอกาสขายดีแต่เข้าเนื้อสูงมาก!\n\n"
            "ลองเช็กกำไรสุทธิจริงก่อนตั้งราคาขายด้วยเครื่องคำนวณฟรี 100% (ไม่ต้องล็อกอิน):\n"
            "✅ มีโหมดบวกเพิ่ม +30% จากราคาขายปกติให้อัตโนมัติทันที\n"
            "✅ หักครบทั้งค่าคอม GP + ค่าธุรกรรม + ส่งฟรี/โค้ด + คอมนายหน้า Affiliate + VAT 7% บนค่าธรรมเนียม\n"
            "✅ คำนวณราคาจุดคุ้มทุน + ROAS ขั้นต่ำและงบแอดสูงสุดต่อออเดอร์\n"
            "✅ เทียบกำไร Shopee vs Lazada vs TikTok Shop ข้างกันอัตโนมัติ + ส่งออก CSV ได้เลย\n\n"
            "💬 ปกติร้านคุณบวกราคาขายบนแพลตฟอร์มเพิ่มกี่ % กันบ้าง คอมเมนต์แชร์กันได้ครับ!\n"
            "(แปะลิงก์เครื่องมือคำนวณฟรีไว้ให้ในคอมเมนต์แรกนะครับ 👇)\n\n"
            f"#แม่ค้าออนไลน์ #ขายของออนไลน์ #Shopee #Lazada #TikTokShop #คำนวณกำไร #{site_name}"
        )
        fb_first_comment = (
            f"🧮 เปิดใช้งานเครื่องคำนวณกำไร Shopee / Lazada / TikTok Shop ฟรี 100%:\n{profit_tool_url}\n\n"
            f"🧰 เครื่องมือฟรีทั้งหมด (ใบเสนอราคา PDF / คำนวณ VAT 7%):\n{tools_hub_url}\n\n"
            f"📦 ถ้าอยากได้ไฟล์ Excel แท้ (.xlsx) บันทึกหลาย SKU + บัญชีรายรับรายจ่าย + โค้ดแจ้งเตือนสต็อก ดูชุด Pro Pack ({pro_price}฿) ได้ที่หน้าเว็บครับ"
        )
    elif weekday == 2:
        fb_image_url = _safe_join_url(site_url, "assets/cards/utility-quote.png") if site_url.startswith("https://") else ""
        fb_caption = (
            "📄 ฟรีแลนซ์ & เจ้าของร้านเล็ก เลิกเสียเวลานั่งจัดหน้า Word ทำใบเสนอราคา!\n\n"
            "แจกฟรีตัวสร้างใบเสนอราคา / ใบแจ้งหนี้ / ใบเสร็จรับเงิน PDF ภาษาไทย (ฟรี 100% ไม่มีลายน้ำ):\n"
            "✅ กดพิมพ์ออกเป็นไฟล์ A4 PDF สวยคมส่งลูกค้าทาง LINE/Email ได้ทันที\n"
            "✅ คำนวณ VAT 7% และหักภาษี ณ ที่จ่าย 3% อัตโนมัติ\n"
            "✅ แปลงยอดเงินเป็นคำอ่านภาษาไทย ('บาทถ้วน') ให้เองไม่ผิดหลัก\n"
            "✅ แนบรูป QR PromptPay ของร้านคุณลงท้ายบิลได้ (ข้อมูลอยู่เฉพาะบนเครื่องคุณ 100%)\n\n"
            "💬 เซฟโพสต์นี้เก็บไว้ใช้ตอนออกบิลให้ลูกค้าได้เลยครับ ใครอยากให้เพิ่มเอกสารแบบไหนคอมเมนต์บอกได้!\n"
            "(ลิงก์เปิดใช้งานฟรีอยู่ในคอมเมนต์แรกนะครับ 👇)\n\n"
            f"#ฟรีแลนซ์ #ใบเสนอราคา #ใบแจ้งหนี้ #SMEไทย #เครื่องมือฟรี #{site_name}"
        )
        fb_first_comment = (
            f"📄 เปิดใช้งานตัวสร้างใบเสนอราคา / ใบแจ้งหนี้ PDF ฟรี 100%:\n{quote_tool_url}\n\n"
            f"🧾 เครื่องคำนวณ VAT 7% / หัก ณ ที่จ่าย 3% & แปลงบาทถ้วน:\n{tax_tool_url}\n\n"
            f"📦 ต้องการไฟล์ Excel (.xlsx) แก้ไขได้ + สคริปต์แจ้งเตือนยอดขาย ดูชุด Pro Pack ({pro_price}฿) บนหน้าเว็บได้เลยครับ"
        )
    elif weekday == 4:
        fb_image_url = _safe_join_url(site_url, "assets/cards/utility-tax.png") if site_url.startswith("https://") else ""
        fb_caption = (
            "🧾 ฟรีแลนซ์และฝ่ายบัญชีเซฟเก็บไว้เลย! ถอด VAT 7% + หัก ณ ที่จ่าย 3% + แปลง 'บาทถ้วน' จบใน 3 วิ\n\n"
            "เครื่องมือฟรีบนเว็บ (ไม่ต้องโหลดแอป ไม่ต้องสมัครสมาชิก):\n"
            "✅ เลือกได้ทั้ง 'ราคายังไม่รวม VAT' หรือ 'ราคารวม VAT 7% แล้ว'\n"
            "✅ คำนวณหัก ณ ที่จ่าย 1% / 2% / 3% / 5% จากฐานก่อน VAT อย่างถูกต้อง\n"
            "✅ แสดงยอดโอนสุทธิจริง + แปลงคำอ่านภาษาไทย ('...บาทถ้วน') กดก๊อปวางได้ในคลิกเดียว\n\n"
            "💬 เคยสับสนเรื่องคิดหัก ณ ที่จ่าย 3% จากยอดก่อนหรือหลัง VAT กันไหมครับ?\n"
            "(ลิงก์เครื่องมือฟรี + ตัวสร้างใบเสนอราคา PDF อยู่ในคอมเมนต์แรกครับ 👇)\n\n"
            f"#ภาษีหักณที่จ่าย #คำนวณVAT #บาทถ้วน #ฟรีแลนซ์ไทย #บัญชีSME #{site_name}"
        )
        fb_first_comment = (
            f"🧾 เปิดใช้งานเครื่องคำนวณ VAT 7% / หัก ณ ที่จ่าย 3% & แปลงบาทถ้วนฟรี:\n{tax_tool_url}\n\n"
            f"🧮 เครื่องคำนวณกำไร Shopee/Lazada/TikTok + สร้างใบเสนอราคา PDF ฟรี:\n{tools_hub_url}\n\n"
            f"📦 ชุดไฟล์ Excel แท้ (.xlsx) + Google Apps Script แจ้งเตือนสต็อก/ยอดขาย ({pro_price}฿) ดูรายละเอียดที่หน้าเว็บได้เลยครับ"
        )
    else:
        fb_caption = (
            f"📌 {theme_title}\n"
            f"สรุป {len(spotlight)} เครื่องมือ AI ช่วยทำงานแบบไม่อวย บอกทั้งข้อดีและข้อจำกัดก่อนตัดสินใจใช้:\n\n"
            + "\n\n".join(fb_items)
            + "\n\n"
            f"💬 ปกติคุณใช้ตัวไหนช่วยลดเวลางานอยู่บ้าง คอมเมนต์แลกเปลี่ยนกันได้ครับ\n"
            f"(แปะลิงก์รวมทั้ง {len(tools)} เครื่องมือ + เครื่องมือคำนวณกำไร/ใบเสนอราคา PDF ฟรีในคอมเมนต์แรกนะครับ 👇)\n\n"
            f"#เครื่องมือAI #AIช่วยทำงาน #ลดเวลางาน #เทคโนโลยีเพื่อธุรกิจ #{site_name}"
        )
        fb_first_comment = (
            f"🔗 ดูรีวิวเต็มและกรองตามหมวดหมู่ฟรีทั้ง {len(tools)} เครื่องมือได้ที่:\n"
            f"{site_url}\n\n"
            f"🧰 เครื่องมือฟรีสำหรับแม่ค้าออนไลน์ & ฟรีแลนซ์ (คำนวณกำไร Shopee/Lazada + ใบเสนอราคา PDF):\n"
            f"{tools_hub_url}\n\n"
            f"📘 คู่มือรวมเครื่องมือ AI ฟรี 100%:\n"
            f"{guide_url}"
        )

    fb_md = (
        f"# ชุดโพสต์ Facebook / Facebook Group ({today_str})\n"
        f"> เทคนิคเพิ่มการมองเห็น: **ห้ามใส่ลิงก์ในแคปชันหลัก** ให้คัดลอกข้อความหลักโพสต์ก่อน แล้วค่อยวางลิงก์ในคอมเมนต์แรกครับ\n\n"
        f"## ข้อความโพสต์หลัก (Copy โพสต์ได้เลย)\n\n{fb_caption}\n\n"
        f"---\n\n## คอมเมนต์แรก (ใส่ลิงก์ตรงนี้)\n\n{fb_first_comment}\n\n"
        f"---\n\n## ข้อความสำหรับทำสไลด์ภาพ Carousel ใน Canva (5 สไลด์)\n\n"
        + "\n\n".join(carousel_slides)
        + "\n"
    )

    # 2. TikTok / Instagram Reels / YouTube Shorts 40-second Script
    lead_pro = (lead.get("pros_th") or ["ช่วยลดเวลาทำงาน"])[0]
    lead_con = (lead.get("cons_th") or ["ต้องตรวจสอบข้อจำกัดแพ็กเกจฟรีก่อน"])[0]
    tiktok_md = f"""# สคริปต์คลิปสั้น TikTok / Reels / YouTube Shorts (35–45 วินาที)
วันที่สร้าง: {updated_th}
เครื่องมือเด่นวันนี้: **{lead['name']}** ({lead_tier})

---

## [0–3 วินาที] Hook (หยุดนิ้วคนดู)
> "ใครทำงานกับเอกสารหรืองานซ้ำ ๆ ทุกวัน แต่ยังเสียเวลาทำมืออยู่ ลองดู **{lead['name']}** ตัวนี้ครับ — {lead_tier} แต่ผมจะบอกทั้งข้อดีและข้อเสียให้จบใน 40 วิ"

## [4–18 วินาที] ปัญหา & วิธีใช้จริง (เปิดหน้าจอเว็บ {lead['url']} ประกอบ)
> "{lead.get('tagline_th', '')} จุดที่คุ้มมากคือ {lead_pro} เหมาะมากสำหรับ {lead.get('best_for_th', 'คนทำงานทั่วไป')}"

## [19–30 วินาที] บอกข้อจำกัดอย่างตรงไปตรงมา (สร้างความน่าเชื่อถือ)
> "แต่ข้อควรรู้ก่อนใช้คือ {lead_con} เพราะฉะนั้นให้เช็กเงื่อนไข {lead.get('pricing_note_th', 'ที่เว็บทางการ')} ให้เหมาะกับงานตัวเองก่อนนะครับ"

## [31–42 วินาที] Call-to-Action (ดึงคนเข้าเว็บ & โหลดฟรี)
> "ผมรวมเครื่องมือ AI สุจริตที่ตรวจลิงก์แล้วกว่า {len(tools)} ตัว พร้อมตารางเทียบข้อดี-ข้อเสียและไฟล์ CSV ตัวอย่างฟรีไว้ที่ **{site_name}** กดลิงก์ที่หน้าโปรไฟล์เข้าไปค้นหาได้เลยครับ"

---
**แคปชันสั้น:** รีวิวตรงไปตรงมา {lead['name']} ({lead_tier}) ดีจริงไหม มีข้อจำกัดอะไร? รวมเครื่องมือ AI คัดกรองแล้วที่ลิงก์หน้าโปรไฟล์ #AIฟรี #เครื่องมือAI #ทริคทำงาน #รีวิวซอฟต์แวร์
"""

    # 3. Blockdit / Medium Thailand SEO Article
    article_sections = []
    for idx, t in enumerate(spotlight, 1):
        pros_md = "\n".join(f"- {p}" for p in t.get("pros_th", []))
        cons_md = "\n".join(f"- {c}" for c in t.get("cons_th", []))
        tool_page_url = _safe_join_url(site_url, f"tools/{t['slug']}.html")
        article_sections.append(
            f"## {idx}. {t['name']} ({PRICING_LABELS.get(t.get('pricing_tier', ''), '')})\n"
            f"**สรุปสั้น:** {t.get('tagline_th', '')}\n\n"
            f"{t.get('summary_th', '')}\n\n"
            f"**จุดเด่นที่ใช้งานได้จริง:**\n{pros_md}\n\n"
            f"**ข้อจำกัดที่ควรรู้ก่อนใช้:**\n{cons_md}\n\n"
            f"**เงื่อนไขราคา:** {t.get('pricing_note_th', '')}\n"
            f"**ดูรายละเอียดเพิ่มเติม:** {tool_page_url}\n"
        )

    blockdit_md = (
        f"# {theme_title}: คัด {len(spotlight)} เครื่องมือ AI คุ้มค่าสำหรับคนไทย (อัปเดต {today_str})\n\n"
        f"ทุกวันนี้มีเครื่องมือ AI ออกใหม่แทบทุกวัน แต่หลายตัวโฆษณาเกินจริงหรือคิดค่าบริการแพงโดยไม่จำเป็น "
        f"บทความนี้คัดเฉพาะเครื่องมือที่ตรวจสอบลิงก์ทางการแล้ว โดยยึดหลัก **บอกทั้งข้อดีและข้อจำกัดตามจริง** เพื่อช่วยให้คนทำงานและเจ้าของธุรกิจไทยเลือกใช้ได้คุ้มค่าที่สุดครับ\n\n"
        + "\n".join(article_sections)
        + "\n---\n\n"
        f"## สรุป: เลือกตัวไหนดี?\n"
        f"หากยังไม่แน่ใจว่าจะเริ่มจากตัวไหน แนะนำให้ลองจากตัวที่มีแพ็กเกจฟรีหรือ Open-Source ก่อนเสมอ เพื่อทดสอบว่าเข้ากับงานประจำของคุณจริงหรือไม่\n\n"
        f"คุณสามารถค้นหาและเปรียบเทียบเครื่องมือทั้งหมด {len(tools)} รายการ พร้อมดาวน์โหลดไฟล์ตัวอย่าง CSV ฟรีได้ที่ [{site_name}]({site_url})\n"
        f"*(นโยบายความโปร่งใส: คัดเฉพาะซอฟต์แวร์ถูกกฎหมายและสุจริต 100% และติดป้ายชัดเจนหากมีลิงก์ Affiliate)*\n"
    )

    # 4. X (Twitter) / Threads 5-part Thread
    thread_parts = [
        f"1/{len(spotlight) + 2} 🧵 {theme_title}\nคัด {len(spotlight)} เครื่องมือ AI ที่ใช้งานได้จริง + บอกข้อจำกัดตรง ๆ แบบไม่อวย (อัปเดต {today_str}) 👇",
    ]
    for idx, t in enumerate(spotlight, 1):
        tier = PRICING_LABELS.get(t.get("pricing_tier", ""), "")
        con_1 = (t.get("cons_th") or ["เช็กเงื่อนไขล่าสุดที่เว็บทางการ"])[0]
        tool_page_url = _safe_join_url(site_url, f"tools/{t['slug']}.html")
        thread_parts.append(
            f"{idx + 1}/{len(spotlight) + 2} **{t['name']}** ({tier})\n"
            f"• {t.get('tagline_th', '')}\n"
            f"• ข้อควรรู้: {con_1}\n"
            f"• รายละเอียด: {tool_page_url}"
        )
    thread_parts.append(
        f"{len(spotlight) + 2}/{len(spotlight) + 2} รวมทั้งหมด {len(tools)} เครื่องมือที่ระบบตรวจลิงก์ให้อัตโนมัติทุกวัน + โหลดตัวอย่าง CSV ฟรีได้ที่:\n{site_url}"
    )
    x_md = "# เธรดสำหรับ X (Twitter) / Threads\n\n" + "\n\n---\n\n".join(thread_parts) + "\n"

    # 5. Weekly 7-Day Organic Promotion Calendar
    calendar_lines = [
        f"# ตารางแผนโปรโมทประจำสัปดาห์อัตโนมัติ ({site_name})",
        f"อัปเดตเมื่อ: {updated_th}",
        "",
        "| วัน | ธีมคอนเทนต์ | ช่องทางหลักที่แนะนำ | เป้าหมายรายได้ |",
        "|---|---|---|---|",
        "| จันทร์ | เครื่องมือลดเวลาออฟฟิศ/เอกสาร | Facebook Page + กลุ่มสายทำงาน (ลิงก์ในคอมเมนต์แรก) | ทราฟฟิกเข้าเว็บ + โหลด CSV ฟรี |",
        "| อังคาร | ระบบ Automation ลดต้นทุน SME | Blockdit / LinkedIn บทความยาว | Affiliate (Make/Notion) + Pro Pack 89฿ |",
        "| พุธ | เครื่องมือฟรี 100% & Open-Source | TikTok / Reels คลิปสั้น 40 วิ | เพิ่มผู้ติดตามเร็วสุด (0 บาท) |",
        "| พฤหัสบดี | AI ทำสไลด์ & ออกแบบกราฟิก | สไลด์ Carousel 5 ภาพ (Facebook/IG) | Affiliate (Canva/Gamma) |",
        "| ศุกร์ | รวมชุด Prompt & วิธีใช้งานจริง | LINE OA / Telegram / X Thread | ปิดยอด Pro Pack (89฿ PromptPay) |",
        "| เสาร์ | เปรียบเทียบ 2 เครื่องมือยอดฮิต | Pantip / Facebook Group (ตอบคำถามจริง ไม่สแปม) | ความน่าเชื่อถือ + SEO ระยะยาว |",
        "| อาทิตย์ | สรุปเครื่องมือใหม่ที่ Agent เจอสัปดาห์นี้ | Newsletter / Telegram Channel / RSS | สะสมคนอ่านประจำ & สปอนเซอร์ 490฿/เดือน |",
    ]
    calendar_md = "\n".join(calendar_lines) + "\n"

    # Mandatory zero-tolerance policy check on ALL generated promotion copy before writing!
    all_generated_texts = {
        "facebook": fb_md,
        "tiktok": tiktok_md,
        "blockdit": blockdit_md,
        "x_threads": x_md,
        "calendar": calendar_md,
    }
    for key, text in all_generated_texts.items():
        pol = check_text_policy(text)
        if not pol.accepted:
            raise ValueError(f"คอนเทนต์โปรโมท ({key}) ไม่ผ่านนโยบายความสุจริต/ห้ามเว็บพนัน: {pol.reason}")

    paths = {
        "facebook": out_dir / "facebook-post.md",
        "tiktok": out_dir / "tiktok-reels-script.md",
        "blockdit": out_dir / "blockdit-article.md",
        "x_threads": out_dir / "x-threads.md",
        "calendar": out_dir / "weekly-campaign-calendar.md",
    }
    for key, path in paths.items():
        path.write_text(all_generated_texts[key], encoding="utf-8")

    # Compact broadcast message for automated push channels (Telegram Channel / FB Page / Webhook)
    broadcast_text = (
        f"✨ {theme_title}\n\n"
        f"แนะนำวันนี้: {lead['name']} ({lead_tier})\n"
        f"• {lead.get('tagline_th', '')}\n"
        f"• ข้อควรรู้: {lead_con}\n\n"
        f"ดูรายละเอียด + รวม {len(tools)} เครื่องมือ AI คัดกรองแล้วฟรี:\n{lead_url}"
    )

    return {
        "generated": True,
        "date": today_str,
        "theme": theme_title,
        "lead_slug": lead["slug"],
        "files": {k: str(v) for k, v in paths.items()},
        "fb_caption": fb_caption,
        "fb_first_comment": fb_first_comment,
        "fb_image_url": fb_image_url,
        "broadcast_text": broadcast_text,
        "lead_url": lead_url,
    }


def _http_post_json(url: str, payload: dict[str, Any], timeout: int = 12) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": raw}


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> dict[str, Any]:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": raw}


def _http_post_form(url: str, fields: dict[str, str], timeout: int = 12) -> dict[str, Any]:
    encoded = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded,
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": raw}


def _extract_http_error_detail(exc: urllib.error.HTTPError) -> str:
    """Safely extract API error message without exposing access tokens."""
    detail = f"HTTP {exc.code}"
    try:
        raw = exc.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            err = parsed.get("error")
            if isinstance(err, dict):
                code = err.get("code")
                subcode = err.get("error_subcode")
                msg = str(err.get("message") or "").strip()
                parts = [f"HTTP {exc.code}"]
                if code is not None:
                    parts.append(f"code={code}" + (f"/{subcode}" if subcode is not None else ""))
                if msg:
                    parts.append(msg[:220])
                return " | ".join(parts)
            desc = str(parsed.get("description") or parsed.get("message") or "").strip()
            if desc:
                return f"HTTP {exc.code} | {desc[:220]}"
    except Exception:
        pass
    return detail


def _resolve_facebook_page_target(
    fb_page_id: str,
    fb_token: str,
) -> tuple[str, str, str, str | None]:
    """Resolve the real Facebook Page ID and Page Access Token safely.

    Handles both:
    - Page Access Token (auto-reads real Page ID via /me even if FB_PAGE_ID was a profile/global ID)
    - User Access Token (auto-resolves managed Page ID & Page Access Token via /me/accounts)
    """
    auth_headers = {"Authorization": f"Bearer {fb_token}"}
    try:
        me_resp = _http_get_json(
            "https://graph.facebook.com/v21.0/me?fields=id,name&metadata=1",
            headers=auth_headers,
        )
    except urllib.error.HTTPError as exc:
        return ("", "", "", f"ตรวจสอบ Facebook Token ไม่สำเร็จ: {_extract_http_error_detail(exc)}")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return ("", "", "", f"เชื่อมต่อ Facebook Graph API ไม่สำเร็จ: {exc}")

    me_id = str(me_resp.get("id") or "").strip()
    me_name = str(me_resp.get("name") or "").strip()
    node_type = str(((me_resp.get("metadata") or {}).get("type")) or "").strip().lower()

    # Case 1: Already a valid Facebook Page Access Token -> use its own Page ID directly!
    if node_type == "page" and me_id:
        return (me_id, fb_token, me_name or me_id, None)

    # Case 2: User Access Token (or unknown type) -> inspect managed Pages via /me/accounts
    try:
        acct_resp = _http_get_json(
            "https://graph.facebook.com/v21.0/me/accounts?fields=id,name,access_token",
            headers=auth_headers,
        )
    except urllib.error.HTTPError as exc:
        # If /me returned a valid ID without metadata and /accounts isn't supported on that node,
        # it may be a Page token whose metadata wasn't returned.
        if node_type != "user" and me_id:
            return (me_id, fb_token, me_name or me_id, None)
        return (
            "",
            "",
            "",
            f"Token นี้เป็น User Token ({me_name or 'user'}) และอ่านรายชื่อเพจไม่สำเร็จ: {_extract_http_error_detail(exc)} — กรุณาเพิ่มสิทธิ์ pages_show_list แล้วกด Get Page Access Token",
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return ("", "", "", f"อ่านรายชื่อ Facebook Page ไม่สำเร็จ: {exc}")

    raw_accounts = acct_resp.get("data") or []
    pages = [
        {
            "id": str(item.get("id") or "").strip(),
            "name": str(item.get("name") or "").strip(),
            "access_token": str(item.get("access_token") or "").strip(),
        }
        for item in raw_accounts
        if isinstance(item, dict) and item.get("id") and item.get("access_token")
    ]

    if not pages:
        return (
            "",
            "",
            "",
            f"Token ที่ใส่เป็นบัญชีผู้ใช้ ({me_name or 'user'}) และไม่พบ Facebook Page ที่ได้รับสิทธิ์ (0 เพจ) — กรุณาสร้าง Facebook Page หรือใน Graph API Explorer กด Get Page Access Token + ติ๊กเลือกเพจ + เพิ่มสิทธิ์ pages_show_list, pages_manage_posts, pages_read_engagement แล้วเลือกชื่อเพจในช่อง User or Page",
        )

    cleaned_match = re.search(r"\b(\d{6,25})\b", fb_page_id or "")
    wanted_id = cleaned_match.group(1) if cleaned_match else (fb_page_id or "").strip()

    if wanted_id:
        for page in pages:
            if page["id"] == wanted_id:
                return (page["id"], page["access_token"], page["name"] or page["id"], None)

    if len(pages) == 1:
        only = pages[0]
        return (only["id"], only["access_token"], only["name"] or only["id"], None)

    ai_matches = [p for p in pages if "thaiai" in p["name"].lower() or "ai" in p["name"].lower()]
    if len(ai_matches) == 1:
        chosen = ai_matches[0]
        return (chosen["id"], chosen["access_token"], chosen["name"] or chosen["id"], None)

    page_summary = ", ".join(f"{p['name']} (ID: {p['id']})" for p in pages[:5])
    return (
        "",
        "",
        "",
        f"พบหลาย Facebook Page ในบัญชีนี้ กรุณาอัปเดต FB_PAGE_ID ให้ตรงกับเพจที่ต้องการ: {page_summary}",
    )


def publish_auto_promotions(
    promo_bundle: dict[str, Any],
    data_dir: Path = DATA_DIR,
) -> list[str]:
    """Autonomously distribute at most 1 verified daily promo post to configured official channels."""
    if not promo_bundle.get("generated"):
        return []

    broadcast = str(promo_bundle.get("broadcast_text") or "")
    fb_caption = str(promo_bundle.get("fb_caption") or "")
    fb_comment = str(promo_bundle.get("fb_first_comment") or "")
    fb_image_url = str(promo_bundle.get("fb_image_url") or "").strip()

    # Re-verify zero-tolerance policy right before any outbound API call
    for txt in (broadcast, fb_caption, fb_comment):
        if not check_text_policy(txt).accepted:
            return ["ยกเลิกการโพสต์อัตโนมัติเนื่องจากไม่ผ่านนโยบายความสุจริต"]

    state_path = data_dir / "promo_state.json"
    state = load_json(state_path, default={})
    if not isinstance(state, dict):
        state = {}

    today = str(promo_bundle.get("date") or now_bkk().strftime("%Y-%m-%d"))
    content_hash = hashlib.sha256(broadcast.encode("utf-8")).hexdigest()[:16]

    # Anti-spam guard: never publish more than once per calendar day!
    if state.get("last_published_date") == today:
        return ["ข้ามการโพสต์อัตโนมัติ (วันนี้โพสต์ครบโควต้า 1 ครั้ง/วันแล้ว เพื่อป้องกันสแปม)"]

    logs: list[str] = []
    published_any = False

    # 1. Telegram Public Channel (100% free & autonomous!)
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_channel = os.environ.get("TELEGRAM_CHANNEL_ID", "").strip()
    if tg_token and tg_channel:
        try:
            _http_post_json(
                f"https://api.telegram.org/bot{tg_token}/sendMessage",
                {"chat_id": tg_channel, "text": broadcast, "disable_web_page_preview": False},
            )
            logs.append("เผยแพร่โพสต์อัตโนมัติไป Telegram Channel สำเร็จ")
            published_any = True
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logs.append(f"โพสต์ Telegram Channel ไม่สำเร็จ: {exc}")

    # 2. Official Facebook Page Graph API (Posts caption + puts link in First Comment!)
    fb_page_id = os.environ.get("FB_PAGE_ID", "").strip()
    fb_token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip()
    if fb_token:
        target_page_id, target_fb_token, page_label, resolve_err = _resolve_facebook_page_target(
            fb_page_id=fb_page_id,
            fb_token=fb_token,
        )
        if resolve_err:
            logs.append(f"โพสต์ Facebook Page ไม่สำเร็จ: {resolve_err}")
        else:
            try:
                post_id = ""
                used_photo = False
                if fb_image_url.startswith("https://"):
                    try:
                        photo_resp = _http_post_form(
                            f"https://graph.facebook.com/v21.0/{target_page_id}/photos",
                            {
                                "url": fb_image_url,
                                "caption": fb_caption,
                                "published": "true",
                                "access_token": target_fb_token,
                            },
                        )
                        post_id = str(photo_resp.get("post_id") or photo_resp.get("id") or "").strip()
                        used_photo = bool(post_id)
                    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
                        used_photo = False
                if not used_photo:
                    post_resp = _http_post_form(
                        f"https://graph.facebook.com/v21.0/{target_page_id}/feed",
                        {"message": fb_caption, "access_token": target_fb_token},
                    )
                    post_id = str(post_resp.get("id") or "").strip()
                published_any = True
                post_kind = "โพสต์ภาพ" if used_photo else "โพสต์"
                if post_id and fb_comment:
                    try:
                        _http_post_form(
                            f"https://graph.facebook.com/v21.0/{post_id}/comments",
                            {"message": fb_comment, "access_token": target_fb_token},
                        )
                        logs.append(
                            f"เผยแพร่{post_kind} + คอมเมนต์แรกลิงก์บน Facebook Page '{page_label}' อัตโนมัติสำเร็จ (post_id={post_id})"
                        )
                    except urllib.error.HTTPError as exc:
                        logs.append(
                            f"เผยแพร่{post_kind}บน Facebook Page '{page_label}' สำเร็จ (post_id={post_id}) แต่คอมเมนต์แรกลิงก์ไม่สำเร็จ: {_extract_http_error_detail(exc)}"
                        )
                    except (urllib.error.URLError, TimeoutError, OSError) as exc:
                        logs.append(
                            f"เผยแพร่{post_kind}บน Facebook Page '{page_label}' สำเร็จ (post_id={post_id}) แต่คอมเมนต์แรกลิงก์ไม่สำเร็จ: {exc}"
                        )
                else:
                    logs.append(
                        f"เผยแพร่{post_kind}บน Facebook Page '{page_label}' อัตโนมัติสำเร็จ (post_id={post_id or 'unknown'})"
                    )
            except urllib.error.HTTPError as exc:
                logs.append(f"โพสต์ Facebook Page '{page_label}' ไม่สำเร็จ: {_extract_http_error_detail(exc)}")
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                logs.append(f"โพสต์ Facebook Page '{page_label}' ไม่สำเร็จ: {exc}")

    # 3. Generic Automation Webhook (for Make.com / n8n / LINE OA / Buffer)
    promo_webhook = os.environ.get("PROMO_WEBHOOK_URL", "").strip()
    if promo_webhook.startswith("https://"):
        try:
            _http_post_json(
                promo_webhook,
                {
                    "date": today,
                    "theme": promo_bundle.get("theme"),
                    "lead_slug": promo_bundle.get("lead_slug"),
                    "lead_url": promo_bundle.get("lead_url"),
                    "broadcast_text": broadcast,
                    "fb_caption": fb_caption,
                    "fb_first_comment": fb_comment,
                },
            )
            logs.append("ส่งชุดคอนเทนต์เข้า Automation Webhook สำเร็จ")
            published_any = True
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logs.append(f"ส่ง Promo Webhook ไม่สำเร็จ: {exc}")

    if published_any:
        state["last_published_date"] = today
        state["last_content_hash"] = content_hash
        state["last_published_at"] = iso_now_bkk()
        history = state.setdefault("history", [])
        history.append({"date": today, "hash": content_hash, "logs": logs})
        state["history"] = history[-30:]
        save_json(state_path, state)

    return logs
