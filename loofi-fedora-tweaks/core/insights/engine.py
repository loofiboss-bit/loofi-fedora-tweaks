"""Deterministic, evidence-based local System Insights engine."""

from __future__ import annotations

from math import isfinite
from typing import Any, Iterable, Mapping

from core.actions.recovery_presentation import recovery_presentation
from core.context.models import FreshnessInfo, SystemContextSnapshot, parse_timestamp
from core.insights.models import (
    InsightCategory,
    InsightEvidence,
    InsightSeverity,
    SystemInsight,
    build_dismiss_key,
)
from core.tasks.update_flow import STALE_SECONDS, UPDATE_ACTION_SOURCES


class InsightsEngine:
    """Produce prioritized, explainable insights solely from available SystemContextSnapshot evidence."""

    def __init__(self, *, stale_seconds: float = float(STALE_SECONDS)) -> None:
        self._stale_seconds = stale_seconds

    def evaluate(
        self,
        context: SystemContextSnapshot,
        *,
        dismissed_keys: Iterable[str] = (),
        category: InsightCategory | None = None,
    ) -> tuple[SystemInsight, ...]:
        """Evaluate all deterministic rules against the given read-only context snapshot."""
        now = context.collected_at
        dismissed = frozenset(str(key) for key in dismissed_keys if key)
        candidates: list[SystemInsight] = []

        candidates.extend(self._activity_rules(context, now))
        candidates.extend(self._restart_advice_rules(context, now))
        candidates.extend(self._storage_and_health_rules(context, now))
        candidates.extend(self._trend_rules(context, now))
        candidates.extend(self._hardware_rules(context, now))
        candidates.extend(self._blueprint_drift_rules(context, now))
        candidates.extend(self._update_rules(context, now))
        candidates.extend(self._latest_diagnosis_rules(context, now))
        candidates.extend(self._staleness_prompts(context, now, candidates))

        deduped: list[SystemInsight] = []
        seen_ids: set[str] = set()
        for item in sorted(candidates, key=lambda entry: (entry.priority, entry.id)):
            if item.id in seen_ids or item.dismiss_key in dismissed:
                continue
            if category is not None and item.category != category:
                continue
            seen_ids.add(item.id)
            deduped.append(item)
        return tuple(deduped)

    def _freshness(self, stamp: object, now: float) -> FreshnessInfo:
        return FreshnessInfo.from_timestamp(stamp, now=now, ttl_seconds=self._stale_seconds)

    def _activity_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        results: list[SystemInsight] = []
        raw_activity = context.maintenance.get("activity")
        activity: Mapping[str, Any] = raw_activity if isinstance(raw_activity, Mapping) else {}
        runs = activity.get("runs", ()) or (activity,)
        pending = [r for r in runs if isinstance(r, Mapping) and r.get("status") in {"awaiting_reboot", "verifying"}]
        failed = [
            r for r in runs
            if isinstance(r, Mapping) and r.get("status") in {"failed", "verification_failed", "interrupted"}
        ]

        if pending:
            latest = max(pending, key=lambda r: parse_timestamp(r.get("sampled_at")) or 0.0)
            action_id = str(latest.get("action_id", latest.get("detail", "")) or "operation")
            source = UPDATE_ACTION_SOURCES.get(action_id, "")
            route = "maintenance:updates" if action_id in UPDATE_ACTION_SOURCES else "changes"
            run_id = str(latest.get("run_id", "") or "")
            status = str(latest.get("status", ""))
            presentation = recovery_presentation(status, latest.get("execution"), latest.get("verification"))
            evidence = (
                InsightEvidence("action_runs", "Operation", action_id),
                InsightEvidence("action_runs", "Status", status),
            )
            ctx: dict[str, str] = {}
            if run_id:
                ctx["run_id"] = run_id
            if source:
                ctx["update_source"] = source
            results.append(
                SystemInsight(
                    id="pending",
                    category="reboot_verification",
                    priority=10,
                    severity="critical" if status == "awaiting_reboot" else "attention",
                    title="Continue verification",
                    why=presentation.guidance,
                    evidence=evidence,
                    freshness=self._freshness(latest.get("sampled_at"), now),
                    benefit="Confirms whether the completed system change took effect cleanly.",
                    route=route,
                    button="Review verification",
                    context=ctx,
                    dismiss_key=build_dismiss_key("pending", evidence),
                )
            )

        if failed:
            latest = max(failed, key=lambda r: parse_timestamp(r.get("sampled_at")) or 0.0)
            action_id = str(latest.get("action_id", latest.get("detail", "")) or "operation")
            source = UPDATE_ACTION_SOURCES.get(action_id, "")
            run_id = str(latest.get("run_id", "") or "")
            status = str(latest.get("status", ""))
            presentation = recovery_presentation(status, latest.get("execution"), latest.get("verification"))
            evidence = (
                InsightEvidence("action_runs", "Operation", action_id),
                InsightEvidence("action_runs", "Outcome", status),
            )
            ctx = {}
            if run_id:
                ctx["run_id"] = run_id
            if source:
                ctx["update_source"] = source
            results.append(
                SystemInsight(
                    id="failed",
                    category="failed_operation",
                    priority=20,
                    severity="critical",
                    title="Review unsuccessful changes",
                    why=presentation.guidance,
                    evidence=evidence,
                    freshness=self._freshness(latest.get("sampled_at"), now),
                    benefit="Shows exact readback evidence and safe recovery options for the failed change.",
                    route="changes",
                    button="Review changes",
                    context=ctx,
                    dismiss_key=build_dismiss_key("failed", evidence),
                )
            )

            installation, ref = latest.get("installation"), latest.get("ref")
            if (isinstance(installation, str) and installation and isinstance(ref, str) and ref
                    and self._freshness(latest.get("sampled_at"), now).state == "fresh"):
                app_evidence = (
                    InsightEvidence("action_runs", "Installation", installation),
                    InsightEvidence("action_runs", "Flatpak", ref),
                )
                results.append(SystemInsight(
                    id="review-flatpak", category="workflow", priority=56, severity="info",
                    title="Review the affected Flatpak",
                    why="The last unsuccessful change targeted this specific installation.",
                    evidence=app_evidence, freshness=self._freshness(latest.get("sampled_at"), now),
                    benefit="Check the installed app before deciding whether to make another change.",
                    route="software:apps", button="Open in Apps",
                    context={"section": "installed-app", "installation": installation, "ref": ref},
                    dismiss_key=build_dismiss_key("review-flatpak", app_evidence),
                ))

        if activity.get("status") == "error":
            detail = str(activity.get("detail") or "Saved activity is unreadable")
            err_evidence = (InsightEvidence("action_runs", "Store status", detail),)
            results.append(
                SystemInsight(
                    id="history-error",
                    category="failed_operation",
                    priority=25,
                    severity="attention",
                    title="Review unreadable activity",
                    why=detail,
                    evidence=err_evidence,
                    freshness=self._freshness(activity.get("sampled_at"), now),
                    benefit="Lets you inspect or safely preserve corrupted local activity history.",
                    route="changes",
                    button="Open activity",
                    context={},
                    dismiss_key=build_dismiss_key("history-error", err_evidence),
                )
            )
        return results

    def _restart_advice_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        advice = context.restart_advice
        if not advice or advice.get("state") in {"unsupported", "error", "unknown"}:
            return []
        freshness = self._freshness(advice.get("sampled_at"), now)
        if freshness.state != "fresh" or not bool(advice.get("reboot_required")):
            return []
        reason = str(advice.get("summary") or "Updated core libraries or kernel require a system restart.")
        evidence = (InsightEvidence("restart_advice", "DNF5 restart advisory", reason),)
        return [
            SystemInsight(
                id="restart-advised",
                category="reboot_verification",
                priority=15,
                severity="attention",
                title="System restart recommended",
                why=reason,
                evidence=evidence,
                freshness=freshness,
                benefit="Activates updated kernel and system libraries cleanly.",
                route="maintenance:updates",
                button="Review updates",
                context={"update_source": "system"},
                dismiss_key=build_dismiss_key("restart-advised", evidence),
            )
        ]

    def _storage_and_health_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        results: list[SystemInsight] = []
        raw_health = context.maintenance.get("health")
        health: Mapping[str, Any] = raw_health if isinstance(raw_health, Mapping) else {}
        stamp = health.get("sampled_at")
        health_fresh = self._freshness(stamp, now)
        critical = [
            item for item in health.get("findings", ())
            if isinstance(item, Mapping) and item.get("severity") == "critical"
        ]
        fresh_critical = [item for item in critical if item.get("freshness_state") == "fresh"]

        root_pressure = next(
            (
                metric for metric in context.metrics
                if getattr(metric, "id", "") == "storage:/"
                and getattr(metric, "status", "") == "ready"
                and getattr(metric, "value", None) is not None
                and float(getattr(metric, "value")) >= 95.0
                and self._freshness(getattr(metric, "sampled_at", None), now).state == "fresh"
            ),
            None,
        )
        other_pressure = next(
            (
                metric for metric in context.metrics
                if str(getattr(metric, "id", "")).startswith("storage:")
                and getattr(metric, "id", "") != "storage:/"
                and getattr(metric, "status", "") == "ready"
                and getattr(metric, "value", None) is not None
                and float(getattr(metric, "value")) >= 90.0
                and self._freshness(getattr(metric, "sampled_at", None), now).state == "fresh"
            ),
            None,
        )

        if root_pressure is not None:
            pct = f"{float(root_pressure.value):.0f}%"
            evidence = (InsightEvidence("dashboard", "Root filesystem (/)", f"{pct} used"),)
            results.append(
                SystemInsight(
                    id="health",
                    category="storage",
                    priority=30,
                    severity="critical",
                    title="Review critical health findings",
                    why="Root filesystem needs attention",
                    evidence=evidence,
                    freshness=self._freshness(root_pressure.sampled_at, now),
                    benefit="Identifies safe reclaimable caches and prevents failed updates or login issues.",
                    route="health",
                    button="Open Health",
                    context={"symptom": "storage_full"},
                    dismiss_key=build_dismiss_key("health-storage-root", evidence),
                )
            )
        elif fresh_critical and health_fresh.state == "fresh":
            summary = str(fresh_critical[0].get("summary") or "Critical health findings recorded")
            evidence = (InsightEvidence("system_check", "Critical finding", summary),)
            results.append(
                SystemInsight(
                    id="health",
                    category="maintenance",
                    priority=32,
                    severity="critical",
                    title="Review critical health findings",
                    why=summary,
                    evidence=evidence,
                    freshness=health_fresh,
                    benefit="Directs you to the verified cause and reviewed repair options.",
                    route="health",
                    button="Open Health",
                    context={},
                    dismiss_key=build_dismiss_key("health-critical", evidence),
                )
            )
        elif other_pressure is not None:
            mount_label = str(other_pressure.id).replace("storage:", "", 1)
            pct = f"{float(other_pressure.value):.0f}%"
            evidence = (InsightEvidence("dashboard", f"Mount {mount_label}", f"{pct} used"),)
            results.append(
                SystemInsight(
                    id="storage-mount",
                    category="storage",
                    priority=45,
                    severity="attention",
                    title=f"Low free space on {mount_label}",
                    why=f"{mount_label} is {pct} full based on the latest storage reading.",
                    evidence=evidence,
                    freshness=self._freshness(other_pressure.sampled_at, now),
                    benefit="Helps free space safely before updates or snapshots fail.",
                    route="health",
                    button="Inspect storage",
                    context={"symptom": "storage_full"},
                    dismiss_key=build_dismiss_key(f"storage-{mount_label}", evidence),
                )
            )
        return results

    def _hardware_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        from core.diagnostics.adaptive import LIMITS, MAX_GAP, MIN_PERIODS

        results: list[SystemInsight] = []
        history = context.maintenance.get("adaptive")
        if not isinstance(history, Mapping):
            return results
        findings = history.get("findings")
        if history.get("status") != "ready" or not isinstance(findings, (list, tuple)):
            return results
        if FreshnessInfo.from_timestamp(history.get("observed_at"), now=now, ttl_seconds=MAX_GAP).state != "fresh":
            return results
        for finding in findings:
            if not isinstance(finding, Mapping):
                continue
            kind = finding.get("kind")
            count = finding.get("count")
            if not isinstance(kind, str) or kind not in LIMITS or not isinstance(count, int) or count < MIN_PERIODS:
                continue
            values = (finding.get("current"), finding.get("usual"))
            if not all(isinstance(value, (int, float)) and isfinite(value) for value in values):
                continue
            title, unit, window, _ = LIMITS[kind]
            freshness = FreshnessInfo.from_timestamp(finding.get("sampled_at"), now=now, ttl_seconds=window + 15)
            if freshness.state != "fresh":
                continue
            identifier = "adaptive-" + kind
            evidence = (
                InsightEvidence("Local history", "Recent", f"{finding['current']} {unit} across two {window // 60}-minute periods"),
                InsightEvidence("Local history", "Baseline", f"{finding['usual']} {unit} across {finding['count']} comparable periods"),
                InsightEvidence("Local history", "Power", str(history.get("power", "unknown"))),
            )
            results.append(SystemInsight(
                id=identifier, category="health_trend", priority=28, severity="attention",
                title=title, why=f"{finding['current']} {unit} compared with a usual {finding['usual']} {unit}. The cause is unknown.",
                evidence=evidence, freshness=freshness, benefit="Review the measurements and check possible causes.",
                route="health", button="Review power" if kind == "battery" else "Review performance",
                context={"symptom": "battery_problem" if kind == "battery" else "system_slow"},
                dismiss_key=build_dismiss_key(identifier, evidence),
            ))
        return results

    def _trend_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        trend = context.trend_summary
        if not trend or trend.get("status") == "failed":
            return []
        recurring = trend.get("recurring") or []
        worsening = trend.get("worsening") or []
        if not recurring and not worsening:
            return []
        # TrendSummary stores the snapshot's epoch timestamp as a string.
        try:
            latest_stamp = float(trend.get("latest_snapshot_id", ""))
        except (ValueError, TypeError, OverflowError):
            return []
        freshness = self._freshness(latest_stamp, now)
        if freshness.state != "fresh":
            return []
        evidence_items: list[InsightEvidence] = []
        if recurring:
            titles = ", ".join(str(item.get("title", item.get("id", "issue"))) for item in recurring[:3] if isinstance(item, Mapping))
            evidence_items.append(InsightEvidence("health_timeline", "Recurring issues", titles or str(len(recurring))))
        if worsening:
            evidence_items.append(InsightEvidence("health_timeline", "Worsening signals", ", ".join(str(x) for x in worsening[:3])))
        evidence = tuple(evidence_items)
        severity: InsightSeverity = "attention"
        why = str(trend.get("summary") or "Recurring or worsening maintenance signals were observed across recent snapshots.")
        return [
            SystemInsight(
                id="health-trend",
                category="health_trend",
                priority=40,
                severity=severity,
                title="Recurring health issues detected",
                why=why,
                evidence=evidence,
                freshness=freshness,
                benefit="Addresses persistent problems instead of letting them repeat after reboots.",
                route="health",
                button="Review trends",
                context={"subview": "check"},
                dismiss_key=build_dismiss_key("health-trend", evidence),
            )
        ]

    def _blueprint_drift_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        drift = context.blueprint_drift
        if not drift or not drift.get("reference_id") or drift.get("status") == "error":
            return []
        drifted = int(drift.get("drifted_count", 0) or 0)
        missing = int(drift.get("missing_count", 0) or 0)
        conflicts = int(drift.get("conflict_count", 0) or 0)
        if drifted == 0 and missing == 0 and conflicts == 0:
            return []
        freshness = self._freshness(drift.get("sampled_at"), now)
        if freshness.state != "fresh":
            return []
        ref_name = str(drift.get("reference_name") or "reference configuration")
        parts = []
        if drifted:
            parts.append(f"{drifted} changed")
        if missing:
            parts.append(f"{missing} missing")
        if conflicts:
            parts.append(f"{conflicts} conflict(s)")
        summary = ", ".join(parts)
        evidence = (
            InsightEvidence("blueprint", "Reference", ref_name),
            InsightEvidence("blueprint", "Differences", summary),
        )
        return [
            SystemInsight(
                id="blueprint-drift",
                category="config_drift",
                priority=55,
                severity="attention" if conflicts else "info",
                title=f"Configuration drift from {ref_name}",
                why=f"Your current desktop differs from your selected reference ({summary}).",
                evidence=evidence,
                freshness=freshness,
                benefit="Lets you review externally changed settings or selectively restore verified values.",
                route="setup",
                button="Review Blueprint",
                context={"setup_id": str(drift.get("reference_id", ""))},
                dismiss_key=build_dismiss_key("blueprint-drift", evidence),
            )
        ]

    def _update_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        raw_updates = context.maintenance.get("updates")
        updates: Mapping[str, Any] = raw_updates if isinstance(raw_updates, Mapping) else {}
        if updates.get("status") == "error":
            return []
        sources = updates.get("sources", ()) or ()
        available = [
            s for s in sources
            if isinstance(s, Mapping)
            and s.get("status") == "available"
            and not s.get("stale", True)
            and self._freshness(s.get("sampled_at"), now).state == "fresh"
            and int(s.get("count", 0) or 0) > 0
        ]
        if not available:
            return []
        total = sum(int(s.get("count", 0) or 0) for s in available)
        names = ", ".join(f"{s.get('source')} ({s.get('count')})" for s in available)
        latest_stamp = max(parse_timestamp(s.get("sampled_at")) or 0.0 for s in available)
        evidence = (InsightEvidence("updates", "Available packages", names),)
        source = available[0].get("source") if len(available) == 1 else None
        return [
            SystemInsight(
                id="updates",
                category="updates_repos",
                priority=50,
                severity="attention",
                title="Updates are available",
                why="Review available system, app or firmware updates",
                evidence=evidence,
                freshness=self._freshness(latest_stamp, now),
                benefit=f"Applies {total} pending update(s) through reviewed system and Flatpak workflows.",
                route="maintenance:updates",
                button="Review updates",
                context={"update_source": str(source)} if source in ("system", "flatpak", "firmware") else {},
                dismiss_key=build_dismiss_key("updates", evidence),
            )
        ]

    def _latest_diagnosis_rules(self, context: SystemContextSnapshot, now: float) -> list[SystemInsight]:
        raw_health = context.maintenance.get("health")
        health: Mapping[str, Any] = raw_health if isinstance(raw_health, Mapping) else {}
        latest_session = health.get("latest_session")
        if not isinstance(latest_session, Mapping):
            return []
        session_id = str(latest_session.get("session_id", "") or "")
        session_state = str(latest_session.get("status", "") or "")
        if not session_id or session_state not in {"completed", "partial"}:
            return []
        symptom_title = str(latest_session.get("title") or "Saved symptom check")
        state_label = "Completed" if session_state == "completed" else "Partially completed"
        freshness = self._freshness(latest_session.get("sampled_at"), now)
        evidence = (
            InsightEvidence("troubleshooting", "Symptom", symptom_title),
            InsightEvidence("troubleshooting", "Session state", session_state),
        )
        return [
            SystemInsight(
                id="latest-diagnosis",
                category="workflow",
                priority=70,
                severity="info",
                title="Review latest diagnosis",
                why=f"{state_label} symptom check: {symptom_title}",
                evidence=evidence,
                freshness=freshness,
                benefit="Reopens the recorded evidence and suggested next steps without re-running probes.",
                route="health",
                button="Review diagnosis",
                context={"session_id": session_id},
                dismiss_key=build_dismiss_key("latest-diagnosis", evidence),
            )
        ]

    def _staleness_prompts(
        self,
        context: SystemContextSnapshot,
        now: float,
        existing: list[SystemInsight],
    ) -> list[SystemInsight]:
        existing_ids = {item.id for item in existing}
        results: list[SystemInsight] = []

        if "health" not in existing_ids:
            raw_health = context.maintenance.get("health")
            health: Mapping[str, Any] = raw_health if isinstance(raw_health, Mapping) else {}
            stamp = health.get("sampled_at")
            health_fresh = self._freshness(stamp, now)
            critical = [
                item for item in health.get("findings", ())
                if isinstance(item, Mapping) and item.get("severity") == "critical"
            ]
            if health.get("status") not in {"completed", "partial"} or health_fresh.state != "fresh" or critical:
                reason = str(health.get("detail") or "No recent health check")
                evidence = (InsightEvidence("system_check", "Check status", reason),)
                results.append(
                    SystemInsight(
                        id="health-check",
                        category="maintenance",
                        priority=80,
                        severity="info",
                        title="Check system health",
                        why=reason,
                        evidence=evidence,
                        freshness=health_fresh,
                        benefit="Captures fresh bounded system evidence across services, storage, and updates.",
                        route="health",
                        button="Run a check",
                        context={},
                        dismiss_key=build_dismiss_key("health-check", evidence),
                    )
                )

        if "updates" not in existing_ids:
            raw_updates = context.maintenance.get("updates")
            updates: Mapping[str, Any] = raw_updates if isinstance(raw_updates, Mapping) else {}
            sources = updates.get("sources", ()) or ()
            needs_check = (
                updates.get("status") == "error"
                or not sources
                or any(
                    isinstance(s, Mapping)
                    and (
                        s.get("stale", True)
                        or self._freshness(s.get("sampled_at"), now).state != "fresh"
                        or s.get("status") in {"unchecked", "error"}
                    )
                    for s in sources
                )
            )
            if needs_check:
                raw_detail = str(updates.get("detail") or "")
                if not raw_detail or any(token in raw_detail for token in ("up_to_date", "unchecked", "missing_tool")):
                    status_labels = {
                        "unchecked": "not checked",
                        "up_to_date": "up to date",
                        "available": "updates available",
                        "error": "check failed",
                        "missing_tool": "tool missing",
                        "unsupported": "unsupported",
                        "stale": "check required",
                    }
                    parts = []
                    for src in sources:
                        if not isinstance(src, Mapping):
                            continue
                        name = str(src.get("source", "") or "").strip()
                        if not name:
                            continue
                        label = name[:1].upper() + name[1:]
                        raw_state = str(src.get("status", "unchecked") or "unchecked")
                        count = src.get("count")
                        if src.get("stale", False):
                            state_text = "check required"
                        elif raw_state == "available" and isinstance(count, int) and not isinstance(count, bool) and count > 0:
                            state_text = f"{count} available"
                        else:
                            state_text = status_labels.get(raw_state, raw_state.replace("_", " "))
                        parts.append(f"{label}: {state_text}")
                    reason = " · ".join(parts) if parts else (raw_detail or "No recent update check")
                else:
                    reason = raw_detail
                evidence = (InsightEvidence("updates", "Observation state", reason),)
                results.append(
                    SystemInsight(
                        id="update-check",
                        category="updates_repos",
                        priority=85,
                        severity="info",
                        title="Check for updates",
                        why=reason,
                        evidence=evidence,
                        freshness=self._freshness(updates.get("sampled_at"), now),
                        benefit="Refreshes local package, Flatpak, and firmware update availability.",
                        route="maintenance:updates",
                        button="Check updates",
                        context={},
                        dismiss_key=build_dismiss_key("update-check", evidence),
                    )
                )
        return results
