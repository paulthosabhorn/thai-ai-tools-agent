#!/usr/bin/env bash
set -euo pipefail

REPO="paulthosabhorn/thai-ai-tools-agent"
GH_BIN="${GH_BIN:-/opt/homebrew/bin/gh}"

echo "=== ThaiAIHub: ตั้งค่า GitHub Secrets ภายใน 15 วินาที ==="
echo "ระบบจะไม่บันทึกคีย์ลงไฟล์ในเครื่อง แต่ส่งตรงเข้า GitHub Secrets ของ $REPO อย่างปลอดภัย"
echo "(ตัวไหนยังไม่ใช้ กด Enter ข้ามได้ทุกข้อ)"
echo ""

read -r -s -p "1) GEMINI_API_KEY (สร้างฟรี Free Tier ในโปรเจกต์ใหม่ที่ https://aistudio.google.com/apikey — ข้ามได้): " GEMINI_KEY
echo ""
if [[ -n "$GEMINI_KEY" ]]; then
  printf "%s" "$GEMINI_KEY" | "$GH_BIN" secret set GEMINI_API_KEY -R "$REPO"
  echo "   ✓ บันทึก GEMINI_API_KEY เรียบร้อย"
fi

read -r -s -p "1b) OPENROUTER_API_KEY (ทางเลือกฟรี 0 บาท ไม่ต้องผูกบัตร https://openrouter.ai/keys — ข้ามได้): " OR_KEY
echo ""
if [[ -n "$OR_KEY" ]]; then
  printf "%s" "$OR_KEY" | "$GH_BIN" secret set OPENROUTER_API_KEY -R "$REPO"
  echo "   ✓ บันทึก OPENROUTER_API_KEY เรียบร้อย"
fi

read -r -s -p "2) GMAIL_APP_PASSWORD 16 หลักของ paulthosabhorn@gmail.com (https://myaccount.google.com/apppasswords): " GMAIL_PW
echo ""
if [[ -n "$GMAIL_PW" ]]; then
  GMAIL_PW_CLEAN="${GMAIL_PW// /}"
  printf "%s" "$GMAIL_PW_CLEAN" | "$GH_BIN" secret set GMAIL_APP_PASSWORD -R "$REPO"
  echo "   ✓ บันทึก GMAIL_APP_PASSWORD เรียบร้อย"
fi

read -r -p "3) FB_PAGE_ID (เลข ID เพจ Facebook สำหรับโพสต์อัตโนมัติทุกเช้า — ข้ามได้): " FB_ID
if [[ -n "$FB_ID" ]]; then
  printf "%s" "$FB_ID" | "$GH_BIN" secret set FB_PAGE_ID -R "$REPO"
  echo "   ✓ บันทึก FB_PAGE_ID เรียบร้อย"
fi

read -r -s -p "4) FB_PAGE_ACCESS_TOKEN (โทเค็นเพจจาก developers.facebook.com — ข้ามได้): " FB_TOKEN
echo ""
if [[ -n "$FB_TOKEN" ]]; then
  printf "%s" "$FB_TOKEN" | "$GH_BIN" secret set FB_PAGE_ACCESS_TOKEN -R "$REPO"
  echo "   ✓ บันทึก FB_PAGE_ACCESS_TOKEN เรียบร้อย"
fi

read -r -s -p "5) TELEGRAM_BOT_TOKEN (แจ้งเตือนยอดขาย/โพสต์เข้า Channel — ข้ามได้): " TG_TOKEN
echo ""
if [[ -n "$TG_TOKEN" ]]; then
  printf "%s" "$TG_TOKEN" | "$GH_BIN" secret set TELEGRAM_BOT_TOKEN -R "$REPO"
  echo "   ✓ บันทึก TELEGRAM_BOT_TOKEN เรียบร้อย"
fi

read -r -p "6) TELEGRAM_CHANNEL_ID (เช่น @thaiaihub — ข้ามได้): " TG_CH
if [[ -n "$TG_CH" ]]; then
  printf "%s" "$TG_CH" | "$GH_BIN" secret set TELEGRAM_CHANNEL_ID -R "$REPO"
  echo "   ✓ บันทึก TELEGRAM_CHANNEL_ID เรียบร้อย"
fi

echo ""
echo "สถานะ Secrets ปัจจุบันบน GitHub:"
"$GH_BIN" secret list -R "$REPO"
echo ""
echo "เสร็จเรียบร้อย! Agent จะทำงานอัตโนมัติ (วิจัย + โพสต์เพจ Facebook + เช็กเมลส่ง Pro Pack) 24 ชม. ทันทีครับ"
