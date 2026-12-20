from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from agent.budget import BudgetGuard
from agent.ethics import check_tool_record_policy
from agent.sources import ResearchCandidate
from agent.utils import USER_AGENT, iso_now_bkk, make_slug
from agent.verifier import VerificationResult

VALID_CATEGORIES = ("writing", "research", "automation", "design", "coding", "business", "opensource")
VALID_PRICING = ("free", "freemium", "opensource", "paid")


def _build_prompt(candidate: ResearchCandidate, verification: VerificationResult) -> str:
    return f"""คุณคือบรรณาธิการเทคโนโลยีชาวไทยที่ซื่อสัตย์ ตรงไปตรงมา ไม่โฆษณาเกินจริง และไม่แต่งข้อมูลปลอม
วิเคราะห์ซอฟต์แวร์/เครื่องมือ AI ต่อไปนี้จากข้อมูลจริงที่ให้ไว้เท่านั้น และตอบกลับเป็น JSON object เดียว (ห้ามมี markdown fence)

ข้อมูลต้นทาง:
- ชื่อ: {candidate.name}
- URL ทางการ: {verification.final_url or candidate.url}
- แหล่งที่พบ: {candidate.source_name} ({candidate.source_url})
- Open-Source: {candidate.is_open_source}
- คำอธิบายต้นทาง: {candidate.raw_description}
- หัวข้อหน้าเว็บจริง: {verification.page_title}
- Meta Description หน้าเว็บจริง: {verification.meta_description}
- แท็ก: {', '.join(candidate.tags)}

กฎความซื่อสัตย์และนโยบายเด็ดขาด:
1. ห้ามแต่งตัวเลขราคาเอง หากไม่ทราบราคาที่แน่นอนให้ระบุว่า "ตรวจสอบราคาล่าสุดที่เว็บทางการ"
2. ต้องระบุทั้งจุดเด่น (pros_th) และข้อจำกัดอย่างตรงไปตรงมา (cons_th) อย่างละ 2-3 ข้อ
3. นโยบายเด็ดขาด (ZERO TOLERANCE): ห้ามเว็บพนันออนไลน์ คาสิโน สล็อต บาคาร่า แทงบอล หวยออนไลน์ โปรแกรมสูตรพนัน สแปม มัลแวร์ หรือการหลอกลวงทุกรูปแบบ หากมีความเกี่ยวข้องแม้แต่นิดเดียว ต้องตั้ง is_legitimate_useful_tool = false ทันที

รูปแบบ JSON ที่ต้องส่งกลับ:
{{
  "is_legitimate_useful_tool": true,
  "category": "หนึ่งใน {list(VALID_CATEGORIES)}",
  "pricing_tier": "หนึ่งใน {list(VALID_PRICING)}",
  "pricing_note_th": "สรุปเงื่อนไขราคา/แพ็กเกจฟรีอย่างซื่อสัตย์เป็นภาษาไทย",
  "tagline_th": "คำอธิบายสั้น 1 บรรทัดภาษาไทย (ไม่เกิน 110 ตัวอักษร)",
  "summary_th": "สรุปการใช้งานจริงสำหรับคนทำงานหรือธุรกิจไทย 2-3 ประโยค",
  "pros_th": ["จุดเด่น 1", "จุดเด่น 2"],
  "cons_th": ["ข้อจำกัด/ข้อควรรู้ 1", "ข้อจำกัด/ข้อควรรู้ 2"],
  "best_for_th": "กลุ่มผู้ใช้ที่เหมาะกับเครื่องมือนี้",
  "thai_support": "ดีมาก | ดี | ปานกลาง | อินเทอร์เฟซอังกฤษ (ใช้งานข้อมูลไทยได้)",
  "value_score": 8.2
}}"""


def _extract_json_object(text: str) -> dict[str, Any] | None:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None


def _call_gemini(prompt: str, model: str, api_key: str, timeout: int = 20) -> tuple[str, int, int]:
    clean_key = re.sub(r"\s+", "", api_key or "")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen_cfg: dict[str, Any] = {
        "temperature": 0.2,
        "responseMimeType": "application/json",
        "maxOutputTokens": 800,
        "thinkingConfig": {"thinkingBudget": 0},
    }
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": gen_cfg,
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": clean_key,
        "User-Agent": USER_AGENT,
    }

    def _do_request() -> dict[str, Any]:
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))

    try:
        data = _do_request()
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")[:260]
        except Exception:
            pass
        # Retry once without thinkingConfig only if the error mentions thinkingConfig
        if exc.code == 400 and "thinking" in err_body.lower() and "thinkingConfig" in gen_cfg:
            gen_cfg.pop("thinkingConfig", None)
            try:
                data = _do_request()
            except urllib.error.HTTPError as exc2:
                err_body2 = ""
                try:
                    err_body2 = exc2.read().decode("utf-8", errors="replace")[:260]
                except Exception:
                    pass
                raise urllib.error.URLError(f"HTTP {exc2.code}: {err_body2}") from exc2
        else:
            raise urllib.error.URLError(f"HTTP {exc.code}: {err_body}") from exc

    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    text = parts[0].get("text", "") if parts else ""
    usage = data.get("usageMetadata") or {}
    in_tokens = int(usage.get("promptTokenCount") or max(1, len(prompt) // 4))
    out_tokens = int(usage.get("candidatesTokenCount") or max(1, len(text) // 4))
    return text, in_tokens, out_tokens


def _call_openrouter(prompt: str, model: str, api_key: str, timeout: int = 20) -> tuple[str, int, int]:
    url = "https://openrouter.ai/api/v1/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": prompt}],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")[:260]
        except Exception:
            pass
        raise urllib.error.URLError(f"HTTP {exc.code}: {err_body}") from exc

    choices = data.get("choices") or []
    text = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
    usage = data.get("usage") or {}
    in_tokens = int(usage.get("prompt_tokens") or max(1, len(prompt) // 4))
    out_tokens = int(usage.get("completion_tokens") or max(1, len(text) // 4))
    return text, in_tokens, out_tokens


def _rule_based_category(text: str, is_open_source: bool) -> str:
    lowered = text.lower()
    if any(k in lowered for k in ("workflow", "automation", "agent", "cron", "webhook", "zapier")):
        return "automation"
    if any(k in lowered for k in ("design", "image", "video", "slide", "audio", "voice", "canvas")):
        return "design"
    if any(k in lowered for k in ("code", "coding", "developer", "cli", "ide", "github", "sdk", "api")):
        return "coding"
    if any(k in lowered for k in ("research", "search", "paper", "pdf", "rag", "transcrib")):
        return "research"
    if any(k in lowered for k in ("write", "writing", "note", "markdown", "translate", "doc")):
        return "writing"
    if any(k in lowered for k in ("business", "crm", "marketing", "finance", "invoice", "sales")):
        return "business"
    return "opensource" if is_open_source else "research"


def _rule_based_enrich(candidate: ResearchCandidate, verification: VerificationResult) -> dict[str, Any]:
    """Zero-cost deterministic fallback when no AI key is configured or budget cap is reached."""
    combined = f"{candidate.name} {candidate.raw_description} {verification.meta_description} {' '.join(candidate.tags)}"
    category = _rule_based_category(combined, candidate.is_open_source)
    pricing_tier = "opensource" if candidate.is_open_source else "freemium"
    pricing_note = (
        "ซอฟต์แวร์ Open-Source (ตรวจสอบสัญญาอนุญาตและเงื่อนไขการใช้งานล่าสุดที่เว็บทางการ)"
        if candidate.is_open_source
        else "ตรวจสอบแพ็กเกจฟรีและราคาล่าสุดที่เว็บไซต์ทางการ"
    )
    source_desc = (verification.meta_description or candidate.raw_description).strip()
    now_iso = iso_now_bkk()

    score = 8.0
    if candidate.stars and candidate.stars >= 2000:
        score = 8.7
    elif candidate.stars and candidate.stars >= 500:
        score = 8.3
    elif candidate.hn_points and candidate.hn_points >= 80:
        score = 8.4

    return {
        "slug": make_slug(candidate.name),
        "name": candidate.name.strip(),
        "url": verification.final_url or candidate.url,
        "category": category,
        "pricing_tier": pricing_tier,
        "pricing_note_th": pricing_note,
        "tagline_th": f"เครื่องมือที่ค้นพบอัตโนมัติจาก {candidate.source_name}: {source_desc[:95]}",
        "summary_th": (
            f"ค้นพบและตรวจสอบลิงก์อัตโนมัติจากแหล่งข้อมูลสาธารณะ ({candidate.source_name}) "
            f"รายละเอียดต้นทาง: {source_desc[:240]}"
        ),
        "pros_th": [
            f"ผ่านการตรวจสอบว่าลิงก์ทางการใช้งานได้จริง และมีชุมชน/แหล่งอ้างอิงชัดเจน ({candidate.source_name})",
            "เป็นเครื่องมือ Open-Source ที่ตรวจสอบโค้ดและต่อยอดได้"
            if candidate.is_open_source
            else "สามารถเข้าไปทดลองดูรายละเอียดและเงื่อนไขจากผู้พัฒนาได้โดยตรง",
        ],
        "cons_th": [
            "สรุปเบื้องต้นจากโหมดอัตโนมัติแบบประหยัดงบ (0 บาท) ควรตรวจสอบฟีเจอร์และราคาล่าสุดจากเว็บทางการก่อนใช้งานจริง",
            "อินเทอร์เฟซหลักมักเป็นภาษาอังกฤษ ควรทดสอบการรองรับภาษาไทยกับงานของคุณก่อน",
        ],
        "best_for_th": "ผู้ที่มองหาเครื่องมือ AI และซอฟต์แวร์รุ่นใหม่ที่เพิ่งได้รับความสนใจในชุมชนเทคโนโลยี",
        "thai_support": "รอการทดสอบเพิ่มเติม (ตรวจสอบที่เว็บทางการ)",
        "value_score": score,
        "source_name": candidate.source_name,
        "source_url": candidate.source_url,
        "is_open_source": candidate.is_open_source,
        "stars": candidate.stars,
        "hn_points": candidate.hn_points,
        "verified_status": "verified",
        "enriched_by": "rule-based-zero-cost",
        "added_at": now_iso,
        "last_verified_at": now_iso,
    }


def enrich_candidate(
    candidate: ResearchCandidate,
    verification: VerificationResult,
    agent_config: dict[str, Any],
    budget_guard: BudgetGuard,
) -> tuple[dict[str, Any] | None, str]:
    """Enrich a verified candidate in Thai using AI within BudgetGuard, or fallback cleanly at 0 THB."""
    provider_cfg = agent_config.get("ai_provider", {})
    provider = str(provider_cfg.get("provider", "gemini")).lower()
    fallback_allowed = bool(provider_cfg.get("fallback_to_rule_based_when_capped", True))

    gemini_key = re.sub(r"\s+", "", os.environ.get("GEMINI_API_KEY", ""))
    openrouter_key = re.sub(r"\s+", "", os.environ.get("OPENROUTER_API_KEY", ""))
    # Auto-route if an OpenRouter key (sk-or-...) was placed into GEMINI_API_KEY
    if gemini_key.startswith("sk-or-"):
        if not openrouter_key:
            openrouter_key = gemini_key
        gemini_key = ""

    provider_attempts: list[tuple[str, str, str, bool]] = []
    gemini_model = str(provider_cfg.get("gemini_model", "gemini-2.5-flash"))
    openrouter_model = str(provider_cfg.get("openrouter_model", "openrouter/free"))
    gemini_free = os.environ.get("AI_PAID_TIER", "").lower() != "true"
    openrouter_free = (":free" in openrouter_model) or (openrouter_model == "openrouter/free")

    if provider == "openrouter":
        if openrouter_key:
            provider_attempts.append(("openrouter", openrouter_model, openrouter_key, openrouter_free))
        if gemini_key:
            provider_attempts.append(("gemini", gemini_model, gemini_key, gemini_free))
    else:
        if gemini_key:
            provider_attempts.append(("gemini", gemini_model, gemini_key, gemini_free))
        if openrouter_key:
            provider_attempts.append(("openrouter", openrouter_model, openrouter_key, openrouter_free))

    for chosen_provider, chosen_model, api_key, is_free_tier in provider_attempts:
        decision = budget_guard.can_call_ai(is_free_tier=is_free_tier)
        if decision.allowed:
            prompt = _build_prompt(candidate, verification)
            try:
                if chosen_provider == "gemini":
                    raw_text, in_tok, out_tok = _call_gemini(prompt, chosen_model, api_key)
                else:
                    raw_text, in_tok, out_tok = _call_openrouter(prompt, chosen_model, api_key)

                budget_guard.record_usage(
                    provider=chosen_provider,
                    model=chosen_model,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    is_free_tier=is_free_tier,
                    note=f"enrich:{candidate.name}",
                )
                parsed = _extract_json_object(raw_text)
                if parsed is not None:
                    if parsed.get("is_legitimate_useful_tool") is False:
                        return None, "AI คัดกรองออกเนื่องจากไม่ผ่านเกณฑ์ประโยชน์/ความน่าเชื่อถือ"

                    category = str(parsed.get("category", "research"))
                    if category not in VALID_CATEGORIES:
                        category = _rule_based_category(candidate.raw_description, candidate.is_open_source)

                    pricing = str(parsed.get("pricing_tier", "freemium"))
                    if pricing not in VALID_PRICING:
                        pricing = "opensource" if candidate.is_open_source else "freemium"

                    raw_score = parsed.get("value_score", 8.0)
                    try:
                        score = round(min(9.5, max(6.0, float(raw_score))), 1)
                    except (TypeError, ValueError):
                        score = 8.0

                    pros = [str(x).strip() for x in (parsed.get("pros_th") or []) if str(x).strip()][:4]
                    cons = [str(x).strip() for x in (parsed.get("cons_th") or []) if str(x).strip()][:4]
                    if not pros:
                        pros = ["ผ่านการตรวจสอบลิงก์ทางการและแหล่งข้อมูลสาธารณะแล้ว"]
                    if not cons:
                        cons = ["ควรตรวจสอบเงื่อนไขการใช้งานและราคาล่าสุดจากเว็บทางการก่อนตัดสินใจ"]

                    now_iso = iso_now_bkk()
                    record = {
                        "slug": make_slug(candidate.name),
                        "name": candidate.name.strip(),
                        "url": verification.final_url or candidate.url,
                        "category": category,
                        "pricing_tier": pricing,
                        "pricing_note_th": str(
                            parsed.get("pricing_note_th") or "ตรวจสอบราคาล่าสุดที่เว็บทางการ"
                        ).strip(),
                        "tagline_th": str(parsed.get("tagline_th") or candidate.raw_description[:100]).strip(),
                        "summary_th": str(parsed.get("summary_th") or candidate.raw_description[:240]).strip(),
                        "pros_th": pros,
                        "cons_th": cons,
                        "best_for_th": str(parsed.get("best_for_th") or "คนทำงานและผู้สนใจเทคโนโลยี AI").strip(),
                        "thai_support": str(parsed.get("thai_support") or "ตรวจสอบที่เว็บทางการ").strip(),
                        "value_score": score,
                        "source_name": candidate.source_name,
                        "source_url": candidate.source_url,
                        "is_open_source": candidate.is_open_source,
                        "stars": candidate.stars,
                        "hn_points": candidate.hn_points,
                        "verified_status": "verified",
                        "enriched_by": f"{chosen_provider}:{chosen_model}",
                        "added_at": now_iso,
                        "last_verified_at": now_iso,
                    }
                    post_check = check_tool_record_policy(record)
                    if not post_check.accepted:
                        return None, post_check.reason
                    return (
                        record,
                        f"สรุปภาษาไทยด้วย {chosen_provider} ({chosen_model}) เรียบร้อย",
                    )
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                print(f"[enricher] {chosen_provider} fallback ({candidate.name}): {exc}")
                if not fallback_allowed:
                    return None, f"เรียก AI ไม่สำเร็จ: {exc}"
        elif not fallback_allowed:
            return None, f"งบประมาณ/โควต้าไม่อนุญาต: {decision.reason}"

    fallback_record = _rule_based_enrich(candidate, verification)
    post_check = check_tool_record_policy(fallback_record)
    if not post_check.accepted:
        return None, post_check.reason
    return fallback_record, "ใช้โหมดสรุปอัตโนมัติแบบประหยัด 0 บาท (ไม่เสียค่า API)"
