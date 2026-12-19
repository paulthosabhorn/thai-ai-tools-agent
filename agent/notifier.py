from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from agent.utils import USER_AGENT


def send_run_summary(report: dict[str, Any]) -> list[str]:
    """Optionally notify the owner via Discord or Telegram webhook if credentials are set in env."""
    notes: list[str] = []
    budget = report.get("budget", {})
    added_names = [t["name"] for t in report.get("newly_added", [])]
    added_text = ", ".join(added_names) if added_names else "ไม่มีรายการใหม่ (ข้อมูลเดิมสดใหม่แล้ว)"

    message = (
        f"🤖 รายงาน ThaiAIHub Autonomous Agent\n"
        f"• เครื่องมือทั้งหมดในระบบ: {report.get('total_tools', 0)} รายการ\n"
        f"• ค้นพบและเพิ่มใหม่รอบนี้: {len(added_names)} รายการ ({added_text})\n"
        f"• งบ AI เดือนนี้: {budget.get('spent_thb', 0):.2f} / {budget.get('monthly_cap_thb', 100):.2f} บาท\n"
        f"• คงเหลืองบ: {budget.get('remaining_thb', 100):.2f} บาท"
    )

    discord_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if discord_url.startswith("https://"):
        try:
            req = urllib.request.Request(
                discord_url,
                data=json.dumps({"content": message}).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10):
                notes.append("ส่งแจ้งเตือนไป Discord สำเร็จ")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            notes.append(f"ส่ง Discord ไม่สำเร็จ: {exc}")

    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat:
        try:
            tg_url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
            req = urllib.request.Request(
                tg_url,
                data=json.dumps({"chat_id": tg_chat, "text": message}).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10):
                notes.append("ส่งแจ้งเตือนไป Telegram สำเร็จ")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            notes.append(f"ส่ง Telegram ไม่สำเร็จ: {exc}")

    return notes
