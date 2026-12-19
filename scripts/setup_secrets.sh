#!/usr/bin/env bash
set -euo pipefail

REPO="paulthosabhorn/thai-ai-tools-agent"
GH_BIN="${GH_BIN:-/opt/homebrew/bin/gh}"

echo "=== ThaiAIHub: ตั้งค่า GitHub Secrets ภายใน 10 วินาที ==="
echo "ระบบจะไม่บันทึกคีย์ลงไฟล์ในเครื่อง แต่จะส่งตรงเข้า GitHub Secrets ของ $REPO ทันที"
echo ""

read -r -s -p "1) วาง GEMINI_API_KEY (สร้างฟรีที่ https://aistudio.google.com/apikey — กด Enter ข้ามได้): " GEMINI_KEY
echo ""
if [[ -n "$GEMINI_KEY" ]]; then
  printf "%s" "$GEMINI_KEY" | "$GH_BIN" secret set GEMINI_API_KEY -R "$REPO"
  echo "   ✓ บันทึก GEMINI_API_KEY เรียบร้อย"
fi

read -r -s -p "2) วาง GMAIL_APP_PASSWORD 16 หลักของ paulthosabhorn@gmail.com (สร้างที่ https://myaccount.google.com/apppasswords — กด Enter ข้ามได้): " GMAIL_PW
echo ""
if [[ -n "$GMAIL_PW" ]]; then
  GMAIL_PW_CLEAN="${GMAIL_PW// /}"
  printf "%s" "$GMAIL_PW_CLEAN" | "$GH_BIN" secret set GMAIL_APP_PASSWORD -R "$REPO"
  echo "   ✓ บันทึก GMAIL_APP_PASSWORD เรียบร้อย"
fi

echo ""
echo "สถานะ Secrets ปัจจุบันบน GitHub:"
"$GH_BIN" secret list -R "$REPO"
echo ""
echo "เสร็จเรียบร้อย! ระบบจะทำงานอัตโนมัติ 24 ชม. ทันทีครับ"
