from __future__ import annotations

import csv
import html
from pathlib import Path
from typing import Any

from agent.ethics import check_tool_record_policy
from agent.utils import EXPORTS_DIR, format_thai_date

PRICING_LABELS = {
    "free": "ฟรี 100%",
    "freemium": "มีแพ็กเกจฟรี (Freemium)",
    "opensource": "Open-Source ฟรี",
    "paid": "เสียค่าใช้จ่าย",
}

THAI_BUSINESS_PROMPTS = [
    (
        "สรุปการประชุมและแยก Action Items",
        "ช่วยสรุปบันทึกการประชุมต่อไปนี้เป็นภาษาไทยที่กระชับ แบ่งเป็น 3 ส่วน: (1) มติที่ประชุม (2) รายการงานที่ต้องทำต่อพร้อมผู้รับผิดชอบและเดดไลน์ในรูปแบบตาราง (3) ประเด็นที่ยังต้องตัดสินใจเพิ่ม ห้ามแต่งข้อมูลที่ไม่มีในข้อความต้นทาง:",
    ),
    (
        "ร่างอีเมลธุรกิจอย่างมืออาชีพ",
        "ช่วยร่างอีเมลภาษาไทยโทนสุภาพ กระชับ และชัดเจน เพื่อส่งให้ลูกค้า/คู่ค้า ในหัวข้อ [ระบุหัวข้อ] โดยมีใจความสำคัญคือ [ระบุประเด็น] ขอ 2 ทางเลือกคือแบบทางการและแบบเป็นกันเองอย่างมืออาชีพ",
    ),
    (
        "วิเคราะห์ข้อดี-ข้อเสียก่อนตัดสินใจซื้อ/ลงทุน",
        "ช่วยเปรียบเทียบทางเลือกต่อไปนี้ [A] กับ [B] สำหรับธุรกิจขนาดเล็กงบจำกัด โดยทำเป็นตารางเทียบ ต้นทุนเริ่มต้น, ต้นทุนรายเดือน, ความเสี่ยง, ระยะเวลาคืนทุน และระบุข้อจำกัดที่ควรระวังอย่างตรงไปตรงมา",
    ),
    (
        "ตรวจสัญญา/เงื่อนไขเบื้องต้นก่อนส่งทนาย",
        "ช่วยอ่านข้อความเงื่อนไข/สัญญาต่อไปนี้และลิสต์เฉพาะจุดที่อาจเป็นความเสี่ยง ค่าปรับ เงื่อนไขต่ออายุอัตโนมัติ หรือข้อผูกมัดที่ควรสอบถามผู้เชี่ยวชาญด้านกฎหมายเพิ่มเติม (ระบุข้อความอ้างอิงจากต้นฉบับด้วย):",
    ),
    (
        "เปลี่ยนความรู้เป็นคอนเทนต์ให้คุณค่า (ไม่ขายตรงเกินไป)",
        "จากหัวข้อ [ระบุหัวข้อ] ช่วยวางโครงสร้างบทความให้ความรู้สำหรับคนไทยที่อ่านจบแล้วนำไปใช้ได้จริงทันที โดยแบ่งเป็น: ปัญหาที่คนเจอบ่อย, วิธีแก้ทีละขั้น 3-5 ข้อ, ข้อควรระวัง และสรุปเช็กลิสต์ท้ายบทความ",
    ),
    (
        "ออกแบบ Workflow ลดงานซ้ำซ้อนประจำวัน",
        "งานที่ฉันต้องทำซ้ำทุกสัปดาห์คือ [อธิบายขั้นตอนปัจจุบัน] ช่วยวิเคราะห์ว่าขั้นตอนไหนสามารถทำให้เป็นอัตโนมัติได้ด้วยเครื่องมือฟรีหรือราคาประหยัด (เช่น Google Sheets, GitHub Actions, Make, n8n) พร้อมระบุจุดที่ยังควรให้คนตรวจสอบเอง",
    ),
    (
        "สร้างสูตร Excel / Google Sheets พร้อมคำอธิบาย",
        "ฉันมีตาราง Google Sheets ที่มีคอลัมน์ A=[...], B=[...], C=[...] ต้องการคำนวณ [ระบุผลลัพธ์] ช่วยเขียนสูตรที่ใช้งานได้จริงพร้อมอธิบายทีละส่วน และบอกวิธีป้องกัน error กรณีช่องว่าง",
    ),
    (
        "วิเคราะห์คอมเมนต์/รีวิวลูกค้าเพื่อปรับปรุงสินค้า",
        "จากข้อความรีวิวและคำถามของลูกค้าต่อไปนี้ ช่วยจัดกลุ่มปัญหาที่พบบ่อยที่สุด 5 อันดับแรก พร้อมเสนอแนวทางปรับปรุงที่ทำได้ทันทีโดยใช้งบต่ำ:",
    ),
    (
        "เตรียมโครงร่างสไลด์นำเสนอ 8 หน้า",
        "ช่วยวางโครงร่างสไลด์นำเสนอเรื่อง [หัวข้อ] สำหรับผู้ฟังกลุ่ม [กลุ่มเป้าหมาย] จำนวน 8 สไลด์ โดยแต่ละสไลด์ระบุ: พาดหัวหลัก, ประเด็นสำคัญไม่เกิน 3 ข้อ และไอเดียภาพ/กราฟประกอบ",
    ),
    (
        "สรุปบทความ/รายงานภาษาอังกฤษเป็นภาษาไทยแบบเข้าใจง่าย",
        "ช่วยสรุปเนื้อหาภาษาอังกฤษต่อไปนี้เป็นภาษาไทยสำหรับคนทำงานทั่วไป โดยคงตัวเลขและข้อเท็จจริงตามต้นฉบับ ไม่เติมความเห็นเอง แบ่งเป็น: สรุปสั้น 3 บรรทัด, ประเด็นสำคัญ และสิ่งที่คนไทยนำไปปรับใช้ได้:",
    ),
    (
        "เขียนใบเสนอราคา (Proposal) ให้ปิดงานง่ายขึ้น",
        "ช่วยร่างโครงสร้างใบเสนอราคาสำหรับบริการ [ระบุบริการ] ให้ลูกค้ากลุ่ม [ระบุกลุ่ม] งบประมาณประมาณ [ระบุงบ] โดยแบ่งเป็น: ปัญหาของลูกค้า, ขอบเขตงานและสิ่งที่จะได้รับ, ไทม์ไลน์การทำงาน, เงื่อนไขการชำระเงิน และการรับประกันความเรียบร้อย",
    ),
    (
        "ร่างข้อความตอบแชตลูกค้าอย่างสุภาพและปิดการขายแบบไม่ยัดเยียด",
        "ช่วยร่างชุดคำตอบแชต LINE/Facebook 5 สถานการณ์สำหรับสินค้า/บริการ [ระบุสินค้า ราคา จุดเด่น]: (1) ลูกค้าถามราคา (2) ลูกค้าขอดูตัวอย่างก่อน (3) ลูกค้าลังเลเรื่องราคา (4) ติดตามหลังถามไป 1 วัน (5) แจ้งส่งมอบงานและขอรีวิว",
    ),
    (
        "เขียนสคริปต์คลิปสั้น TikTok / Reels 40 วินาที",
        "ช่วยเขียนสคริปต์คลิปสั้นความยาว 40 วินาที เรื่อง [ระบุหัวข้อ] สำหรับคนไทย แบ่งเป็น: Hook หยุดนิ้ว 3 วินาทีแรก, เนื้อหากระชับเข้าใจง่าย 25 วินาที, ข้อควรรู้ตามจริง 7 วินาที และ Call-to-Action 5 วินาที",
    ),
    (
        "วางแผนคอนเทนต์โซเชียล 14 วันแบบไม่ตันไอเดีย",
        "ธุรกิจ/เพจของฉันคือ [ระบุธุรกิจ] กลุ่มเป้าหมายคือ [ระบุกลุ่ม] ช่วยวางตารางคอนเทนต์ 14 วันแบบผสมผสาน (ให้ความรู้ 60%, เบื้องหลังการทำงาน/กรณีศึกษา 25%, แนะนำสินค้าอย่างจริงใจ 15%) ในรูปแบบตารางพร้อมพาดหัว",
    ),
    (
        "วิเคราะห์ต้นทุนและตั้งราคาสินค้า/บริการให้มีกำไรจริง",
        "ฉันมีต้นทุนคงที่ [X บาท/เดือน] ต้นทุนผันแปรต่อชิ้น [Y บาท] ค่าธรรมเนียมแพลตฟอร์ม [Z%] ช่วยคำนวณจุดคุ้มทุน และเสนอโครงสร้างราคา 3 ระดับ (Starter / Standard / Pro) พร้อมเหตุผล",
    ),
    (
        "สรุปงบรายรับ-รายจ่ายประจำเดือนสำหรับฟรีแลนซ์และ SME",
        "จากรายการรายรับ-รายจ่ายต่อไปนี้ ช่วยจัดหมวดหมู่ค่าใช้จ่าย คำนวณอัตรากำไรขั้นต้น ชี้จุดค่าใช้จ่ายที่สูงผิดปกติ 3 อันดับแรก และเสนอจุดที่ลดต้นทุนได้ทันทีโดยไม่กระทบคุณภาพงาน:",
    ),
    (
        "เขียน SOP (คู่มือขั้นตอนการทำงาน) เพื่อให้ทีมหรือ AI ทำแทนได้",
        "ช่วยแปลงขั้นตอนการทำงานต่อไปนี้ [อธิบายวิธีทำคร่าว ๆ] ให้เป็นเอกสาร SOP มาตรฐาน แบ่งเป็น: เป้าหมาย, อุปกรณ์/สิทธิ์ที่ต้องใช้, ขั้นตอนทีละข้อแบบเช็กลิสต์, จุดตรวจคุณภาพก่อนส่ง และวิธีแก้ปัญหาที่พบบ่อย",
    ),
    (
        "ตรวจคำผิดและเกลางานเขียนภาษาไทยให้สละสลวยขึ้น",
        "ช่วยตรวจคำผิด ปรับประโยคที่เยิ่นเย้อให้กระชับ และคงน้ำเสียงจริงใจเป็นธรรมชาติ โดยไม่เปลี่ยนความหมายเดิม พร้อมสรุปจุดที่แก้ไขไว้ท้ายข้อความ:",
    ),
    (
        "แปลงไฟล์ PDF / รายงานยาวเป็นแฟลชการ์ดและสรุป 1 หน้า",
        "จากเนื้อหาต่อไปนี้ ช่วยสรุปเป็น Executive Summary ความยาวไม่เกิน 1 หน้า A4 พร้อมคำถาม-คำตอบทบทวนความเข้าใจ 10 ข้อ (อ้างอิงเฉพาะเนื้อหาที่ให้ไว้เท่านั้น):",
    ),
    (
        "เตรียมคำถามสัมภาษณ์ลูกค้า (Customer Discovery) เพื่อหาสินค้าที่คนยอมจ่าย",
        "ฉันอยากสร้างสินค้า/บริการด้าน [ระบุหัวข้อ] ช่วยคิดคำถามสัมภาษณ์ลูกค้าแบบปลายเปิด 10 ข้อที่ไม่ชี้นำคำตอบ เพื่อค้นหาปัญหาจริงที่ลูกค้ากำลังยอมเสียเงินแก้ปัญหาอยู่ในตอนนี้",
    ),
    (
        "วางโครงสร้างหน้า Landing Page ที่น่าเชื่อถือและปิดยอดได้จริง",
        "ช่วยวางโครงสร้างหน้าเว็บขายสินค้า/บริการ [ระบุรายละเอียดและราคา] เรียงลำดับ 7 ส่วน: พาดหัวหลักที่ชัดเจน, ปัญหาที่ช่วยแก้, ตัวอย่างผลงาน/ตัวอย่างฟรี, สิ่งที่จะได้รับ, ข้อจำกัดที่ควรรู้, คำถามที่พบบ่อย (FAQ) และปุ่มสั่งซื้อ",
    ),
    (
        "ร่างจดหมายขอโทษลูกค้าอย่างมืออาชีพเมื่อเกิดข้อผิดพลาด",
        "เกิดปัญหา [ระบุปัญหา] กับลูกค้า ช่วยร่างข้อความขอโทษอย่างจริงใจ ไม่แก้ตัว ระบุแนวทางแก้ไขทันทีพร้อมกำหนดเวลาที่ชัดเจน และมาตรการป้องกันไม่ให้เกิดซ้ำ",
    ),
    (
        "วิเคราะห์คู่แข่งในตลาดไทยแบบเป็นระบบ",
        "ช่วยวางกรอบตารางเปรียบเทียบจุดแข็ง จุดอ่อน ช่วงราคา ช่องทางโปรโมท และช่องว่างตลาด (Gap) ที่ธุรกิจรายเล็กงบจำกัดสามารถเข้าไปสร้างความแตกต่างได้ สำหรับตลาด [ระบุตลาด/หมวดสินค้า]",
    ),
    (
        "ช่วยเขียนสคริปต์ Python / Apps Script อัตโนมัติแบบปลอดภัย",
        "ฉันต้องการสคริปต์ [Python หรือ Google Apps Script] เพื่อทำงาน [ระบุงาน] ช่วยเขียนโค้ดที่อ่านง่าย ไม่มี dependency เกินจำเป็น มีการจัดการ error ชัดเจน พร้อมคำแนะนำวิธีตั้งค่าแบบไม่ฝังรหัสผ่านในโค้ด",
    ),
    (
        "วางแผนพัฒนาทักษะและสร้างรายได้เสริมใน 30 วัน",
        "ฉันมีเวลาวันละ [X ชั่วโมง] มีทักษะเดิมคือ [ระบุทักษะ] และงบตั้งต้น [ระบุงบ] ช่วยวางแผนปฏิบัติการรายสัปดาห์ 4 สัปดาห์เพื่อสร้างผลงานแรกที่วัดผลและสร้างรายได้สุจริตได้จริง โดยไม่ต้องพึ่งการยิงโฆษณาแพง ๆ",
    ),
]


def _category_map(site_config: dict[str, Any]) -> dict[str, str]:
    return {c["id"]: c["name_th"] for c in site_config.get("categories", [])}


def _write_csv_bom(path: Path, headers: list[str], rows: list[list[Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # UTF-8 with BOM ensures Microsoft Excel on Windows & macOS renders Thai text cleanly without garbling.
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        writer.writerows(rows)


def generate_exports(
    tools: list[dict[str, Any]],
    newly_added: list[dict[str, Any]],
    site_config: dict[str, Any],
    monetization_config: dict[str, Any],
    budget_summary: dict[str, Any],
    exports_dir: Path | None = None,
) -> dict[str, Path]:
    out_dir = exports_dir or EXPORTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    cat_names = _category_map(site_config)
    safe_tools = [
        t for t in tools
        if t.get("verified_status") not in ("unreachable", "blocked_policy")
        and check_tool_record_policy(t).accepted
    ]
    sorted_tools = sorted(safe_tools, key=lambda t: (-float(t.get("value_score", 0)), t.get("name", "")))

    # 1. Full Excel/Sheets CSV database (Pro Pack asset)
    full_headers = [
        "ชื่อเครื่องมือ",
        "หมวดหมู่",
        "ระดับราคา",
        "คะแนนความคุ้มค่า",
        "รองรับภาษาไทย",
        "คำอธิบายสั้น",
        "เหมาะกับใคร",
        "จุดเด่น",
        "ข้อจำกัด/ข้อควรรู้",
        "เงื่อนไขราคา",
        "เว็บไซต์ทางการ",
        "แหล่งอ้างอิง",
        "อัปเดตล่าสุด",
    ]
    full_rows = [
        [
            t.get("name", ""),
            cat_names.get(t.get("category", ""), t.get("category", "")),
            PRICING_LABELS.get(t.get("pricing_tier", ""), t.get("pricing_tier", "")),
            t.get("value_score", ""),
            t.get("thai_support", ""),
            t.get("tagline_th", ""),
            t.get("best_for_th", ""),
            " | ".join(t.get("pros_th", [])),
            " | ".join(t.get("cons_th", [])),
            t.get("pricing_note_th", ""),
            t.get("url", ""),
            t.get("source_name", ""),
            t.get("last_verified_at", ""),
        ]
        for t in sorted_tools
    ]
    full_csv = out_dir / "thai-ai-tools-database.csv"
    _write_csv_bom(full_csv, full_headers, full_rows)

    # 2. Notion-friendly CSV import (Pro Pack asset)
    notion_headers = [
        "Name",
        "Category",
        "Pricing",
        "Value Score",
        "Thai Support",
        "Summary (TH)",
        "Best For",
        "Pros",
        "Cons",
        "Official URL",
        "Open Source",
    ]
    notion_rows = [
        [
            t.get("name", ""),
            cat_names.get(t.get("category", ""), t.get("category", "")),
            PRICING_LABELS.get(t.get("pricing_tier", ""), t.get("pricing_tier", "")),
            t.get("value_score", ""),
            t.get("thai_support", ""),
            t.get("tagline_th", ""),
            t.get("best_for_th", ""),
            "; ".join(t.get("pros_th", [])),
            "; ".join(t.get("cons_th", [])),
            t.get("url", ""),
            "Yes" if t.get("is_open_source") else "No",
        ]
        for t in sorted_tools
    ]
    notion_csv = out_dir / "thai-ai-tools-notion-import.csv"
    _write_csv_bom(notion_csv, notion_headers, notion_rows)

    # 3. Free Sample CSV (top 5 tools — hosted free on site to build trust!)
    sample_csv = out_dir / "thai-ai-tools-sample.csv"
    _write_csv_bom(sample_csv, full_headers, full_rows[:5])

    # 4. Print-ready A4 HTML Guide (Open in Browser -> Save as PDF to upload on Gumroad)
    guide_html = out_dir / "monthly-thai-ai-guide.html"
    guide_html.write_text(
        _render_printable_guide(sorted_tools, site_config, monetization_config),
        encoding="utf-8",
    )

    # 5. Ready-to-publish Social & Newsletter Drafts (traffic engine)
    social_md = out_dir / "social-posts-latest.md"
    social_md.write_text(
        _render_social_drafts(sorted_tools, newly_added, site_config, budget_summary),
        encoding="utf-8",
    )

    return {
        "full_csv": full_csv,
        "notion_csv": notion_csv,
        "sample_csv": sample_csv,
        "guide_html": guide_html,
        "social_md": social_md,
    }


def _render_printable_guide(
    tools: list[dict[str, Any]],
    site_config: dict[str, Any],
    monetization_config: dict[str, Any],
) -> str:
    cat_names = _category_map(site_config)
    updated_th = format_thai_date()
    site_name = html.escape(site_config.get("site_name", "ThaiAIHub"))

    tool_rows_html = []
    for t in tools:
        pros = "".join(f"<li>{html.escape(p)}</li>" for p in t.get("pros_th", []))
        cons = "".join(f"<li>{html.escape(c)}</li>" for c in t.get("cons_th", []))
        tool_rows_html.append(
            f"""<article class="tool-box">
  <div class="tool-head">
    <h3>{html.escape(t.get('name', ''))}</h3>
    <span class="badge">{html.escape(cat_names.get(t.get('category', ''), ''))} • {html.escape(PRICING_LABELS.get(t.get('pricing_tier', ''), ''))} • คะแนน {html.escape(str(t.get('value_score', '')))}/10</span>
  </div>
  <p class="tagline">{html.escape(t.get('tagline_th', ''))}</p>
  <p>{html.escape(t.get('summary_th', ''))}</p>
  <div class="cols">
    <div><strong>จุดเด่น:</strong><ul>{pros}</ul></div>
    <div><strong>ข้อจำกัดที่ควรรู้:</strong><ul>{cons}</ul></div>
  </div>
  <p class="meta"><strong>เหมาะกับ:</strong> {html.escape(t.get('best_for_th', ''))} | <strong>ราคา:</strong> {html.escape(t.get('pricing_note_th', ''))} | <strong>เว็บทางการ:</strong> {html.escape(t.get('url', ''))}</p>
</article>"""
        )

    prompts_html = []
    for idx, (title, body) in enumerate(THAI_BUSINESS_PROMPTS, 1):
        prompts_html.append(
            f"""<div class="prompt-box">
  <h4>{idx}. {html.escape(title)}</h4>
  <pre>{html.escape(body)}</pre>
</div>"""
        )

    return f"""<!doctype html>
<html lang="th">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>คู่มือคัดสรรเครื่องมือ AI สำหรับคนทำงานและธุรกิจไทย — {site_name}</title>
  <style>
    :root {{ color-scheme: light; }}
    body {{ font-family: -apple-system, BlinkMacSystemFont, "IBM Plex Sans Thai", "Sukhumvit Set", sans-serif; color: #1e293b; line-height: 1.65; max-width: 860px; margin: 0 auto; padding: 32px 24px; }}
    h1 {{ font-size: 28px; color: #0f766e; margin-bottom: 6px; }}
    h2 {{ font-size: 20px; border-bottom: 2px solid #0f766e; padding-bottom: 6px; margin-top: 32px; page-break-after: avoid; }}
    .subtitle {{ color: #475569; margin-top: 0; }}
    .tool-box, .prompt-box {{ border: 1px solid #cbd5e1; border-radius: 10px; padding: 14px 16px; margin-bottom: 14px; break-inside: avoid; }}
    .tool-head {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 8px; }}
    .tool-head h3 {{ margin: 0; font-size: 17px; color: #0f172a; }}
    .badge {{ font-size: 12px; background: #f0fdfa; color: #0f766e; border: 1px solid #99f6e4; padding: 2px 8px; border-radius: 999px; }}
    .tagline {{ font-weight: 600; margin: 6px 0; }}
    .cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; font-size: 14px; }}
    .cols ul {{ margin: 4px 0 0; padding-left: 18px; }}
    .meta {{ font-size: 12.5px; color: #475569; margin: 10px 0 0; border-top: 1px dashed #e2e8f0; padding-top: 8px; }}
    pre {{ white-space: pre-wrap; font-family: inherit; background: #f8fafc; padding: 10px 12px; border-radius: 6px; font-size: 13.5px; margin: 6px 0 0; }}
    .notice {{ background: #f8fafc; border-left: 4px solid #0f766e; padding: 12px 14px; font-size: 13.5px; }}
    @media print {{ body {{ padding: 0; }} .no-print {{ display: none; }} }}
    @media (max-width: 640px) {{ .cols {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <header>
    <h1>คู่มือคัดสรรเครื่องมือ AI & ซอฟต์แวร์คุ้มค่าสำหรับคนไทย</h1>
    <p class="subtitle">จัดทำโดย {site_name} • อัปเดตอัตโนมัติล่าสุด: {html.escape(updated_th)} • รวม {len(tools)} เครื่องมือที่ตรวจสอบลิงก์แล้ว</p>
    <p class="notice"><strong>{html.escape(monetization_config.get('zero_tolerance_policy_th', ''))}</strong><br>{html.escape(monetization_config.get('disclosure_th', ''))}</p>
    <p class="no-print"><em>ทิปสำหรับผู้ขาย: เปิดไฟล์นี้ในเบราว์เซอร์แล้วกด Print → Save as PDF เพื่อส่งให้ลูกค้าที่ชำระเงินผ่าน PromptPay QR กรุงไทย ({html.escape((monetization_config.get('payment_lock') or {}).get('account_name_th', ''))})</em></p>
  </header>

  <section>
    <h2>ส่วนที่ 1: รายชื่อเครื่องมือ AI ที่คัดกรองแล้ว (เรียงตามความคุ้มค่า)</h2>
    {"".join(tool_rows_html)}
  </section>

  <section>
    <h2>ส่วนที่ 2: ชุด Prompt ภาษาไทยพร้อมใช้งานจริงสำหรับคนทำงาน & SME</h2>
    {"".join(prompts_html)}
  </section>
</body>
</html>
"""


def _render_social_drafts(
    tools: list[dict[str, Any]],
    newly_added: list[dict[str, Any]],
    site_config: dict[str, Any],
    budget_summary: dict[str, Any],
) -> str:
    site_name = site_config.get("site_name", "ThaiAIHub")
    site_url = site_config.get("site_url", "")
    updated_th = format_thai_date()
    spotlight = newly_added[:3] if newly_added else tools[:3]

    bullets = []
    for i, t in enumerate(spotlight, 1):
        tier = PRICING_LABELS.get(t.get("pricing_tier", ""), "")
        bullets.append(
            f"{i}. **{t.get('name')}** ({tier})\n"
            f"   • ทำอะไรได้: {t.get('tagline_th')}\n"
            f"   • ข้อควรรู้ก่อนใช้: {(t.get('cons_th') or ['ตรวจสอบเงื่อนไขล่าสุดที่เว็บทางการ'])[0]}\n"
            f"   • ลิงก์รายละเอียด: {site_url}/tools/{t.get('slug')}.html"
        )

    bullets_text = "\n\n".join(bullets)
    free_count = sum(1 for t in tools if t.get("pricing_tier") in ("free", "opensource"))

    return f"""# ร่างคอนเทนต์โปรโมตอัตโนมัติ (สุจริต ให้คุณค่าจริง)
อัปเดตล่าสุด: {updated_th}
งบ AI ที่ใช้เดือนนี้: {budget_summary.get('spent_thb', 0):.2f} / {budget_summary.get('monthly_cap_thb', 100):.2f} บาท

---

## 1. โพสต์สำหรับ Facebook / Blockdit / LinkedIn
รวม {len(spotlight)} เครื่องมือ AI ที่คนทำงานควรรู้จัก (คัดกรองทั้งจุดเด่นและข้อจำกัดอย่างตรงไปตรงมา):

{bullets_text}

ดูฐานข้อมูลครบทั้ง {len(tools)} เครื่องมือ (มีแบบฟรี/Open-Source 100% ถึง {free_count} ตัว) และดาวน์โหลดไฟล์ตัวอย่าง CSV ฟรีได้ที่:
{site_url}

*(หมายเหตุ: มีการอัปเดตและตรวจสอบลิงก์อัตโนมัติทุกวัน หากมีลิงก์แนะนำ Affiliate จะติดป้ายแจ้งชัดเจนทุกจุด)*

---

## 2. โพสต์สั้นสำหรับ X (Twitter) / Threads
อัปเดตคลังเครื่องมือ AI คุ้มค่าสำหรับคนทำงานไทย ({len(tools)} เครื่องมือ ตรวจลิงก์แล้ววันนี้)
เด่นรอบนี้: {", ".join(t.get("name", "") for t in spotlight)}
เน้นบอกทั้งข้อดี + ข้อจำกัดจริง ไม่ขายฝัน ดูทั้งหมดฟรีที่ {site_url}

---

## 3. สรุปสำหรับส่ง Newsletter / LINE OA
หัวข้อ: อัปเดตเครื่องมือ AI ประหยัดเวลาทำงานประจำสัปดาห์ ({site_name})

สวัสดีครับ รอบนี้ระบบตรวจสอบอัตโนมัติของ {site_name} มีเครื่องมือที่คัดมาแนะนำ {len(spotlight)} รายการ:

{bullets_text}

ดูรายละเอียดทั้งหมดและเช็กแพ็กเกจฟรีได้ที่ {site_url}
"""
