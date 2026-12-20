from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from agent.budget import BudgetGuard
from agent.builder import build_site
from agent.enricher import enrich_candidate
from agent.ethics import check_tool_record_policy, evaluate_candidate, verify_payment_lock
from agent.exporter import generate_exports
from agent.notifier import send_run_summary
from agent.promoter import build_promo_bundle, publish_auto_promotions
from agent.sources import ResearchCandidate, gather_all_candidates
from agent.utils import (
    CONFIG_DIR,
    DATA_DIR,
    EXPORTS_DIR,
    ROOT_DIR,
    SITE_DIR,
    extract_domain,
    iso_now_bkk,
    load_json,
    normalize_url,
    save_json,
)
from agent.verifier import verify_url


def load_or_init_tools(data_dir: Path = DATA_DIR) -> list[dict[str, Any]]:
    tools_path = data_dir / "tools.json"
    seed_path = data_dir / "seed_tools.json"
    if tools_path.exists():
        data = load_json(tools_path, default=[])
        if isinstance(data, list) and data:
            return data
    seed = load_json(seed_path, default=[])
    if isinstance(seed, list):
        save_json(tools_path, seed)
        return seed
    return []


def run_pipeline(
    offline: bool = False,
    skip_notify: bool = False,
    config_dir: Path = CONFIG_DIR,
    data_dir: Path = DATA_DIR,
    site_dir: Path = SITE_DIR,
    exports_dir: Path = EXPORTS_DIR,
    root_dir: Path = ROOT_DIR,
) -> dict[str, Any]:
    site_config = load_json(config_dir / "site.json", default={})
    agent_config = load_json(config_dir / "agent.json", default={})
    monetization_config = load_json(config_dir / "monetization.json", default={})

    # Verify strict PromptPay-only payment channel lock before doing anything
    verify_payment_lock(monetization_config, root_dir=root_dir)

    tools = load_or_init_tools(data_dir)
    # Enforce zero-tolerance gambling/illegal audit across all stored records
    for item in tools:
        pol = check_tool_record_policy(item)
        if not pol.accepted:
            item["verified_status"] = "blocked_policy"
            item["policy_reason"] = pol.reason
    history_path = data_dir / "run_history.json"
    run_history = load_json(history_path, default=[])
    if not isinstance(run_history, list):
        run_history = []

    budget_guard = BudgetGuard(agent_config, ledger_path=data_dir / "budget_ledger.json")

    research_cfg = agent_config.get("research", {})
    max_new = int(research_cfg.get("max_new_tools_per_run", 5))
    timeout = int(research_cfg.get("http_timeout_seconds", 10))
    verify_sample = int(research_cfg.get("verify_existing_sample_per_run", 10))

    existing_urls = {normalize_url(t.get("url", "")) for t in tools}
    existing_domains = {extract_domain(t.get("url", "")) for t in tools}
    existing_slugs = {str(t.get("slug", "")) for t in tools}

    # Respect editorial rejection list so pruned off-topic items are never re-added
    rejected_cfg = load_json(data_dir / "rejected_slugs.json", default={})
    if isinstance(rejected_cfg, dict):
        for slug in rejected_cfg.get("rejected_slugs") or []:
            if slug:
                existing_slugs.add(str(slug).strip().lower())
        for dom in rejected_cfg.get("rejected_domains") or []:
            if dom:
                existing_domains.add(str(dom).strip().lower())

    warnings: list[str] = []
    newly_added: list[dict[str, Any]] = []
    checked_existing = 0

    if not offline:
        # 1. Re-verify a rotating sample of oldest-verified existing tools so dead links are detected
        oldest_first = sorted(tools, key=lambda t: str(t.get("last_verified_at", "")))
        for item in oldest_first[:verify_sample]:
            res = verify_url(item.get("url", ""), timeout=timeout)
            checked_existing += 1
            item["last_verified_at"] = iso_now_bkk()
            if res.policy_blocked:
                item["verified_status"] = "blocked_policy"
                item["policy_reason"] = res.error
                warnings.append(f"บล็อกและถอดออกทันที ({item.get('name')}): {res.error}")
            elif res.ok:
                item["verified_status"] = "verified"
                item["consecutive_failures"] = 0
            else:
                # Require 2 consecutive failures before hiding to avoid transient hiccups
                fails = int(item.get("consecutive_failures", 0)) + 1
                item["consecutive_failures"] = fails
                if fails >= 2:
                    item["verified_status"] = "unreachable"
                warnings.append(f"ตรวจลิงก์ {item.get('name')} ไม่ผ่าน ({res.error})")

        # 2. Autonomous discovery from legal public sources
        candidates, src_warnings = gather_all_candidates(agent_config)
        warnings.extend(src_warnings)

        for cand in candidates:
            if len(newly_added) >= max_new:
                break
            decision = evaluate_candidate(cand, existing_urls, existing_domains, existing_slugs)
            if not decision.accepted:
                continue

            ver = verify_url(cand.url, timeout=timeout)
            if not ver.ok:
                continue

            enriched, note = enrich_candidate(cand, ver, agent_config, budget_guard)
            if not enriched:
                warnings.append(f"คัดออก {cand.name}: {note}")
                continue

            # Ensure unique slug even if name collides after normalization
            base_slug = enriched["slug"]
            slug = base_slug
            suffix = 2
            while slug in existing_slugs:
                slug = f"{base_slug}-{suffix}"
                suffix += 1
            enriched["slug"] = slug

            tools.append(enriched)
            newly_added.append(enriched)
            existing_urls.add(normalize_url(enriched["url"]))
            existing_domains.add(extract_domain(enriched["url"]))
            existing_slugs.add(slug)

        # 2.5 Upgrade up to 2 older rule-based tools into full Thai AI reviews when an AI key is available
        upgraded = 0
        upgrade_attempts = 0
        for idx, item in enumerate(tools):
            if upgraded >= 2 or upgrade_attempts >= 2:
                break
            if item.get("enriched_by") != "rule-based-zero-cost" or item.get("verified_status") != "verified":
                continue
            upgrade_attempts += 1
            cand = ResearchCandidate(
                name=str(item.get("name", "")),
                url=str(item.get("url", "")),
                raw_description=str(item.get("summary_th") or item.get("tagline_th") or ""),
                source_name=str(item.get("source_name") or "GitHub Public API"),
                source_url=str(item.get("source_url") or item.get("url") or ""),
                is_open_source=bool(item.get("is_open_source")),
                stars=item.get("stars"),
                hn_points=item.get("hn_points"),
            )
            ver = verify_url(cand.url, timeout=timeout)
            if not ver.ok:
                continue
            re_enriched, note = enrich_candidate(cand, ver, agent_config, budget_guard)
            if re_enriched and re_enriched.get("enriched_by") != "rule-based-zero-cost":
                re_enriched["slug"] = item["slug"]
                re_enriched["added_at"] = item.get("added_at", re_enriched["added_at"])
                tools[idx] = re_enriched
                upgraded += 1
                print(f"[upgrade] {item['name']} -> {re_enriched.get('enriched_by')}")
            else:
                # Stop retrying immediately if the AI provider returned an error/fallback
                break

    # Persist updated database & budget ledger
    save_json(data_dir / "tools.json", tools)
    budget_guard.save()
    budget_summary = budget_guard.get_summary()

    # Record run history
    run_entry = {
        "at": iso_now_bkk(),
        "mode": "offline-build" if offline else "live-autonomous",
        "total_tools": len(tools),
        "newly_added_count": len(newly_added),
        "newly_added_names": [t["name"] for t in newly_added],
        "checked_existing": checked_existing,
        "spent_thb": budget_summary["spent_thb"],
        "monthly_cap_thb": budget_summary["monthly_cap_thb"],
        "warnings_count": len(warnings),
    }
    run_history.append(run_entry)
    run_history = run_history[-60:]
    save_json(history_path, run_history)

    # 3. Generate Digital Products (CSV, Notion import, Printable PDF Guide, Social Drafts)
    export_paths = generate_exports(
        tools=tools,
        newly_added=newly_added,
        site_config=site_config,
        monetization_config=monetization_config,
        budget_summary=budget_summary,
        exports_dir=exports_dir,
    )

    # 3.5 Generate Multi-Channel Promotion Kit (Facebook, TikTok/Reels, Blockdit, X/Threads, Weekly Plan)
    promo_bundle = build_promo_bundle(
        tools=tools,
        newly_added=newly_added,
        site_config=site_config,
        monetization=monetization_config,
        exports_dir=exports_dir,
    )

    # 4. Build full Static Website + SEO assets + Programmatic Guides
    build_info = build_site(
        tools=tools,
        run_history=run_history,
        site_config=site_config,
        monetization=monetization_config,
        budget_summary=budget_summary,
        site_dir=site_dir,
        exports_dir=exports_dir,
        root_dir=root_dir,
    )

    report = {
        "mode": run_entry["mode"],
        "total_tools": len(tools),
        "newly_added": newly_added,
        "checked_existing": checked_existing,
        "budget": budget_summary,
        "build": build_info,
        "exports": {k: str(v) for k, v in export_paths.items()},
        "promo": promo_bundle,
        "warnings": warnings,
    }

    if not offline and not skip_notify:
        report["auto_promo_logs"] = publish_auto_promotions(promo_bundle, data_dir=data_dir)
        report["notifications"] = send_run_summary(report)

    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ThaiAIHub Autonomous Research & Directory Agent")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="สร้างเว็บและสินค้าดิจิทัลจากฐานข้อมูลปัจจุบันโดยไม่เชื่อมต่ออินเทอร์เน็ต",
    )
    parser.add_argument(
        "--skip-notify",
        action="store_true",
        help="ข้ามการส่งแจ้งเตือน Webhook ในรอบนี้",
    )
    args = parser.parse_args(argv)

    report = run_pipeline(offline=args.offline, skip_notify=args.skip_notify)
    budget = report["budget"]
    print("=== ThaiAIHub Autonomous Agent Report ===")
    print(f"โหมดการทำงาน: {report['mode']}")
    print(f"เครื่องมือในระบบทั้งหมด: {report['total_tools']} รายการ")
    print(f"เพิ่มใหม่รอบนี้: {len(report['newly_added'])} รายการ")
    for t in report["newly_added"]:
        print(f"  + {t['name']} ({t['url']}) [{t.get('enriched_by', '')}]")
    print(f"สร้างหน้าเว็บแล้ว: {report['build']['pages_generated']} หน้า ที่ {report['build']['site_dir']}")
    promo_files = (report.get("promo") or {}).get("files") or {}
    if promo_files:
        print(f"สร้างชุดคอนเทนต์โปรโมทแล้ว: {len(promo_files)} ช่องทาง (ธีม: {report['promo'].get('theme', '')})")
    auto_promo_logs = report.get("auto_promo_logs") or []
    if auto_promo_logs:
        print(f"ผลการโพสต์อัตโนมัติ ({len(auto_promo_logs)}):")
        for line in auto_promo_logs:
            print(f"  - {line}")
    print(f"งบ AI เดือนนี้: {budget['spent_thb']:.2f} / {budget['monthly_cap_thb']:.2f} บาท (คงเหลือ {budget['remaining_thb']:.2f} บาท)")
    if report["warnings"]:
        print(f"คำเตือน ({len(report['warnings'])}):")
        for w in report["warnings"][:8]:
            print(f"  - {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
