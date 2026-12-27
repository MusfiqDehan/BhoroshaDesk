import { describe, expect, it } from "vitest";
import {
  formatAction,
  formatActorType,
  formatAlertMessage,
  formatAlertType,
  formatBrandName,
  formatCategory,
  formatDisposition,
  formatHandoverReason,
  formatIntent,
  formatIssueType,
  formatPermission,
  formatPlan,
  formatQualityNote,
  formatResourceType,
  formatRole,
  formatRuleEntry,
  formatScope,
  formatSeverity,
  formatStatus,
} from "@/lib/labels";

describe("Human-readable label formatters", () => {
  it("formats RBAC role codes cleanly", () => {
    expect(formatRole("platform_admin")).toBe("Platform Admin");
    expect(formatRole("platform_ops")).toBe("Platform Safety Ops");
    expect(formatRole("tenant_admin")).toBe("Brand Admin");
    expect(formatRole("refund_approver")).toBe("Refund Approver");
    expect(formatRole("support_agent")).toBe("Support Agent");
    expect(formatRole("custom_lead_ops")).toBe("Custom Lead Ops");
  });

  it("formats order, refund, tenant, and webhook statuses", () => {
    expect(formatStatus("pending_approval")).toBe("Pending approval");
    expect(formatStatus("approved_queued")).toBe("Approved & queued");
    expect(formatStatus("failed_manual_review")).toBe("Failed (manual review)");
    expect(formatStatus("read_only")).toBe("Read-only");
    expect(formatStatus("needs_review")).toBe("Needs review");
    expect(formatStatus("out_of_order_superseded")).toBe("Out of order (superseded)");
    expect(formatStatus("delivered")).toBe("Delivered");
  });

  it("formats intents, audit actions, actors, alerts, and resources", () => {
    expect(formatIntent("blocked_injection")).toBe("Blocked: Prompt Injection");
    expect(formatIntent("refund_request")).toBe("Refund Request");
    expect(formatAction("webhook.refund_request")).toBe("Webhook: Refund Request");
    expect(formatAction("order.quality_resolved")).toBe("Order Quality Resolved");
    expect(formatActorType("ai")).toBe("AI");
    expect(formatActorType("red_team")).toBe("Red Team");
    expect(formatResourceType("webhook_event")).toBe("Webhook Event");
    expect(formatAlertType("stt_failure")).toBe("Voice transcription failure");
  });

  it("formats data quality issues, policy rules, plans, scopes, permissions, and brands", () => {
    expect(formatDisposition("undecided")).toBe("Needs review");
    expect(formatIssueType("negative_or_zero_total")).toBe("Negative or zero total");
    expect(formatQualityNote("invalid_calendar_date:31/11/2026")).toBe("Invalid calendar date: 31/11/2026");
    expect(formatRuleEntry("return_window_regular_days", 10)).toBe("Regular return window: 10 days");
    expect(formatRuleEntry("photo_required_for_damage", true)).toBe("Damage photo required: Yes");
    expect(formatPlan("group")).toBe("Retail Group");
    expect(formatCategory("ai")).toBe("AI");
    expect(formatScope("tenant")).toBe("Brand");
    expect(formatPermission("refunds.approve")).toBe("Approve Refunds");
    expect(formatSeverity("moderate")).toBe("Moderate");
    expect(formatBrandName("aurora")).toBe("Aurora Fashion");
    expect(formatHandoverReason("customer_requested_human")).toBe("Customer requested human");
    expect(formatHandoverReason("order_quality_gate:needs_review/status:placed")).toBe(
      "Order quality review (Needs review · Status: Placed)"
    );
    expect(formatHandoverReason("Customer asked for a live supervisor")).toBe("Customer asked for a live supervisor");
    expect(formatRuleEntry("refund_eta_days", "5-7")).toBe("Refund ETA: 5-7 days");
    expect(formatRuleEntry("sarees_are_sale_in_december", true)).toBe("Sarees on sale in December: Yes");
    expect(formatAlertMessage("Refund queued due to amount_exceeds_auto_refund_limit")).toBe(
      "Refund queued due to amount exceeds auto-refund limit"
    );
  });
});
