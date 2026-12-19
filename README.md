# ThaiAIHub — Autonomous Research & Directory Agent (งบเริ่มต้น 0–100 บาท)

ระบบ **AI Research Agent อัตโนมัติ 100%** ที่ค้นหาเครื่องมือ AI และซอฟต์แวร์ช่วยทำงานจากแหล่งสาธารณะที่ถูกกฎหมาย ตรวจสอบลิงก์จริง คัดกรองสแปม/ของผิดกฎหมาย สรุปข้อดี-ข้อจำกัดเป็นภาษาไทยอย่างซื่อสัตย์ แล้วสร้างเว็บไซต์ Directory พร้อมสินค้าดิจิทัล (CSV / Notion / คู่มือ PDF) และร่างโพสต์โซเชียลอัตโนมัติทุกวัน **บน Cloud ฟรี 100% (GitHub Actions + GitHub Pages)**

---

## โครงสร้างระบบและการทำงานอัตโนมัติทุกวัน

1. **ค้นคว้าข้อมูลถูกกฎหมาย (`agent/sources.py`):** ดึงข้อมูลจาก GitHub Public API, Hacker News (Show HN API) และ RSS ทางการ (ไม่สแครปละเมิดลิขสิทธิ์ ไม่ข้าม Paywall)
2. **กรองจริยธรรม & ป้องกันซ้ำ (`agent/ethics.py`):** ตัดเว็บพนัน สแปม หลอกลวง มัลแวร์ ลิงก์ย่อ และรายการซ้ำออกทั้งหมด
3. **ตรวจสอบลิงก์จริง (`agent/verifier.py`):** ตรวจว่าเว็บปลายทางเปิดได้จริง (พร้อมป้องกัน SSRF) และหมุนเวียนตรวจลิงก์เดิมในฐานข้อมูลเพื่อซ่อนลิงก์เสียอัตโนมัติ
4. **AI สรุปภาษาไทย + ระบบคุมงบ (`agent/enricher.py`, `agent/budget.py`):**
   - ใช้ **Gemini API Free Tier (0 บาท)** หรือ **OpenRouter Free Model (0 บาท)**
   - มี **Budget Guard** บันทึกการใช้งานใน `data/budget_ledger.json` และล็อกเพดานสูงสุดไว้ที่ **100 บาท/เดือน** (ค่าเริ่มต้น `free_tier_only: true`) หากครบโควต้าจะสลับไปโหมด Rule-Based **ฟรี 0 บาท** ทันที ไม่มีทางงบบานปลาย
5. **สร้างเว็บ SEO & สินค้าดิจิทัล (`agent/builder.py`, `agent/exporter.py`):**
   - เว็บ Directory ภาษาไทยใน `site/` (หน้าแรกค้นหา/กรองได้, หน้าเจาะจงรายเครื่องมือ `tools/<slug>.html` พร้อม JSON-LD, `sitemap.xml`, `feed.xml`, `llms.txt`, `tools.json`)
   - สินค้าดิจิทัลพร้อมขายใน `exports/`:
     - `thai-ai-tools-database.csv` (เปิดใน Excel ภาษาไทยไม่เพี้ยน)
     - `thai-ai-tools-notion-import.csv` (นำเข้า Notion ได้ในคลิกเดียว)
     - `thai-ai-tools-sample.csv` (ตัวอย่างฟรี 5 รายการสำหรับให้คนลองก่อนซื้อ)
     - `monthly-thai-ai-guide.html` (เปิดในเบราว์เซอร์ → Print → Save as PDF เพื่อลงขายบน Gumroad)
     - `social-posts-latest.md` (ร่างโพสต์ให้ความรู้พร้อมนำไปลง Facebook / Blockdit / X / LINE OA)

---

## ขั้นตอนตั้งค่าครั้งเดียวเพื่อให้ทำงานเองบน Cloud 24/7 (ใช้เวลา ~10 นาที, ค่าใช้จ่าย 0 บาท)

### ขั้นที่ 1: อัปโหลดขึ้น GitHub (ฟรี)
```bash
cd /Users/thosabhornisarankuranaayudhaya/.gemini/antigravity/scratch/thai-ai-tools-agent
git init -b main
git add .
git commit -m "Initial commit: ThaiAIHub Autonomous Agent"
# สร้าง Public Repository ใหม่บน github.com ชื่อ thai-ai-tools-agent แล้วรัน:
git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/thai-ai-tools-agent.git
git push -u origin main
```

### ขั้นที่ 2: เปิด GitHub Pages ให้เว็บออนไลน์ฟรี
1. เข้าไปที่ Repo บน GitHub → **Settings** → **Pages**
2. ตรง **Build and deployment → Source** เลือก **GitHub Actions**
3. แก้ไข `site_url` และ `contact_email` ใน `config/site.json` ให้เป็น URL GitHub Pages และอีเมลของคุณ

### ขั้นที่ 3: ใส่ API Key ฟรี (แนะนำให้ใช้ Gemini Free Tier = 0 บาท)
1. ไปที่ [Google AI Studio](https://aistudio.google.com/apikey) เพื่อสร้าง `GEMINI_API_KEY` (มีโควต้าฟรีต่อวันเพียงพอสำหรับรันวันละ 1 รอบ)
2. เข้า Repo บน GitHub → **Settings → Secrets and variables → Actions → New repository secret**
   - `GEMINI_API_KEY`: ใส่คีย์ที่ได้ (หรือใช้ `OPENROUTER_API_KEY` แทนได้)
   - *(ไม่บังคับ)* `DISCORD_WEBHOOK_URL` หรือ `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` เพื่อรับรายงานอัตโนมัติเข้ามือถือทุกเช้า

> เมื่อตั้งค่าเสร็จ GitHub Actions จะทำงานอัตโนมัติทุกวันเวลา **07:00 น. (เวลาไทย)** หรือกดทดสอบเองได้ทันทีที่แท็บ **Actions → ThaiAIHub Autonomous Agent & Deploy → Run workflow**

---

### ขั้นที่ 4: เปิดระบบเช็กอีเมล & ส่ง Pro Pack อัตโนมัติ 100% ตลอด 24 ชม. (ไม่ต้องใช้คน)
ระบบจะเช็กอีเมล `paulthosabhorn@gmail.com` ทุก 30 นาทีผ่าน Workflow `.github/workflows/auto-fulfill-email.yml` (ใช้ `BODY.PEEK[]` จึงไม่ยุ่งกับอีเมลส่วนตัวอื่นของคุณ และเก็บเฉพาะค่าแฮช SHA-256 เพื่อความปลอดภัยตาม PDPA)

1. เปิด **2-Step Verification** ในบัญชี Google (`paulthosabhorn@gmail.com`) แล้วไปที่ [Google App Passwords](https://myaccount.google.com/apppasswords) สร้างรหัสผ่านแอป 16 หลักชื่อ `ThaiAIHub Auto-Fulfill`
2. ตรวจสอบว่า Gmail เปิด IMAP ไว้แล้ว (Gmail → Settings → Forwarding and POP/IMAP → Enable IMAP)
3. เพิ่ม Secret ใน GitHub Repo (`Settings → Secrets and variables → Actions`):
   - `GMAIL_APP_PASSWORD`: ใส่รหัสผ่านแอป 16 หลัก (ห้ามใส่รหัสผ่าน Gmail หลัก และห้ามเขียนลงโค้ดเด็ดขาด)
   - `GEMINI_API_KEY`: ใช้ตรวจสลิปด้วย Gemini Vision Free Tier ฟรี 0 บาทตั้งแต่วันแรก (เช็กชื่อบัญชีผู้รับ `นายทศพร อิศรางกูร ณ อยุธยา`, ยอด ≥ 89 บาท, วันที่ไม่เกิน 7 วัน และกันสลิปซ้ำ)
   - *(แนะนำเมื่อเริ่มมีออเดอร์เยอะ)* เพิ่ม `SLIP_VERIFY_API_URL` + `SLIP_VERIFY_API_KEY` (เช่น SlipOK / EasySlip / Thunder) ระบบจะสลับไปตรวจสลิปกับฐานข้อมูลธนาคารไทยจริง 100% อัตโนมัติ

> ทดสอบระบบแพ็กไฟล์บนเครื่องก่อนอัปโหลดได้ทันที: `python3 -m agent.fulfillment --dry-run`

---

## ขั้นตอนเชื่อมต่อช่องทางรับเงิน (ล็อกเฉพาะ PromptPay กรุงไทยเท่านั้น)

ระบบนี้ถูกตั้งค่า **Payment Lock** ใน `config/monetization.json` ให้แสดงช่องทางรับชำระเงิน **เฉพาะบัญชีธนาคารกรุงไทย PromptPay (นายทศพร อิศรางกูร ณ อยุธยา)** จากไฟล์ `assets/promptpay-qr.jpg` เท่านั้น พร้อมตรวจสอบค่าแฮช SHA-256 ทุกรอบที่ Build เพื่อป้องกันไม่ให้ใครหรือบอทเปลี่ยนรูป QR ได้

1. **ขายสินค้าดิจิทัล "Pro Pack" ผ่าน PromptPay QR โดยตรง (ค่าธรรมเนียม 0%):**
   - เมื่อลูกค้าคลิกปุ่มสั่งซื้อบนเว็บ หน้าต่างจะเปิด **Thai QR PromptPay กรุงไทย** พร้อมชื่อบัญชีและคำเตือนให้โอนเข้าบัญชีนี้เท่านั้น
   - เปิดไฟล์ `exports/monthly-thai-ai-guide.html` ในเบราว์เซอร์ → พิมพ์เป็น PDF → เตรียมส่งคู่กับ `exports/thai-ai-tools-database.csv` และ `exports/thai-ai-tools-notion-import.csv` ให้ลูกค้าที่ส่งสลิปยืนยันทางอีเมล (แก้ `contact_email` ใน `config/site.json` เป็นอีเมลจริงของคุณ)
2. **รายได้จาก Affiliate (โปร่งใส + รับโอนเข้าบัญชีกรุงไทยของคุณตอนสมัครโปรแกรม):**
   - สมัครโปรแกรม Affiliate ซอฟต์แวร์ถูกกฎหมาย (เช่น Notion, Make, Canva) หรือ Shopee/Lazada Affiliate โดยผูกบัญชีรับเงินเป็น **บัญชีธนาคารกรุงไทยของคุณเท่านั้น**
   - นำลิงก์ Affiliate ไปใส่ใน `config/monetization.json` ระบบจะตรวจสอบนโยบายห้ามเว็บพนันและติดป้าย `Affiliate` (`rel="sponsored noopener noreferrer"`) ให้อัตโนมัติ
3. **นโยบายห้ามเว็บพนันออนไลน์เด็ดขาด (Zero-Tolerance Defense-in-Depth):**
   - ระบบตรวจสอบและบล็อกเว็บพนันออนไลน์ (สล็อต, บาคาร่า, คาสิโน, แทงบอล, หวยออนไลน์, ยูฟ่าเบท, เครดิตฟรี ฯลฯ) ทั้งในชื่อ/คำอธิบาย, รูปแบบโดเมน/ลิงก์ Redirect, เนื้อหาหน้าเว็บปลายทางจริง, ขั้นตอน AI สรุป และด่านสุดท้ายก่อนสร้างไฟล์เว็บ/CSV
4. **ข้อควรระวังด้านความเป็นส่วนตัวก่อนเปิด Repo/เว็บเป็นสาธารณะ:**
   - รูป QR PromptPay ใน `assets/promptpay-qr.jpg` จะถูกแสดงบนหน้าเว็บเพื่อให้ลูกค้าสแกนโอนเงินได้ หาก QR นี้ผูกกับเลขบัตรประชาชน (แทนเบอร์โทรหรือ PromptPay ร้านค้า/ถุงเงิน) แนะนำให้พิจารณาใช้ QR ร้านค้า/e-Wallet หรือยืนยันก่อนเผยแพร่สาธารณะครับ
5. **วิธีใช้งบตั้งต้น 100 บาทให้คุ้มที่สุด (ไม่ต้องจ่ายตั้งแต่วันแรก):**
   - **ช่วงเริ่มต้น (เดือนที่ 1):** จ่าย **0 บาท** ใช้ GitHub Pages + Gemini Free Tier ไปก่อน เพื่อพิสูจน์ว่ามีคนเข้าชมจริง
   - **เมื่อเริ่มมีคนเข้าเว็บ/ยอดขาย:** นำงบ 100 บาทไปจดโดเมนเนมปีแรกช่วงโปรโมชัน (~40–100 บาท เช่น `.xyz` / `.site` บน Porkbun หรือ Namecheap) มาผูกกับ GitHub Pages เพื่อเพิ่มความน่าเชื่อถือและอันดับ SEO

---

## คำสั่งรันและทดสอบบนเครื่องของคุณ

```bash
# 1. รัน Unit Tests ทั้งหมด (ตรวจ Budget Guard 100 บาท, ตัวกรองจริยธรรม, ความปลอดภัย HTML, การสร้างเว็บ/CSV)
python3 -m unittest discover -s tests -v

# 2. สร้างเว็บและสินค้าดิจิทัลแบบออฟไลน์ (ไม่ใช้เน็ต 0 บาท)
python3 -m agent.run --offline

# 3. รันแบบเต็มระบบ (ค้นหาข้อมูลจริงจาก GitHub/HN/RSS + ตรวจลิงก์ + สรุปภาษาไทย + สร้างเว็บ)
python3 -m agent.run

# 4. เปิดดูหน้าเว็บที่สร้างขึ้นบนเครื่อง (เปิด http://localhost:8000)
python3 -m http.server 8000 --directory site
```
