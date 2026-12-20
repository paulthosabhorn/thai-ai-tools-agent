from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape as xml_escape


@dataclass(frozen=True)
class CellSpec:
    value: Any = None
    formula: str | None = None
    style: int = 0  # 0=normal, 1=title, 2=header, 3=currency, 4=percent, 5=bold_currency, 6=bold_text, 7=highlight_currency


def _col_letter(col_idx: int) -> str:
    """Convert 1-based column index to Excel column letters (1->A, 27->AA)."""
    out = []
    n = col_idx
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(65 + rem))
    return "".join(reversed(out))


def _build_styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="2">
    <numFmt numFmtId="164" formatCode="#,##0.00"/>
    <numFmt numFmtId="165" formatCode="0.0%"/>
  </numFmts>
  <fonts count="4">
    <font><sz val="11"/><name val="Sarabun"/><color rgb="FF0F172A"/></font>
    <font><b/><sz val="14"/><name val="Sarabun"/><color rgb="FF0F766E"/></font>
    <font><b/><sz val="11"/><name val="Sarabun"/><color rgb="FFFFFFFF"/></font>
    <font><b/><sz val="11"/><name val="Sarabun"/><color rgb="FF0F172A"/></font>
  </fonts>
  <fills count="4">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF0F766E"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFF0FDFA"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFCBD5E1"/></left>
      <right style="thin"><color rgb="FFCBD5E1"/></right>
      <top style="thin"><color rgb="FFCBD5E1"/></top>
      <bottom style="thin"><color rgb="FFCBD5E1"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="8">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"><alignment horizontal="right"/></xf>
    <xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"><alignment horizontal="right"/></xf>
    <xf numFmtId="164" fontId="3" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"><alignment horizontal="right"/></xf>
    <xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>
    <xf numFmtId="164" fontId="1" fillId="3" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1"><alignment horizontal="right"/></xf>
  </cellXfs>
</styleSheet>
"""


def _render_sheet_xml(rows: list[list[Any]], col_widths: list[float] | None = None) -> str:
    cols_xml = ""
    if col_widths:
        cols_parts = [
            f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>'
            for i, w in enumerate(col_widths, 1)
        ]
        cols_xml = "<cols>" + "".join(cols_parts) + "</cols>"

    row_xml_parts: list[str] = []
    for r_idx, row in enumerate(rows, 1):
        cells: list[str] = []
        for c_idx, raw in enumerate(row, 1):
            if raw is None:
                continue
            spec = raw if isinstance(raw, CellSpec) else CellSpec(value=raw)
            ref = f"{_col_letter(c_idx)}{r_idx}"
            s_attr = f' s="{spec.style}"'
            if spec.formula:
                f_xml = f"<f>{xml_escape(spec.formula)}</f>"
                v_xml = ""
                if spec.value is not None:
                    if isinstance(spec.value, (int, float)):
                        v_xml = f"<v>{spec.value}</v>"
                    else:
                        v_xml = f"<v>{xml_escape(str(spec.value))}</v>"
                t_attr = ' t="str"' if isinstance(spec.value, str) else ""
                cells.append(f'<c r="{ref}"{s_attr}{t_attr}>{f_xml}{v_xml}</c>')
            elif isinstance(spec.value, bool):
                cells.append(f'<c r="{ref}"{s_attr} t="b"><v>{1 if spec.value else 0}</v></c>')
            elif isinstance(spec.value, (int, float)):
                cells.append(f'<c r="{ref}"{s_attr}><v>{spec.value}</v></c>')
            else:
                text = xml_escape(str(spec.value))
                cells.append(f'<c r="{ref}"{s_attr} t="inlineStr"><is><t>{text}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"{cols_xml}"
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )


def build_xlsx_bytes(sheets: list[tuple[str, list[list[Any]], list[float]]]) -> bytes:
    """Create a valid native OpenXML .xlsx workbook using only Python stdlib."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        sheet_overrides = "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(sheets) + 1)
        )
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            f"{sheet_overrides}"
            "</Types>"
        )
        zf.writestr("[Content_Types].xml", content_types.encode("utf-8"))

        root_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/>'
            "</Relationships>"
        )
        zf.writestr("_rels/.rels", root_rels.encode("utf-8"))

        wb_sheets = "".join(
            f'<sheet name="{xml_escape(name[:31])}" sheetId="{i}" r:id="rId{i}"/>'
            for i, (name, _, _) in enumerate(sheets, 1)
        )
        workbook_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{wb_sheets}</sheets>"
            "</workbook>"
        )
        zf.writestr("xl/workbook.xml", workbook_xml.encode("utf-8"))

        wb_rels_parts = [
            f'<Relationship Id="rId{i}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(sheets) + 1)
        ]
        wb_rels_parts.append(
            f'<Relationship Id="rId{len(sheets) + 1}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/>'
        )
        wb_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(wb_rels_parts)}'
            "</Relationships>"
        )
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels.encode("utf-8"))
        zf.writestr("xl/styles.xml", _build_styles_xml().encode("utf-8"))

        for i, (_, rows, widths) in enumerate(sheets, 1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _render_sheet_xml(rows, widths).encode("utf-8"))

    return buf.getvalue()


def build_ecommerce_profit_xlsx() -> bytes:
    """Native multi-sheet Thai E-Commerce Profit + SME Cashflow Excel workbook with live formulas."""
    # Sheet 1: Per-SKU Profit Calculator (Shopee / Lazada / TikTok Shop with automatic +30% Marketplace Markup)
    s1_rows: list[list[Any]] = [
        [CellSpec("ThaiAIHub — ตารางคำนวณกำไรสุทธิร้านค้าออนไลน์ (Shopee / Lazada / TikTok Shop — บวกเพิ่ม +30% อัตโนมัติ)", style=1)],
        [CellSpec("วิธีใช้: กรอกราคาขายปกติ (คอลัมน์ C) ระบบจะคำนวณราคาขายแพลตฟอร์ม (+30%) ในคอลัมน์ D, ค่าธรรมเนียม+Affiliate+VAT7%, กำไรสุทธิ และ %Margin ให้อัตโนมัติ", style=0)],
        [],
        [
            CellSpec("ชื่อสินค้า (SKU)", style=2),
            CellSpec("แพลตฟอร์ม", style=2),
            CellSpec("ราคาขายปกติ (฿)", style=2),
            CellSpec("ราคาขายแพลตฟอร์ม +30% (฿)", style=2),
            CellSpec("ต้นทุนสินค้า (฿)", style=2),
            CellSpec("ค่าแพ็ก/ส่งร้านออก (฿)", style=2),
            CellSpec("GP (%)", style=2),
            CellSpec("ธุรกรรม (%)", style=2),
            CellSpec("ส่งฟรี/โค้ด (%)", style=2),
            CellSpec("Affiliate/แคมเปญ (%)", style=2),
            CellSpec("ค่าแอด/ออเดอร์ (฿)", style=2),
            CellSpec("รวมค่าธรรมเนียม+VAT7% (฿)", style=2),
            CellSpec("กำไรสุทธิ (฿)", style=2),
            CellSpec("อัตรากำไร (%)", style=2),
            CellSpec("สถานะ", style=2),
        ],
    ]

    sample_skus = [
        ("เสื้อยืด Oversize คอตตอน 100%", "Shopee", 299.0, 115.0, 12.0, 7.49, 3.21, 6.42, 5.00, 25.0),
        ("เสื้อยืด Oversize คอตตอน 100%", "Lazada", 299.0, 115.0, 12.0, 6.42, 3.21, 6.00, 5.00, 25.0),
        ("เสื้อยืด Oversize คอตตอน 100%", "TikTok Shop", 299.0, 115.0, 12.0, 6.42, 3.21, 5.35, 10.00, 30.0),
        ("กระเป๋าผ้าแคนวาสใส่โน้ตบุ๊ก", "Shopee", 450.0, 180.0, 18.0, 7.49, 3.21, 6.42, 5.00, 40.0),
        ("แท่นวางโน้ตบุ๊กอลูมิเนียมพับได้", "TikTok Shop", 389.0, 165.0, 15.0, 6.42, 3.21, 5.35, 10.00, 35.0),
        ("สินค้าตัวอย่าง (แก้ตัวเลขได้)", "Shopee", 199.0, 110.0, 15.0, 7.49, 3.21, 6.42, 5.00, 35.0),
    ]

    for offset, (sku, plat, base_price, cost, pack, gp, tx, prog, aff, ads) in enumerate(sample_skus):
        r = 5 + offset
        plat_price = round(base_price * 1.30, 0)
        raw_fees = plat_price * (gp + tx + prog + aff) / 100.0
        fees_with_vat = round(raw_fees * 1.07, 2)
        net_profit = round(plat_price - cost - pack - ads - fees_with_vat, 2)
        margin = round(net_profit / plat_price, 4) if plat_price else 0.0
        status = "กำไรดี" if margin >= 0.2 else ("กำไรบาง" if net_profit > 0 else "ขาดทุน!")
        s1_rows.append(
            [
                CellSpec(sku, style=0),
                CellSpec(plat, style=0),
                CellSpec(base_price, style=3),
                CellSpec(value=plat_price, formula=f"ROUND(C{r}*1.3,0)", style=5),
                CellSpec(cost, style=3),
                CellSpec(pack, style=3),
                CellSpec(gp, style=3),
                CellSpec(tx, style=3),
                CellSpec(prog, style=3),
                CellSpec(aff, style=3),
                CellSpec(ads, style=3),
                CellSpec(value=fees_with_vat, formula=f"ROUND((D{r}*(G{r}+H{r}+I{r}+J{r})/100)*1.07,2)", style=3),
                CellSpec(value=net_profit, formula=f"ROUND(D{r}-E{r}-F{r}-K{r}-L{r},2)", style=5),
                CellSpec(value=margin, formula=f"IF(D{r}>0,M{r}/D{r},0)", style=4),
                CellSpec(value=status, formula=f'IF(M{r}<=0,"ขาดทุน!",IF(N{r}>=0.2,"กำไรดี","กำไรบาง"))', style=6),
            ]
        )

    last_r = 4 + len(sample_skus)
    tot_r = last_r + 1
    s1_rows.append(
        [
            CellSpec("สรุปรวมทุก SKU ตัวอย่าง", style=6),
            CellSpec("", style=6),
            CellSpec(value=round(sum(x[2] for x in sample_skus), 2), formula=f"SUM(C5:C{last_r})", style=5),
            CellSpec(value=round(sum(round(x[2] * 1.3, 0) for x in sample_skus), 2), formula=f"SUM(D5:D{last_r})", style=5),
            CellSpec(value=round(sum(x[3] for x in sample_skus), 2), formula=f"SUM(E5:E{last_r})", style=5),
            CellSpec(value=round(sum(x[4] for x in sample_skus), 2), formula=f"SUM(F5:F{last_r})", style=5),
            CellSpec("", style=6),
            CellSpec("", style=6),
            CellSpec("", style=6),
            CellSpec("", style=6),
            CellSpec(value=round(sum(x[9] for x in sample_skus), 2), formula=f"SUM(K5:K{last_r})", style=5),
            CellSpec(value=0.0, formula=f"SUM(L5:L{last_r})", style=5),
            CellSpec(value=0.0, formula=f"SUM(M5:M{last_r})", style=7),
            CellSpec(value=0.0, formula=f"IF(D{tot_r}>0,M{tot_r}/D{tot_r},0)", style=4),
            CellSpec("", style=6),
        ]
    )

    # Sheet 2: Monthly SME Cashflow Tracker
    s2_rows: list[list[Any]] = [
        [CellSpec("บัญชีรายรับ-รายจ่ายร้านค้าและฟรีแลนซ์ประจำเดือน (คำนวณกำไรสุทธิอัตโนมัติ)", style=1)],
        [CellSpec("กรอกรายการใหม่ในแถวที่ 5–24 โดยระบุประเภทเป็น 'รายรับ' หรือ 'รายจ่าย' ตารางสรุปฝั่งขวาจะอัปเดตทันที", style=0)],
        [],
        [
            CellSpec("วันที่", style=2),
            CellSpec("ช่องทาง", style=2),
            CellSpec("รายการ", style=2),
            CellSpec("ประเภท (รายรับ/รายจ่าย)", style=2),
            CellSpec("จำนวนเงิน (฿)", style=2),
            CellSpec("หมายเหตุ", style=2),
            None,
            CellSpec("สรุปภาพรวมเดือนนี้", style=2),
            CellSpec("จำนวนเงิน", style=2),
        ],
        [
            CellSpec("2026-12-01"),
            CellSpec("Shopee"),
            CellSpec("ยอดโอนเข้าจาก Shopee รอบสัปดาห์ 1"),
            CellSpec("รายรับ"),
            CellSpec(14850.0, style=3),
            CellSpec("หักค่าธรรมเนียมแล้ว"),
            None,
            CellSpec("รายรับรวมทั้งหมด (฿)", style=6),
            CellSpec(value=34200.0, formula='SUMIF(D5:D24,"รายรับ",E5:E24)', style=5),
        ],
        [
            CellSpec("2026-12-03"),
            CellSpec("TikTok Shop"),
            CellSpec("ยอดโอนเข้าจาก TikTok Shop"),
            CellSpec("รายรับ"),
            CellSpec(11450.0, style=3),
            CellSpec("ออเดอร์จากคลิปสั้น"),
            None,
            CellSpec("รายจ่ายรวมทั้งหมด (฿)", style=6),
            CellSpec(value=15450.0, formula='SUMIF(D5:D24,"รายจ่าย",E5:E24)', style=5),
        ],
        [
            CellSpec("2026-12-05"),
            CellSpec("โอนตรง/PromptPay"),
            CellSpec("ขายส่งลูกค้าประจำ"),
            CellSpec("รายรับ"),
            CellSpec(7900.0, style=3),
            CellSpec("ออกใบเสร็จแล้ว"),
            None,
            CellSpec("กำไรสุทธิเดือนนี้ (฿)", style=6),
            CellSpec(value=18750.0, formula="I5-I6", style=7),
        ],
        [
            CellSpec("2026-12-02"),
            CellSpec("ซัพพลายเออร์"),
            CellSpec("สั่งสต็อกสินค้าล็อตใหม่"),
            CellSpec("รายจ่าย"),
            CellSpec(11200.0, style=3),
            CellSpec("ต้นทุนสินค้า"),
            None,
            CellSpec("อัตรากำไรสุทธิ (%)", style=6),
            CellSpec(value=0.5482, formula="IF(I5>0,I7/I5,0)", style=4),
        ],
        [
            CellSpec("2026-12-06"),
            CellSpec("ขนส่ง/แพ็กกิ้ง"),
            CellSpec("กล่องพัสดุ + เทป + กระดาษใบปะหน้า"),
            CellSpec("รายจ่าย"),
            CellSpec(1450.0, style=3),
            CellSpec("อุปกรณ์แพ็กของ"),
            None,
            CellSpec("กันสำรองภาษี/เงินฉุกเฉิน 15% (฿)", style=6),
            CellSpec(value=2812.5, formula="MAX(0,ROUND(I7*0.15,2))", style=5),
        ],
        [
            CellSpec("2026-12-08"),
            CellSpec("โฆษณา"),
            CellSpec("ค่าโฆษณา Shopee Ads + TikTok"),
            CellSpec("รายจ่าย"),
            CellSpec(2800.0, style=3),
            CellSpec("คุมงบไม่เกิน 10% ของยอดขาย"),
        ],
    ]
    for _ in range(14):
        s2_rows.append([CellSpec(""), CellSpec(""), CellSpec(""), CellSpec(""), CellSpec(0.0, style=3), CellSpec("")])

    # Sheet 3: Fee Reference & Quick Guide
    s3_rows: list[list[Any]] = [
        [CellSpec("ตารางอ้างอิงอัตราค่าธรรมเนียมโดยประมาณ (อัปเดตได้ตามประกาศแพลตฟอร์ม)", style=1)],
        [],
        [CellSpec("แพลตฟอร์ม", style=2), CellSpec("ค่าคอม GP โดยประมาณ (%)", style=2), CellSpec("ค่าธุรกรรมชำระเงิน (%)", style=2), CellSpec("โปรแกรมส่งฟรี/โค้ด (%)", style=2), CellSpec("ข้อควรระวัง", style=2)],
        [CellSpec("Shopee"), CellSpec("5.35% - 10.70%"), CellSpec("3.21%"), CellSpec("5.35% - 7.49%"), CellSpec("ควรบวกราคาขายเพิ่มจากราคาปกติอย่างน้อย +30% เพื่อรองรับ GP + ส่งฟรี + แคมเปญ + ค่าแอด + VAT 7%")],
        [CellSpec("Lazada"), CellSpec("5.35% - 9.63%"), CellSpec("3.21%"), CellSpec("5.00% - 6.42%"), CellSpec("ควรบวกราคาขายเพิ่ม +30% และตรวจสอบค่าส่งฟรี/แคมเปญใน Seller Center ก่อนจัดโปร")],
        [CellSpec("TikTok Shop"), CellSpec("5.35% - 8.56%"), CellSpec("3.21%"), CellSpec("4.28% - 6.42%"), CellSpec("ควรบวกราคาขายเพิ่ม +30% เพราะมักมีค่าคอมนายหน้า Affiliate ครีเอเตอร์เพิ่มอีก 5%-15%")],
        [],
        [CellSpec("เปิดใช้งานเว็บเครื่องมือคำนวณออนไลน์ฟรีตลอดชีพที่: https://paulthosabhorn.github.io/thai-ai-tools-agent/tools-app/profit-calculator.html", style=6)],
    ]

    return build_xlsx_bytes(
        [
            ("คำนวณกำไรต่อชิ้น", s1_rows, [28, 13, 14, 21, 14, 16, 10, 11, 13, 16, 15, 21, 15, 13, 12]),
            ("รายรับ-รายจ่ายรายเดือน", s2_rows, [13, 16, 30, 18, 15, 22, 3, 28, 18]),
            ("อ้างอิงค่าธรรมเนียม", s3_rows, [16, 22, 20, 20, 48]),
        ]
    )


def build_thai_quotation_xlsx() -> bytes:
    """Native Thai Quotation / Invoice / Receipt Excel template with live VAT 7% & WHT 3% formulas."""
    rows: list[list[Any]] = [
        [CellSpec("ใบเสนอราคา / ใบแจ้งหนี้ (QUOTATION / INVOICE)", style=1)],
        [CellSpec("ชื่อร้าน / ชื่อฟรีแลนซ์: ระบุชื่อธุรกิจของคุณที่นี่"), None, None, None, CellSpec("เลขที่เอกสาร:", style=6), CellSpec("QT-2026-001")],
        [CellSpec("ที่อยู่ / เบอร์โทร / อีเมล: ระบุข้อมูลติดต่อของคุณ"), None, None, None, CellSpec("วันที่เอกสาร:", style=6), CellSpec("2026-12-20")],
        [CellSpec("เลขประจำตัวผู้เสียภาษี: 0-0000-00000-00-0"), None, None, None, CellSpec("ยืนราคา (วัน):", style=6), CellSpec("15 วัน")],
        [],
        [CellSpec("ลูกค้า / บริษัทผู้ว่าจ้าง:", style=6), CellSpec("ระบุชื่อลูกค้าหรือบริษัท"), None, None, CellSpec("เงื่อนไขชำระเงิน:", style=6), CellSpec("โอนชำระผ่าน PromptPay")],
        [CellSpec("ที่อยู่ลูกค้า:", style=6), CellSpec("ระบุที่อยู่ลูกค้า")],
        [],
        [
            CellSpec("ลำดับ", style=2),
            CellSpec("รายการสินค้า / บริการ", style=2),
            CellSpec("หน่วย", style=2),
            CellSpec("จำนวน", style=2),
            CellSpec("ราคาต่อหน่วย (฿)", style=2),
            CellSpec("จำนวนเงิน (฿)", style=2),
        ],
    ]

    items = [
        (1, "วางระบบ AI Automation แจ้งเตือนออเดอร์และสรุปรายงานประจำวัน", "ระบบ", 1, 2500.0),
        (2, "ตั้งค่าเทมเพลตฐานข้อมูล Google Sheets + สคริปต์ส่งอีเมลอัตโนมัติ", "ชุด", 1, 1500.0),
        (3, "อบรมการใช้งานออนไลน์พร้อมคู่มือภาษาไทย (1 ชั่วโมง)", "ครั้ง", 1, 900.0),
        (4, "", "", 0, 0.0),
        (5, "", "", 0, 0.0),
        (6, "", "", 0, 0.0),
    ]
    for idx, (no, desc, unit, qty, unit_price) in enumerate(items):
        r = 10 + idx
        rows.append(
            [
                CellSpec(no),
                CellSpec(desc),
                CellSpec(unit),
                CellSpec(qty, style=3),
                CellSpec(unit_price, style=3),
                CellSpec(value=round(qty * unit_price, 2), formula=f"ROUND(D{r}*E{r},2)", style=3),
            ]
        )

    rows.extend(
        [
            [None, None, None, None, CellSpec("รวมเป็นเงิน (Subtotal)", style=6), CellSpec(value=4900.0, formula="SUM(F10:F15)", style=5)],
            [None, None, None, None, CellSpec("ส่วนลด (Discount)", style=6), CellSpec(0.0, style=3)],
            [None, None, None, None, CellSpec("ยอดหลังหักส่วนลด", style=6), CellSpec(value=4900.0, formula="F16-F17", style=5)],
            [None, None, None, None, CellSpec("ภาษีมูลค่าเพิ่ม VAT 7% (แก้เป็น 0 ถ้าไม่จด VAT)", style=6), CellSpec(value=343.0, formula="ROUND(F18*0.07,2)", style=5)],
            [None, None, None, None, CellSpec("ยอดรวมทั้งสิ้น (Grand Total)", style=6), CellSpec(value=5243.0, formula="F18+F19", style=7)],
            [None, None, None, None, CellSpec("หักภาษี ณ ที่จ่าย 3% (ถ้ามี)", style=6), CellSpec(value=147.0, formula="ROUND(F18*0.03,2)", style=5)],
            [None, None, None, None, CellSpec("ยอดโอนชำระสุทธิ (Net Payable)", style=6), CellSpec(value=5096.0, formula="F20-F21", style=7)],
            [],
            [CellSpec("หมายเหตุ: สามารถสร้างใบเสนอราคาแบบพิมพ์ PDF พร้อมแปลงคำอ่าน 'บาทถ้วน' และแนบ QR PromptPay ได้ทันทีที่ https://paulthosabhorn.github.io/thai-ai-tools-agent/tools-app/quotation-maker.html", style=0)],
        ]
    )

    return build_xlsx_bytes([("ใบเสนอราคา-ใบแจ้งหนี้", rows, [8, 46, 10, 11, 24, 18])])


def build_google_apps_script_text() -> str:
    """Ready-to-paste Google Apps Script for daily Thai SME profit & low-stock alerts (0 THB)."""
    return """/**
 * ThaiAIHub Pro Pack — สคริปต์แจ้งเตือนยอดขายประจำวัน & สต็อกใกล้หมดอัตโนมัติ (ฟรี 100%)
 *
 * วิธีติดตั้งใน 3 นาที:
 * 1. เปิด Google Sheets ไฟล์บัญชีร้านค้าของคุณ (เช่นนำเข้าไฟล์ 01-Shopee-Lazada-TikTok-Profit-Calculator.xlsx)
 * 2. กดเมนู Extensions (ส่วนขยาย) -> Apps Script
 * 3. วางโค้ดทั้งหมดนี้ลงไป แล้วแก้ค่า CONFIG ด้านล่าง (อีเมลรับแจ้งเตือน / ชื่อชีต)
 * 4. กด Save -> ลองกด Run ฟังก์ชัน sendDailyShopReport() เพื่ออนุญาตสิทธิ์ครั้งแรก
 * 5. กดรูปนาฬิกา (Triggers) ด้านซ้าย -> Add Trigger -> เลือก sendDailyShopReport -> Time-driven -> Day timer -> 20:00-21:00
 */

const CONFIG = {
  RECIPIENT_EMAIL: "your-email@gmail.com", // เปลี่ยนเป็นอีเมลของคุณ
  CASHFLOW_SHEET_NAME: "รายรับ-รายจ่ายรายเดือน",
  STOCK_SHEET_NAME: "สต็อกสินค้า", // (ตัวเลือกเสริม) ถ้ามีชีตชื่อนี้ที่มีคอลัมน์ A=ชื่อสินค้า, B=คงเหลือ, C=จุดแจ้งเตือน
  TELEGRAM_BOT_TOKEN: "", // (ตัวเลือกเสริม) ใส่ถ้าต้องการแจ้งเตือนเข้า Telegram ด้วย
  TELEGRAM_CHAT_ID: ""
};

function sendDailyShopReport() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const tz = "Asia/Bangkok";
  const todayStr = Utilities.formatDate(new Date(), tz, "yyyy-MM-dd");

  // 1. สรุปรายรับ-รายจ่ายเดือนนี้
  let totalIncome = 0;
  let totalExpense = 0;
  let todayIncome = 0;
  let todayExpense = 0;

  const cashSheet = ss.getSheetByName(CONFIG.CASHFLOW_SHEET_NAME);
  if (cashSheet) {
    const values = cashSheet.getDataRange().getValues();
    for (let i = 4; i < values.length; i++) {
      const rowDateRaw = values[i][0];
      const rowType = String(values[i][3] || "").trim();
      const amount = Number(values[i][4] || 0);
      if (!amount || isNaN(amount)) continue;

      const rowDate = rowDateRaw instanceof Date
        ? Utilities.formatDate(rowDateRaw, tz, "yyyy-MM-dd")
        : String(rowDateRaw || "").trim().slice(0, 10);

      if (rowType === "รายรับ") {
        totalIncome += amount;
        if (rowDate === todayStr) todayIncome += amount;
      } else if (rowType === "รายจ่าย") {
        totalExpense += amount;
        if (rowDate === todayStr) todayExpense += amount;
      }
    }
  }

  const netProfit = totalIncome - totalExpense;
  const marginPct = totalIncome > 0 ? ((netProfit / totalIncome) * 100).toFixed(1) : "0.0";

  // 2. ตรวจสอบสต็อกใกล้หมด (ถ้ามีชีตสต็อกสินค้า)
  const lowStockItems = [];
  const stockSheet = ss.getSheetByName(CONFIG.STOCK_SHEET_NAME);
  if (stockSheet) {
    const sValues = stockSheet.getDataRange().getValues();
    for (let i = 1; i < sValues.length; i++) {
      const name = String(sValues[i][0] || "").trim();
      const qty = Number(sValues[i][1]);
      const minQty = Number(sValues[i][2] || 5);
      if (name && !isNaN(qty) && qty <= minQty) {
        lowStockItems.push(`- ${name}: เหลือ ${qty} ชิ้น (จุดเตือน <= ${minQty})`);
      }
    }
  }

  const lines = [
    `📊 สรุปผลประกอบการร้านค้าอัตโนมัติ (${todayStr})`,
    `ไฟล์: ${ss.getName()}`,
    "",
    `• รายรับวันนี้: ${todayIncome.toLocaleString("th-TH", {minimumFractionDigits: 2})} บาท`,
    `• รายจ่ายวันนี้: ${todayExpense.toLocaleString("th-TH", {minimumFractionDigits: 2})} บาท`,
    "----------------------------------------",
    `• รายรับสะสมเดือนนี้: ${totalIncome.toLocaleString("th-TH", {minimumFractionDigits: 2})} บาท`,
    `• รายจ่ายสะสมเดือนนี้: ${totalExpense.toLocaleString("th-TH", {minimumFractionDigits: 2})} บาท`,
    `• กำไรสุทธิสะสม: ${netProfit.toLocaleString("th-TH", {minimumFractionDigits: 2})} บาท (${marginPct}%)`,
    ""
  ];

  if (lowStockItems.length > 0) {
    lines.push("⚠️ แจ้งเตือนสต็อกใกล้หมด:");
    lines.push(...lowStockItems);
  } else {
    lines.push("✅ สต็อกสินค้าอยู่ในเกณฑ์ปกติ");
  }

  lines.push("", `เปิดไฟล์ Google Sheets: ${ss.getUrl()}`);
  const message = lines.join("\\n");

  // ส่งเข้า Gmail ฟรี 100%
  if (CONFIG.RECIPIENT_EMAIL && CONFIG.RECIPIENT_EMAIL !== "your-email@gmail.com") {
    MailApp.sendEmail({
      to: CONFIG.RECIPIENT_EMAIL,
      subject: `[สรุปยอดขายอัตโนมัติ] ${todayStr} | กำไรสะสม ${netProfit.toLocaleString("th-TH")} บาท`,
      body: message
    });
  }

  // ส่งเข้า Telegram (ถ้าตั้งค่าไว้)
  if (CONFIG.TELEGRAM_BOT_TOKEN && CONFIG.TELEGRAM_CHAT_ID) {
    UrlFetchApp.fetch(`https://api.telegram.org/bot${CONFIG.TELEGRAM_BOT_TOKEN}/sendMessage`, {
      method: "post",
      contentType: "application/json",
      payload: JSON.stringify({
        chat_id: CONFIG.TELEGRAM_CHAT_ID,
        text: message
      })
    });
  }
}
"""


def build_n8n_sme_blueprint_json() -> str:
    """Valid importable n8n workflow JSON for automated Thai SME daily AI summary."""
    workflow = {
        "name": "ThaiAIHub — สรุปยอดขายและคำแนะนำธุรกิจรายวันอัตโนมัติ (Free AI)",
        "nodes": [
            {
                "parameters": {
                    "content": "## คู่มือใช้งาน (นำเข้าไฟล์นี้ใน n8n)\n1. เชื่อม Google Sheets Credential ในโหนด Read Sales Sheet\n2. ใส่ OpenRouter API Key ฟรี (openrouter/free) ในโหนด AI Business Analyst\n3. เชื่อม Gmail หรือ Telegram ในโหนดส่งสรุปตอน 20:00 น. ทุกวัน\n\nสร้างโดย ThaiAIHub Pro Pack",
                    "height": 240,
                    "width": 440,
                },
                "id": "note-1",
                "name": "Sticky Note (วิธีตั้งค่า)",
                "type": "n8n-nodes-base.stickyNote",
                "typeVersion": 1,
                "position": [180, 100],
            },
            {
                "parameters": {
                    "rule": {
                        "interval": [{"field": "cronExpression", "expression": "0 20 * * *"}]
                    }
                },
                "id": "trigger-1",
                "name": "ทุกวัน 20:00 น. (เวลาไทย)",
                "type": "n8n-nodes-base.scheduleTrigger",
                "typeVersion": 1.2,
                "position": [220, 380],
            },
            {
                "parameters": {
                    "operation": "read",
                    "documentId": {"__rl": True, "mode": "id", "value": "YOUR_GOOGLE_SHEET_ID"},
                    "sheetName": {"__rl": True, "mode": "name", "value": "รายรับ-รายจ่ายรายเดือน"},
                },
                "id": "sheets-1",
                "name": "Read Sales Sheet",
                "type": "n8n-nodes-base.googleSheets",
                "typeVersion": 4.5,
                "position": [460, 380],
            },
            {
                "parameters": {
                    "method": "POST",
                    "url": "https://openrouter.ai/api/v1/chat/completions",
                    "sendHeaders": True,
                    "headerParameters": {
                        "parameters": [
                            {"name": "Authorization", "value": "Bearer YOUR_OPENROUTER_API_KEY"},
                            {"name": "Content-Type", "value": "application/json"},
                        ]
                    },
                    "sendBody": True,
                    "specifyBody": "json",
                    "jsonBody": '={\n  "model": "openrouter/free",\n  "messages": [\n    {\n      "role": "user",\n      "content": "สรุปตัวเลขรายรับ รายจ่าย กำไร และจุดที่ควรปรับลดต้นทุนเป็นภาษาไทยสั้นกระชับ 5 ข้อ จากข้อมูลนี้: " + JSON.stringify($json)\n    }\n  ]\n}',
                },
                "id": "ai-1",
                "name": "AI Business Analyst (0 THB)",
                "type": "n8n-nodes-base.httpRequest",
                "typeVersion": 4.2,
                "position": [720, 380],
            },
            {
                "parameters": {
                    "sendTo": "your-email@gmail.com",
                    "subject": "=สรุปวิเคราะห์ยอดขายประจำวัน ({{ $now.format('yyyy-MM-dd') }})",
                    "message": "={{ $json.choices[0].message.content }}",
                },
                "id": "gmail-1",
                "name": "Send Daily Email Report",
                "type": "n8n-nodes-base.gmail",
                "typeVersion": 2.1,
                "position": [980, 380],
            },
        ],
        "connections": {
            "ทุกวัน 20:00 น. (เวลาไทย)": {
                "main": [[{"node": "Read Sales Sheet", "type": "main", "index": 0}]]
            },
            "Read Sales Sheet": {
                "main": [[{"node": "AI Business Analyst (0 THB)", "type": "main", "index": 0}]]
            },
            "AI Business Analyst (0 THB)": {
                "main": [[{"node": "Send Daily Email Report", "type": "main", "index": 0}]]
            },
        },
        "settings": {"timezone": "Asia/Bangkok"},
    }
    return json.dumps(workflow, ensure_ascii=False, indent=2) + "\n"
