from __future__ import annotations

import copy
import hashlib
import io
import json
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from agent.budget import BudgetGuard
from agent.builder import build_site
from agent.enricher import enrich_candidate
from agent.ethics import check_text_policy, check_url_policy, evaluate_candidate, verify_payment_lock
from agent.exporter import generate_exports
from agent.fulfillment import (
    IncomingOrderEmail,
    SlipClaim,
    _load_ledger,
    build_pro_pack_zip_bytes,
    process_order_email,
    run_email_fulfillment,
)
from agent.promoter import build_promo_bundle, publish_auto_promotions
from agent.run import run_pipeline
from agent.sources import ResearchCandidate
from agent.utils import CONFIG_DIR, DATA_DIR, ROOT_DIR, is_safe_public_url, load_json, now_bkk
from agent.verifier import VerificationResult


class TestBudgetGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_free_tier_only_blocks_paid_calls(self) -> None:
        cfg = {
            "budget": {
                "monthly_cap_thb": 100.0,
                "free_tier_only": True,
                "max_ai_calls_per_run": 5,
                "max_ai_calls_per_month": 50,
            }
        }
        guard = BudgetGuard(cfg, ledger_path=self.tmp / "ledger.json")
        self.assertTrue(guard.can_call_ai(is_free_tier=True).allowed)
        self.assertFalse(guard.can_call_ai(is_free_tier=False).allowed)

    def test_daily_call_cap_blocks_excess_calls(self) -> None:
        cfg = {
            "budget": {
                "monthly_cap_thb": 100.0,
                "free_tier_only": True,
                "max_ai_calls_per_run": 10,
                "max_ai_calls_per_day": 2,
                "max_ai_calls_per_month": 50,
            }
        }
        guard = BudgetGuard(cfg, ledger_path=self.tmp / "daily_ledger.json")
        guard.record_usage("gemini", "gemini-2.5-flash", 1000, 300, is_free_tier=True)
        guard.record_usage("gemini", "gemini-2.5-flash", 1000, 300, is_free_tier=True)
        blocked = guard.can_call_ai(is_free_tier=True)
        self.assertFalse(blocked.allowed)
        self.assertIn("ต่อวัน", blocked.reason)

    def test_hard_cap_100_thb_never_exceeded(self) -> None:
        cfg = {
            "budget": {
                "monthly_cap_thb": 100.0,
                "thb_per_usd": 35.0,
                "free_tier_only": False,
                "max_ai_calls_per_run": 100,
                "max_ai_calls_per_month": 500,
            },
            "ai_provider": {
                "estimated_usd_per_1m_input_tokens": 1000.0,  # exaggerated cost to test cap
                "estimated_usd_per_1m_output_tokens": 1000.0,
            },
        }
        guard = BudgetGuard(cfg, ledger_path=self.tmp / "ledger.json")
        # 1,000 input + 1,000 output tokens at $1000/1M = $2 = 70 THB
        first = guard.can_call_ai(1000, 1000, is_free_tier=False)
        self.assertTrue(first.allowed)
        guard.record_usage("test", "paid-model", 1000, 1000, is_free_tier=False)

        # Second call would push to 140 THB > 100 THB cap -> MUST BE BLOCKED!
        second = guard.can_call_ai(1000, 1000, is_free_tier=False)
        self.assertFalse(second.allowed)
        summary = guard.get_summary()
        self.assertLessEqual(summary["spent_thb"], 100.0)
        self.assertAlmostEqual(summary["spent_thb"], 70.0, places=1)
        self.assertAlmostEqual(summary["remaining_thb"], 30.0, places=1)


class TestEthicsAndSecurity(unittest.TestCase):
    def test_ssrf_and_scheme_guard(self) -> None:
        self.assertTrue(is_safe_public_url("https://notebooklm.google.com/"))
        self.assertFalse(is_safe_public_url("javascript:alert(1)"))
        self.assertFalse(is_safe_public_url("http://127.0.0.1:8080/admin"))
        self.assertFalse(is_safe_public_url("http://localhost/secret"))
        self.assertFalse(is_safe_public_url("http://192.168.1.1/"))

    def test_blocks_scam_gambling_shorteners_and_duplicates(self) -> None:
        existing_urls = {"https://example.com/tool"}
        existing_domains = {"example.com"}
        existing_slugs = {"existing-tool"}

        scam = ResearchCandidate(
            name="Easy AI Cash",
            url="https://scamtool.org",
            raw_description="Guaranteed profit get rich quick AI trading bot",
            source_name="Test",
            source_url="https://scamtool.org",
        )
        self.assertFalse(evaluate_candidate(scam, existing_urls, existing_domains, existing_slugs).accepted)

        shortener = ResearchCandidate(
            name="Mystery AI Tool",
            url="https://bit.ly/abc123",
            raw_description="AI workflow automation tool",
            source_name="Test",
            source_url="https://bit.ly/abc123",
        )
        self.assertFalse(evaluate_candidate(shortener, existing_urls, existing_domains, existing_slugs).accepted)

        dup = ResearchCandidate(
            name="Another Page",
            url="https://www.example.com/other",
            raw_description="AI productivity app",
            source_name="Test",
            source_url="https://www.example.com/other",
        )
        self.assertFalse(evaluate_candidate(dup, existing_urls, existing_domains, existing_slugs).accepted)

        # Ensure blog/article URLs and narrative headlines are rejected as software tools
        blog_cand = ResearchCandidate(
            name="Mapping the AI Evaluation Ecosystem: Expertise, Access and Openness",
            url="https://huggingface.co/blog/mapping-evaluation-ecosystem",
            raw_description="AI research blog post",
            source_name="RSS",
            source_url="https://huggingface.co/blog/mapping-evaluation-ecosystem",
        )
        self.assertFalse(evaluate_candidate(blog_cand, existing_urls, existing_domains, existing_slugs).accepted)

        legit = ResearchCandidate(
            name="DocuFlow Open",
            url="https://docuflow.dev",
            raw_description="Open-source AI PDF summary and workflow tool for teams",
            source_name="GitHub Public API",
            source_url="https://github.com/org/docuflow",
            is_open_source=True,
        )
        self.assertTrue(evaluate_candidate(legit, existing_urls, existing_domains, existing_slugs).accepted)

    def test_zero_tolerance_online_gambling_filters(self) -> None:
        gambling_urls = [
            "https://ufa888.com/",
            "https://pgslot999.net/ai-bot",
            "https://789bet.co/register",
            "https://sexybaccarat.org/",
            "https://super-slot.io/free",
            "https://my-casino-ai.com/",
            "https://huayonline.net/",
        ]
        for bad_url in gambling_urls:
            res = check_url_policy(bad_url)
            self.assertFalse(res.accepted, f"Should block gambling URL: {bad_url}")
            self.assertTrue(res.policy_violation)

        gambling_texts = [
            "AI ช่วยทำนายสูตรบาคาร่า แม่น 99%",
            "ระบบปั่นสล็อตอัตโนมัติ เว็บตรงไม่ผ่านเอเย่นต์ ฝากถอนไม่มีขั้นต่ำ",
            "ทีเด็ดบอล แทงบอลออนไลน์ คาสิโนสด ยูฟ่าเบท",
            "หวยออนไลน์ หวยยี่กี แจกเครดิตฟรี",
            "Automated online sportsbook betting and roulette assistant",
        ]
        for bad_text in gambling_texts:
            res = check_text_policy(bad_text)
            self.assertFalse(res.accepted, f"Should block gambling text: {bad_text}")
            self.assertTrue(res.policy_violation)

        # Ensure zero false positives on all 18 curated seed tools
        seed_tools = load_json(DATA_DIR / "seed_tools.json")
        self.assertEqual(len(seed_tools), 18)
        for tool in seed_tools:
            pol = check_text_policy(
                f"{tool['name']} {tool['tagline_th']} {tool['summary_th']} {' '.join(tool['pros_th'])}"
            )
            self.assertTrue(pol.accepted, f"False positive on seed tool {tool['slug']}: {pol.reason}")
            self.assertTrue(check_url_policy(tool["url"]).accepted, f"False positive URL on {tool['slug']}")

        # Ensure zero false positives on legitimate tech domains containing 'bet'/'beta'
        safe_urls = [
            "https://alphabet.xyz/",
            "https://better-auth.com/",
            "https://beta.openai.com/",
            "https://notebooklm.google.com/",
        ]
        for ok_url in safe_urls:
            self.assertTrue(check_url_policy(ok_url).accepted, f"False positive on safe URL: {ok_url}")


class TestPaymentChannelLock(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_valid_promptpay_lock_passes(self) -> None:
        mon_cfg = load_json(CONFIG_DIR / "monetization.json")
        qr_path = verify_payment_lock(mon_cfg, root_dir=ROOT_DIR)
        self.assertTrue(qr_path.exists())

    def test_tampered_qr_image_fails_build(self) -> None:
        mon_cfg = copy.deepcopy(load_json(CONFIG_DIR / "monetization.json"))
        fake_assets = self.tmp / "assets"
        fake_assets.mkdir(parents=True)
        (fake_assets / "promptpay-qr.jpg").write_bytes(b"TAMPERED-QR-BYTES")
        with self.assertRaises(ValueError):
            verify_payment_lock(mon_cfg, root_dir=self.tmp)

    def test_disallowed_external_checkout_fails_lock(self) -> None:
        mon_cfg = copy.deepcopy(load_json(CONFIG_DIR / "monetization.json"))
        mon_cfg["digital_product"]["gumroad_url"] = "https://gumroad.com/l/unauthorized"
        with self.assertRaises(ValueError):
            verify_payment_lock(mon_cfg, root_dir=ROOT_DIR)

    def test_final_build_gate_strips_injected_gambling_tool_and_affiliate(self) -> None:
        site_cfg = load_json(CONFIG_DIR / "site.json")
        mon_cfg = copy.deepcopy(load_json(CONFIG_DIR / "monetization.json"))
        mon_cfg["tool_affiliates"]["clean-tool"] = {"affiliate_url": "https://ufa888.com/?ref=bad"}

        injected_tools = [
            {
                "slug": "clean-tool",
                "name": "Clean AI Helper",
                "url": "https://clean-ai.example.org/",
                "category": "research",
                "pricing_tier": "free",
                "pricing_note_th": "ฟรี 100%",
                "tagline_th": "เครื่องมือช่วยสรุปงานวิจัย",
                "summary_th": "ใช้งานสุจริต",
                "pros_th": ["ฟรี"],
                "cons_th": ["ต้องต่อเน็ต"],
                "best_for_th": "คนทำงาน",
                "thai_support": "ดี",
                "value_score": 9.0,
                "source_name": "Test",
                "source_url": "https://clean-ai.example.org/",
                "is_open_source": True,
                "verified_status": "verified",
                "added_at": "2026-12-19T00:00:00+07:00",
                "last_verified_at": "2026-12-19T00:00:00+07:00",
            },
            {
                "slug": "bad-slot-bot",
                "name": "AI สูตรสล็อตแตกง่าย",
                "url": "https://pgslot888.com/",
                "category": "automation",
                "pricing_tier": "free",
                "pricing_note_th": "เครดิตฟรี",
                "tagline_th": "เว็บตรงไม่ผ่านเอเย่นต์",
                "summary_th": "บาคาร่า สล็อต",
                "pros_th": ["พนัน"],
                "cons_th": ["ผิดกฎหมาย"],
                "best_for_th": "นักพนัน",
                "thai_support": "ดี",
                "value_score": 9.9,
                "source_name": "Injected",
                "source_url": "https://pgslot888.com/",
                "is_open_source": False,
                "verified_status": "verified",
                "added_at": "2026-12-19T00:00:00+07:00",
                "last_verified_at": "2026-12-19T00:00:00+07:00",
            },
        ]
        budget = {"spent_thb": 0.0, "monthly_cap_thb": 100.0, "remaining_thb": 100.0}
        exp_dir = self.tmp / "exports"
        site_dir = self.tmp / "site"
        generate_exports(injected_tools, [], site_cfg, mon_cfg, budget, exports_dir=exp_dir)
        build_info = build_site(injected_tools, [], site_cfg, mon_cfg, budget, site_dir=site_dir, exports_dir=exp_dir)

        self.assertEqual(build_info["published_tools"], 1)
        self.assertFalse((site_dir / "tools" / "bad-slot-bot.html").exists())
        csv_text = (exp_dir / "thai-ai-tools-database.csv").read_text(encoding="utf-8-sig")
        self.assertNotIn("pgslot888", csv_text)
        self.assertNotIn("สล็อต", csv_text)

        # Gambling affiliate URL must be rejected -> falls back to clean official URL
        clean_html = (site_dir / "tools" / "clean-tool.html").read_text(encoding="utf-8")
        self.assertNotIn("ufa888.com", clean_html)
        self.assertIn("https://clean-ai.example.org/", clean_html)

        # Verify PromptPay QR copied into site matches locked SHA-256 exactly
        expected_sha = mon_cfg["payment_lock"]["qr_sha256"]
        built_qr = site_dir / "assets" / "promptpay-qr.jpg"
        self.assertTrue(built_qr.exists())
        self.assertEqual(hashlib.sha256(built_qr.read_bytes()).hexdigest(), expected_sha)

        index_html = (site_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn("นายทศพร อิศรางกูร ณ อยุธยา", index_html)
        self.assertIn("assets/promptpay-qr.jpg", index_html)
        self.assertIn("payment-dialog", index_html)


class TestEnricherAndEndToEndBuild(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_zero_cost_fallback_enricher(self) -> None:
        agent_cfg = load_json(CONFIG_DIR / "agent.json")
        guard = BudgetGuard(agent_cfg, ledger_path=self.tmp / "ledger.json")
        cand = ResearchCandidate(
            name="FlowMate AI",
            url="https://flowmate.dev",
            raw_description="Open-source workflow automation agent for spreadsheets and email",
            source_name="GitHub Public API",
            source_url="https://github.com/example/flowmate",
            is_open_source=True,
            stars=1200,
        )
        ver = VerificationResult(
            ok=True,
            status_code=200,
            final_url="https://flowmate.dev",
            page_title="FlowMate AI",
            meta_description="Automate repetitive tasks with open-source agents.",
        )
        result, _ = enrich_candidate(cand, ver, agent_cfg, guard)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["category"], "automation")
        self.assertEqual(result["pricing_tier"], "opensource")
        self.assertEqual(guard.get_summary()["spent_thb"], 0.0)

    def test_xss_escaping_and_affiliate_disclosure(self) -> None:
        site_cfg = load_json(CONFIG_DIR / "site.json")
        mon_cfg = load_json(CONFIG_DIR / "monetization.json")
        mon_cfg["tool_affiliates"]["xss-tool"] = {"affiliate_url": "https://partner.example.com/?ref=honest"}

        malicious_tool = {
            "slug": "xss-tool",
            "name": "Tool <script>alert(1)</script>",
            "url": "https://tool.example.com/",
            "category": "research",
            "pricing_tier": "freemium",
            "pricing_note_th": "ฟรีพื้นฐาน",
            "tagline_th": "สรุปเอกสาร </script><img src=x onerror=alert(1)>",
            "summary_th": "ทดสอบความปลอดภัย HTML",
            "pros_th": ["ปลอดภัย"],
            "cons_th": ["ทดสอบ"],
            "best_for_th": "ทุกคน",
            "thai_support": "ดี",
            "value_score": 8.5,
            "source_name": "Test",
            "source_url": "https://tool.example.com/",
            "is_open_source": False,
            "verified_status": "verified",
            "added_at": "2026-12-19T00:00:00+07:00",
            "last_verified_at": "2026-12-19T00:00:00+07:00",
        }
        budget = {"spent_thb": 0.0, "monthly_cap_thb": 100.0, "remaining_thb": 100.0}
        exp_dir = self.tmp / "exports"
        site_dir = self.tmp / "site"
        generate_exports([malicious_tool], [], site_cfg, mon_cfg, budget, exports_dir=exp_dir)
        build_site([malicious_tool], [], site_cfg, mon_cfg, budget, site_dir=site_dir, exports_dir=exp_dir)

        detail_html = (site_dir / "tools" / "xss-tool.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>alert(1)</script>", detail_html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", detail_html)
        self.assertIn('rel="sponsored noopener noreferrer"', detail_html)
        self.assertIn("https://partner.example.com/?ref=honest", detail_html)

        index_html = (site_dir / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("</script><img", index_html)

    def test_full_offline_pipeline_and_xml_csv_validity(self) -> None:
        data_dir = self.tmp / "data"
        data_dir.mkdir()
        shutil.copy2(DATA_DIR / "seed_tools.json", data_dir / "seed_tools.json")
        site_dir = self.tmp / "site"
        exp_dir = self.tmp / "exports"

        report = run_pipeline(
            offline=True,
            skip_notify=True,
            config_dir=CONFIG_DIR,
            data_dir=data_dir,
            site_dir=site_dir,
            exports_dir=exp_dir,
        )
        self.assertGreaterEqual(report["total_tools"], 15)
        self.assertEqual(report["budget"]["spent_thb"], 0.0)

        # Verify all expected output files exist
        for rel in (
            "index.html",
            "styles.css",
            "app.js",
            "updates.html",
            "privacy.html",
            "sitemap.xml",
            "robots.txt",
            "feed.xml",
            "llms.txt",
            "tools.json",
            "assets/og-cover.png",
            "assets/cards/day-0.png",
            "assets/cards/day-6.png",
            "assets/cards/utility-profit.png",
            "assets/cards/utility-quote.png",
            "assets/cards/utility-tax.png",
            "tools-app/index.html",
            "tools-app/profit-calculator.html",
            "tools-app/quotation-maker.html",
            "tools-app/tax-baht-text.html",
            "tools-app/tools-app.css",
            "exports/thai-ai-tools-sample.csv",
            "guides/index.html",
            "guides/free-ai-tools-thailand.html",
            "guides/ai-for-documents-and-research.html",
            "guides/ai-automation-for-sme.html",
            "guides/ai-design-and-slides.html",
            "guides/offline-local-ai-privacy.html",
            "google1c7ccdbb0e60162b.html",
            "7a9e4c2b8f104d6aa3e5b7c9d2f40186.txt",
        ):
            self.assertTrue((site_dir / rel).exists(), f"Missing {rel}")

        # Verify Google Search Console file content and that internal budget/offline-build are hidden from public HTML
        gsc_content = (site_dir / "google1c7ccdbb0e60162b.html").read_text(encoding="utf-8").strip()
        self.assertEqual(gsc_content, "google-site-verification: google1c7ccdbb0e60162b.html")
        idx_html = (site_dir / "index.html").read_text(encoding="utf-8")
        upd_html = (site_dir / "updates.html").read_text(encoding="utf-8")
        priv_html = (site_dir / "privacy.html").read_text(encoding="utf-8")
        self.assertIn('name="google-site-verification" content="b4ncEt89j5KEE8CKPSU8bm-aPCtWKx2TPVPNdzV83IQ"', idx_html)
        self.assertIn('property="og:image" content="https://paulthosabhorn.github.io/thai-ai-tools-agent/assets/og-cover.png"', idx_html)
        self.assertIn("https://www.facebook.com/profile.php?id=61597667647125", idx_html)
        self.assertIn("Data Deletion Request", priv_html)
        self.assertIn("PDPA", priv_html)
        self.assertNotIn("offline-build", upd_html)
        self.assertNotIn("งบ AI สะสมเดือนนี้", upd_html)
        self.assertNotIn("/ 100 ฿", idx_html)

        # Verify FAQPage JSON-LD & site-wide PromptPay modal exist on SEO guides and tool pages
        guide_html = (site_dir / "guides" / "free-ai-tools-thailand.html").read_text(encoding="utf-8")
        self.assertIn('"@type": "FAQPage"', guide_html)
        self.assertIn('id="payment-dialog"', guide_html)
        self.assertIn('../assets/promptpay-qr.jpg', guide_html)
        tool_html = (site_dir / "tools" / "notebooklm.html").read_text(encoding="utf-8")
        self.assertIn('id="payment-dialog"', tool_html)
        self.assertIn("990 บาท", idx_html)
        self.assertIn("25 ชุด Prompt", idx_html)
        sitemap_text = (site_dir / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("guides/free-ai-tools-thailand.html", sitemap_text)
        self.assertIn("tools-app/profit-calculator.html", sitemap_text)
        self.assertIn("tools-app/quotation-maker.html", sitemap_text)
        self.assertIn("tools-app/tax-baht-text.html", sitemap_text)
        self.assertIn("tools-app/profit-calculator.html", idx_html)

        # Verify all 5 multi-channel promotion kit files exist and are clean
        promo_files = (report.get("promo") or {}).get("files") or {}
        self.assertEqual(len(promo_files), 5)
        for p_str in promo_files.values():
            p = Path(p_str)
            self.assertTrue(p.exists(), f"Missing promo file {p}")
            self.assertTrue(check_text_policy(p.read_text(encoding="utf-8")).accepted)

        # Verify XML validity for sitemap and RSS feed
        ET.fromstring(sitemap_text)
        ET.fromstring((site_dir / "feed.xml").read_text(encoding="utf-8"))

        # Verify UTF-8 BOM on CSVs for Thai Excel compatibility
        raw_csv = (exp_dir / "thai-ai-tools-database.csv").read_bytes()
        self.assertTrue(raw_csv.startswith(b"\xef\xbb\xbf"))

    def test_promoter_rate_limit_prevents_spam(self) -> None:
        site_cfg = load_json(CONFIG_DIR / "site.json")
        mon_cfg = load_json(CONFIG_DIR / "monetization.json")
        seed_tools = load_json(DATA_DIR / "seed_tools.json")
        bundle = build_promo_bundle(seed_tools, [], site_cfg, mon_cfg, exports_dir=self.tmp / "exports")
        self.assertTrue(bundle["generated"])
        # Simulate already published today -> must skip to prevent spam
        state_dir = self.tmp / "data"
        state_dir.mkdir(parents=True)
        (state_dir / "promo_state.json").write_text(
            '{"last_published_date": "' + bundle["date"] + '"}', encoding="utf-8"
        )
        logs = publish_auto_promotions(bundle, data_dir=state_dir)
        self.assertTrue(any("ป้องกันสแปม" in msg for msg in logs))

    def test_facebook_page_target_auto_resolution(self) -> None:
        from unittest.mock import patch
        from agent.promoter import _resolve_facebook_page_target

        # 1. Page Access Token overrides wrong/personal FB_PAGE_ID with real Page ID
        with patch(
            "agent.promoter._http_get_json",
            return_value={"id": "9876543210", "name": "ThaiAIHub Page", "metadata": {"type": "page"}},
        ):
            pid, tok, label, err = _resolve_facebook_page_target("1000000000001", "PAGE_TOK")
            self.assertIsNone(err)
            self.assertEqual(pid, "9876543210")
            self.assertEqual(tok, "PAGE_TOK")
            self.assertEqual(label, "ThaiAIHub Page")

        # 2. User Access Token auto-resolves single managed Page via /me/accounts
        with patch(
            "agent.promoter._http_get_json",
            side_effect=[
                {"id": "111222", "name": "Owner User", "metadata": {"type": "user"}},
                {
                    "data": [
                        {"id": "555666777", "name": "ThaiAIHub TH", "access_token": "DERIVED_PAGE_TOK"}
                    ]
                },
            ],
        ):
            pid, tok, label, err = _resolve_facebook_page_target("wrong-id", "USER_TOK")
            self.assertIsNone(err)
            self.assertEqual(pid, "555666777")
            self.assertEqual(tok, "DERIVED_PAGE_TOK")
            self.assertEqual(label, "ThaiAIHub TH")

    def test_openrouter_vision_free_cascade_fallback(self) -> None:
        import io
        import os
        import urllib.error
        from unittest.mock import MagicMock, patch
        from agent.fulfillment import verify_slip_via_openrouter_vision

        agent_cfg = load_json(CONFIG_DIR / "agent.json")
        guard = BudgetGuard(agent_cfg, ledger_path=self.tmp / "budget_vision.json")

        fake_ok_body = json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "is_thai_bank_slip": True,
                                    "looks_authentic": True,
                                    "receiver_name": "นายทศพร อิศรางกูร ณ อยุธยา",
                                    "receiver_bank": "ธนาคารกรุงไทย",
                                    "amount_thb": 89.0,
                                    "transaction_ref": "REF998877",
                                    "transfer_date_iso": "2026-12-20",
                                    "note_th": "ok",
                                }
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 1100, "completion_tokens": 150},
            }
        ).encode("utf-8")

        fake_resp = MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False
        fake_resp.read.return_value = fake_ok_body

        rate_limit_err = urllib.error.HTTPError(
            "https://openrouter.ai/api/v1/chat/completions", 429, "Too Many Requests", {}, io.BytesIO(b"{}")
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "sk-or-v1-test", "OPENROUTER_API_KEY": ""}, clear=False):
            with patch("urllib.request.urlopen", side_effect=[rate_limit_err, fake_resp]):
                claim = verify_slip_via_openrouter_vision(b"\xff\xd8\xff", "image/jpeg", agent_cfg, guard)
        self.assertTrue(claim.is_valid_slip)
        self.assertEqual(claim.amount_thb, 89.0)
        self.assertEqual(claim.transaction_ref, "REF998877")
        self.assertEqual(guard.get_summary()["spent_thb"], 0.0)
        self.assertIn("google/gemma-4-26b-a4b-it:free", claim.verified_by)

    def test_pro_pack_zip_contains_valid_native_xlsx_and_automation_files(self) -> None:
        import io
        import zipfile
        from agent.fulfillment import build_pro_pack_zip_bytes

        zbytes = build_pro_pack_zip_bytes()
        with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
            names = set(zf.namelist())
            for expected in (
                "01-Shopee-Lazada-TikTok-Profit-Calculator.xlsx",
                "02-Thai-Quotation-Invoice-Template.xlsx",
                "03-Google-Sheets-Auto-Alert-AppsScript.gs",
                "04-n8n-Daily-SME-Summary-Blueprint.json",
                "thai-ai-tools-database.csv",
                "thai-ai-tools-notion-import.csv",
                "monthly-thai-ai-guide.html",
            ):
                self.assertIn(expected, names)

            for xlsx_name in (
                "01-Shopee-Lazada-TikTok-Profit-Calculator.xlsx",
                "02-Thai-Quotation-Invoice-Template.xlsx",
            ):
                with zipfile.ZipFile(io.BytesIO(zf.read(xlsx_name))) as xzf:
                    for member in xzf.namelist():
                        ET.fromstring(xzf.read(member))

            n8n_obj = json.loads(zf.read("04-n8n-Daily-SME-Summary-Blueprint.json").decode("utf-8"))
            self.assertIn("nodes", n8n_obj)
            self.assertGreaterEqual(len(n8n_obj["nodes"]), 4)


class TestAutoFulfillment(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.fulfillment_cfg = load_json(CONFIG_DIR / "fulfillment.json")
        self.agent_cfg = load_json(CONFIG_DIR / "agent.json")
        self.budget = BudgetGuard(self.agent_cfg, ledger_path=self.tmp / "budget.json")
        self.ledger = _load_ledger(self.tmp / "fulfillment_ledger.json")
        self.today_iso = now_bkk().strftime("%Y-%m-%d")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_valid_slip_delivers_zip_and_blocks_reuse_pdpa_safe(self) -> None:
        sent_messages: list[dict[str, object]] = []

        def fake_send(to_email: str, subj: str, body: str, att: bytes | None, fname: str) -> None:
            sent_messages.append({"to": to_email, "subject": subj, "att": att, "fname": fname})

        def fake_verify(_b: bytes, _m: str, _f: str) -> SlipClaim:
            return SlipClaim(
                is_valid_slip=True,
                receiver_name="นายทศพร อิศรางกูร ณ อยุธยา",
                receiver_bank="กรุงไทย",
                amount_thb=89.0,
                transaction_ref="KTB20261219000123",
                transfer_date_iso="2569-12-19",  # Buddhist Era date test!
                verified_by="bank_api",
            )

        zip_bytes = build_pro_pack_zip_bytes(config_dir=CONFIG_DIR, data_dir=DATA_DIR)
        order1 = IncomingOrderEmail(
            uid="1",
            message_id="<order-1@buyer.example>",
            sender_email="buyer@example.com",
            subject="แจ้งสลิปโอนเงิน ThaiAIHub Pro Pack",
            body_text="โอนแล้วครับ 89 บาท",
            image_bytes=b"FAKE-JPEG-SLIP-CONTENT-001",
            image_mime="image/jpeg",
            image_filename="slip.jpg",
        )
        res1 = process_order_email(
            order=order1,
            fulfillment_cfg=self.fulfillment_cfg,
            agent_cfg=self.agent_cfg,
            budget_guard=self.budget,
            ledger=self.ledger,
            verify_fn=fake_verify,
            send_fn=fake_send,
            zip_builder=lambda: zip_bytes,
        )
        self.assertEqual(res1["status"], "fulfilled")
        self.assertEqual(len(sent_messages), 1)
        self.assertEqual(sent_messages[0]["to"], "buyer@example.com")
        self.assertEqual(sent_messages[0]["fname"], "ThaiAIHub-Pro-Pack.zip")

        # Verify ZIP contents are valid and include all 4 deliverables
        with zipfile.ZipFile(io.BytesIO(sent_messages[0]["att"])) as zf:  # type: ignore[arg-type]
            names = set(zf.namelist())
            self.assertIn("thai-ai-tools-database.csv", names)
            self.assertIn("thai-ai-tools-notion-import.csv", names)
            self.assertIn("monthly-thai-ai-guide.html", names)
            self.assertIn("คู่มือเริ่มต้นใช้งาน.txt", names)

        # Verify PDPA safety: raw email & raw transaction ref MUST NOT appear in ledger
        ledger_dump = json.dumps(self.ledger, ensure_ascii=False)
        self.assertNotIn("buyer@example.com", ledger_dump)
        self.assertNotIn("KTB20261219000123", ledger_dump)

        # Attempt to reuse the same transaction_ref with a different image from a second buyer -> MUST REJECT!
        order2 = IncomingOrderEmail(
            uid="2",
            message_id="<order-2@cheater.example>",
            sender_email="second@example.com",
            subject="แจ้งสลิปโอนเงิน ThaiAIHub",
            body_text="ส่งสลิปครับ",
            image_bytes=b"RE-CROPPED-SLIP-CONTENT-002",
            image_mime="image/jpeg",
            image_filename="slip2.jpg",
        )
        res2 = process_order_email(
            order=order2,
            fulfillment_cfg=self.fulfillment_cfg,
            agent_cfg=self.agent_cfg,
            budget_guard=self.budget,
            ledger=self.ledger,
            verify_fn=fake_verify,
            send_fn=fake_send,
            zip_builder=lambda: zip_bytes,
        )
        self.assertEqual(res2["status"], "rejected")
        self.assertIsNone(sent_messages[1]["att"])

    def test_rejects_underpaid_wrong_receiver_missing_slip_and_prevents_loops(self) -> None:
        sent_messages: list[dict[str, object]] = []

        def fake_send(to_email: str, subj: str, body: str, att: bytes | None, fname: str) -> None:
            sent_messages.append({"to": to_email, "att": att, "body": body})

        # 1. Self-email and no-reply must be ignored to prevent infinite email loops
        for ignored_sender in ("paulthosabhorn@gmail.com", "no-reply@google.com"):
            ignored = IncomingOrderEmail(
                uid="9",
                message_id=f"<loop-{ignored_sender}>",
                sender_email=ignored_sender,
                subject="แจ้งสลิปโอนเงิน ThaiAIHub",
                body_text="loop",
                image_bytes=b"img",
                image_mime="image/jpeg",
                image_filename="s.jpg",
            )
            r = process_order_email(
                ignored, self.fulfillment_cfg, self.agent_cfg, self.budget, self.ledger,
                lambda b, m, f: SlipClaim(True, "นายทศพร อิศรางกูร", "กรุงไทย", 89.0, "REF999999", self.today_iso, "test"),
                fake_send, lambda: b"zip",
            )
            self.assertEqual(r["status"], "ignored_non_order")
        self.assertEqual(len(sent_messages), 0)

        # 2. Underpaid slip (50 THB < 89 THB) -> rejected, no ZIP attached
        underpaid = IncomingOrderEmail("10", "<u1>", "a@example.com", "แจ้งสลิป ThaiAIHub", "", b"img1", "image/jpeg", "1.jpg")
        r_under = process_order_email(
            underpaid, self.fulfillment_cfg, self.agent_cfg, self.budget, self.ledger,
            lambda b, m, f: SlipClaim(True, "นายทศพร อิศรางกูร ณ อยุธยา", "กรุงไทย", 50.0, "REF111111", self.today_iso, "test"),
            fake_send, lambda: b"zip",
        )
        self.assertEqual(r_under["status"], "rejected")
        self.assertIsNone(sent_messages[-1]["att"])

        # 3. Wrong receiver account -> rejected, no ZIP attached
        wrong_rcv = IncomingOrderEmail("11", "<u2>", "b@example.com", "แจ้งสลิป ThaiAIHub", "", b"img2", "image/jpeg", "2.jpg")
        r_wrong = process_order_email(
            wrong_rcv, self.fulfillment_cfg, self.agent_cfg, self.budget, self.ledger,
            lambda b, m, f: SlipClaim(True, "นายสมชาย ใจดี", "กสิกรไทย", 89.0, "REF222222", self.today_iso, "test"),
            fake_send, lambda: b"zip",
        )
        self.assertEqual(r_wrong["status"], "rejected")
        self.assertIsNone(sent_messages[-1]["att"])

        # 4. Missing slip image -> polite auto-reply, no ZIP attached
        no_img = IncomingOrderEmail("12", "<u3>", "c@example.com", "แจ้งสลิป ThaiAIHub", "ลืมแนบรูป", None, "", "")
        r_no_img = process_order_email(
            no_img, self.fulfillment_cfg, self.agent_cfg, self.budget, self.ledger,
            lambda b, m, f: SlipClaim(False, "", "", 0.0, "", "", "test"),
            fake_send, lambda: b"zip",
        )
        self.assertEqual(r_no_img["status"], "rejected")
        self.assertIsNone(sent_messages[-1]["att"])

    def test_dry_run_fulfillment_cli_works(self) -> None:
        res = run_email_fulfillment(dry_run=True, config_dir=CONFIG_DIR, data_dir=DATA_DIR, root_dir=ROOT_DIR)
        self.assertEqual(res["status"], "dry_run_ready")
        self.assertGreater(res["pro_pack_zip_bytes"], 5000)


if __name__ == "__main__":
    unittest.main()
