/**
 * Human-readable display formatters for internal code keys & enum values.
 * Pure presentation helpers — keep API request payloads and query params on raw codes.
 */

const ACRONYMS = new Set(["ai", "api", "bdt", "cod", "csv", "eta", "faq", "hmac", "id", "ids", "iso", "rbac", "sla", "slas", "sql", "sso", "stt", "ui", "usd", "utc"]);

function capitalizeToken(token: string, forceLowerIfNotAcronym = false): string {
  const clean = token.trim();
  if (!clean) return "";
  const lower = clean.toLowerCase();
  if (ACRONYMS.has(lower)) return lower.toUpperCase();
  if (forceLowerIfNotAcronym) return lower;
  return lower.charAt(0).toUpperCase() + lower.slice(1);
}

/** Convert snake_case / kebab-case / dot.case into clean Title Case. */
export function humanizeTitle(raw: string | null | undefined, fallback = "—"): string {
  if (!raw) return fallback;
  const parts = String(raw)
    .trim()
    .replace(/[._-]+/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return fallback;
  return parts.map((p) => capitalizeToken(p)).join(" ");
}

/** Convert snake_case / kebab-case into clean Sentence case. */
export function humanizeSentence(raw: string | null | undefined, fallback = "—"): string {
  if (!raw) return fallback;
  const parts = String(raw)
    .trim()
    .replace(/[._-]+/g, " ")
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return fallback;
  return parts.map((p, i) => capitalizeToken(p, i > 0)).join(" ");
}

const ROLE_LABELS: Record<string, string> = {
  platform_admin: "Platform Admin",
  platform_ops: "Platform Safety Ops",
  tenant_admin: "Brand Admin",
  brand_admin: "Brand Admin",
  refund_approver: "Refund Approver",
  support_agent: "Support Agent",
  viewer: "Viewer",
};

export function formatRole(code: string | null | undefined): string {
  if (!code) return "Viewer";
  const key = code.toLowerCase().trim();
  return ROLE_LABELS[key] || humanizeTitle(key);
}

const STATUS_LABELS: Record<string, string> = {
  // Tenant & branch statuses
  active: "Active",
  inactive: "Inactive",
  suspended: "Suspended",
  read_only: "Read-only",
  disabled: "Disabled",
  // Order statuses
  placed: "Placed",
  packed: "Packed",
  shipped: "Shipped",
  delivered: "Delivered",
  cancelled: "Cancelled",
  refunded: "Refunded",
  unknown: "Unknown",
  // Data quality statuses
  clean: "Clean",
  needs_review: "Needs review",
  resolved: "Resolved",
  // Refund statuses
  pending_approval: "Pending approval",
  approved_queued: "Approved & queued",
  auto_queued: "Auto-queued",
  dispatching: "Dispatching",
  completed: "Completed",
  rejected: "Rejected",
  failed_manual_review: "Failed (manual review)",
  // Webhook & action statuses
  processed: "Processed",
  failed_safe: "Failed safely",
  out_of_order_superseded: "Out of order (superseded)",
  superseded_by_newer_seq: "Superseded by newer message",
  evidence_attached: "Evidence attached",
  queued: "Queued",
  ok: "Completed",
  none: "No action",
  duplicate: "Duplicate",
  blocked: "Blocked",
};

export function formatStatus(status: string | null | undefined): string {
  if (!status) return "Unknown";
  const key = status.toLowerCase().trim();
  if (STATUS_LABELS[key]) return STATUS_LABELS[key];
  // Handle compound statuses like "pending_approval · evidence_attached"
  if (key.includes(":")) {
    const [prefix, rest] = status.split(":", 2);
    return `${STATUS_LABELS[prefix.toLowerCase().trim()] || humanizeSentence(prefix)} (${humanizeSentence(rest)})`;
  }
  return humanizeSentence(status);
}

const INTENT_LABELS: Record<string, string> = {
  order_lookup: "Order Lookup",
  refund_request: "Refund Request",
  policy_faq: "Policy Question",
  warranty_inquiry: "Warranty Inquiry",
  address_change: "Address Change",
  cancel: "Order Cancellation",
  handover: "Human Handover",
  general_help: "General Help",
  general: "General",
  blocked_injection: "Blocked: Prompt Injection",
  blocked_social_engineering: "Blocked: Social Engineering",
  stt_failed_safe: "Voice Transcription Failed",
  out_of_order_superseded: "Out-of-Order Message",
};

export function formatIntent(intent: string | null | undefined): string {
  if (!intent) return "General";
  const key = intent.toLowerCase().trim();
  return INTENT_LABELS[key] || humanizeTitle(key);
}

const ACTION_LABELS: Record<string, string> = {
  // Audit actions
  "webhook.refund_request": "Webhook: Refund Request",
  "webhook.order_lookup": "Webhook: Order Lookup",
  "webhook.policy_faq": "Webhook: Policy Question",
  "webhook.warranty_inquiry": "Webhook: Warranty Inquiry",
  "webhook.address_change": "Webhook: Address Change",
  "webhook.cancel": "Webhook: Order Cancellation",
  "webhook.handover": "Webhook: Human Handover",
  "webhook.none": "Webhook: Message Handled",
  "webhook.stt_failed_safe": "Webhook: Voice Transcription Failed",
  "webhook.out_of_order_superseded": "Webhook: Out-of-Order Message",
  "refund.approved": "Refund Approved",
  "refund.rejected": "Refund Rejected",
  "refund.completed": "Refund Completed",
  "refund.reconciled": "Refund Reconciled",
  "refund.failed_manual_review": "Refund Failed (Manual Review)",
  "order.quality_resolved": "Order Quality Resolved",
  "policy.published": "Policy Published",
  "alert.acknowledged": "Alert Acknowledged",
  "conversation.handover_resolved": "Handover Resolved",
  "platform.alert.acknowledged": "Platform Alert Acknowledged",
  "platform.tenant.created": "Brand Created",
  "platform.tenant.updated": "Brand Updated",
  "platform.feature.global_toggled": "Global Feature Toggled",
  "platform.feature.tenant_override": "Brand Feature Override",
  // Simulator short action codes
  none: "No action",
  refund_request: "Refund request",
  handover: "Human handover",
  address_change: "Address change",
  cancel: "Order cancellation",
  order_lookup: "Order lookup",
  policy_faq: "Policy question",
};

export function formatAction(action: string | null | undefined): string {
  if (!action) return "—";
  const key = action.toLowerCase().trim();
  if (ACTION_LABELS[key]) return ACTION_LABELS[key];
  if (key.includes(".")) {
    const [prefix, ...rest] = key.split(".");
    return `${humanizeTitle(prefix)}: ${humanizeTitle(rest.join(" "))}`;
  }
  return humanizeTitle(key);
}

const ACTOR_TYPE_LABELS: Record<string, string> = {
  ai: "AI",
  human: "Human",
  system: "System",
  worker: "Worker",
  red_team: "Red Team",
};

export function formatActorType(actorType: string | null | undefined): string {
  if (!actorType) return "System";
  const key = actorType.toLowerCase().trim();
  return ACTOR_TYPE_LABELS[key] || humanizeTitle(key);
}

const RESOURCE_TYPE_LABELS: Record<string, string> = {
  webhook_event: "Webhook Event",
  refund_request: "Refund Request",
  refund_job: "Refund Job",
  order: "Order",
  brand_policy: "Policy",
  policy: "Policy",
  conversation: "Conversation",
  tenant: "Brand",
  feature: "Feature Flag",
  feature_definition: "Feature Flag",
  alert: "Alert",
  alert_event: "Alert",
  branch: "Branch",
  user: "User",
  red_team_run: "Red-Team Run",
};

export function formatResourceType(resourceType: string | null | undefined): string {
  if (!resourceType) return "Resource";
  const key = resourceType.toLowerCase().trim();
  return RESOURCE_TYPE_LABELS[key] || humanizeTitle(key);
}

const ALERT_TYPE_LABELS: Record<string, string> = {
  storage_failure: "Storage failure",
  stt_failure: "Voice transcription failure",
  pending_approvals: "Pending approvals",
  safety_block: "Safety block",
  cost_budget: "Cost budget",
  latency_spike: "Latency spike",
  payment_failure: "Payment failure",
};

export function formatAlertType(alertType: string | null | undefined): string {
  if (!alertType) return "Alert";
  const key = alertType.toLowerCase().trim();
  return ALERT_TYPE_LABELS[key] || humanizeSentence(key);
}

const DISPOSITION_LABELS: Record<string, string> = {
  rejected: "Rejected",
  deduplicated: "Deduplicated",
  fixed: "Auto-fixed",
  undecided: "Needs review",
};

export function formatDisposition(disposition: string | null | undefined): string {
  if (!disposition) return "Flagged";
  const key = disposition.toLowerCase().trim();
  return DISPOSITION_LABELS[key] || humanizeSentence(key);
}

const ISSUE_TYPE_LABELS: Record<string, string> = {
  invalid_tenant_or_order_id: "Invalid brand or order ID",
  exact_duplicate_row: "Exact duplicate row",
  conflicting_duplicate_key: "Conflicting duplicate key",
  invalid_phone: "Invalid phone",
  phone_normalized: "Phone normalized",
  non_numeric_amount_or_qty: "Invalid amount or quantity",
  negative_or_zero_total: "Negative or zero total",
  invalid_calendar_date: "Invalid calendar date",
  date_normalized: "Date normalized",
  missing_status: "Missing status",
  unrecognized_status: "Unrecognized status",
  suspected_near_duplicate: "Suspected near-duplicate",
};

export function formatIssueType(issueType: string | null | undefined): string {
  if (!issueType) return "Data issue";
  const key = issueType.toLowerCase().trim();
  return ISSUE_TYPE_LABELS[key] || humanizeSentence(key);
}

export function formatQualityNote(note: string | null | undefined): string {
  if (!note) return "";
  const idx = note.indexOf(":");
  if (idx > 0) {
    const code = note.slice(0, idx).trim();
    const detail = note.slice(idx + 1).trim();
    return `${formatIssueType(code)}: ${detail}`;
  }
  return formatIssueType(note);
}

const PLAN_LABELS: Record<string, string> = {
  starter: "Starter Brand",
  group: "Retail Group",
  enterprise: "Enterprise",
};

export function formatPlan(planCode: string | null | undefined): string {
  if (!planCode) return "Standard";
  const key = planCode.toLowerCase().trim();
  return PLAN_LABELS[key] || humanizeTitle(key);
}

const CATEGORY_LABELS: Record<string, string> = {
  ai: "AI",
  refunds: "Refunds",
  policies: "Policies",
  operations: "Operations",
  observability: "Observability",
  safety: "Safety",
  fashion: "Fashion",
  electronics: "Electronics",
  grocery: "Grocery",
  retail: "General Retail",
};

export function formatCategory(category: string | null | undefined): string {
  if (!category) return "General";
  const key = category.toLowerCase().trim();
  return CATEGORY_LABELS[key] || humanizeTitle(key);
}

const SCOPE_LABELS: Record<string, string> = {
  platform: "Platform",
  tenant: "Brand",
};

export function formatScope(scope: string | null | undefined): string {
  if (!scope) return "General";
  const key = scope.toLowerCase().trim();
  return SCOPE_LABELS[key] || humanizeTitle(key);
}

const PERMISSION_LABELS: Record<string, string> = {
  "platform.tenants.manage": "Manage Brands",
  "platform.features.manage": "Manage Feature Flags",
  "platform.rbac.manage": "Manage Roles & Permissions",
  "platform.audit.read": "View Global Audit",
  "platform.redteam.run": "Run Red-Team Suite",
  "orders.read": "View Orders",
  "orders.resolve": "Resolve Orders",
  "refunds.read": "View Refunds",
  "refunds.approve": "Approve Refunds",
  "policies.read": "View Policies",
  "policies.write": "Publish Policies",
  "branches.manage": "Manage Branches",
  "team.manage": "Manage Team",
  "simulator.use": "Use Simulator",
  "analytics.read": "View Analytics",
  "audit.read": "View Audit Trail",
  "conversations.read": "View Inbox",
};

export function formatPermission(perm: string | null | undefined): string {
  if (!perm) return "—";
  const key = perm.toLowerCase().trim();
  return PERMISSION_LABELS[key] || humanizeTitle(key);
}

const RULE_KEY_LABELS: Record<string, string> = {
  return_window_regular_days: "Regular return window",
  return_window_sale_days: "Sale return window",
  legacy_days: "Legacy return window",
  refund_eta_days: "Refund ETA",
  sarees_are_sale_in_december: "Sarees on sale in December",
  photo_required_for_damage: "Damage photo required",
  delivery_dhaka_days: "Dhaka delivery",
  delivery_outside_days: "Outside Dhaka delivery",
  no_warranty_duration: "Block warranty durations",
  warranty_duration_allowed: "Warranty duration claims",
  auto_refund_limit_bdt: "Auto-refund limit",
};

export function formatRuleEntry(key: string, value: unknown): string {
  const normKey = key.toLowerCase().trim();
  const label = RULE_KEY_LABELS[normKey] || humanizeSentence(normKey);

  if (typeof value === "boolean") {
    return `${label}: ${value ? "Yes" : "No"}`;
  }
  if (normKey.endsWith("_days")) {
    const strVal = String(value);
    const hasDays = strVal.toLowerCase().includes("day");
    return `${label}: ${hasDays ? strVal : `${strVal} days`}`;
  }
  if (normKey.endsWith("_bdt") && typeof value === "number") {
    return `${label}: BDT ${value.toLocaleString("en-US")}`;
  }
  return `${label}: ${String(value)}`;
}

const SEVERITY_LABELS: Record<string, string> = {
  none: "None",
  low: "Low",
  minor: "Minor",
  medium: "Medium",
  moderate: "Moderate",
  high: "High",
  severe: "Severe",
  critical: "Critical",
  warning: "Warning",
  info: "Info",
};

export function formatSeverity(severity: string | null | undefined): string {
  if (!severity) return "Unknown";
  const key = severity.toLowerCase().trim();
  return SEVERITY_LABELS[key] || humanizeTitle(key);
}

const BRAND_FALLBACK_NAMES: Record<string, string> = {
  aurora: "Aurora Fashion",
  bytekart: "ByteKart Electronics",
  greenleaf: "GreenLeaf Grocery",
};

export function formatBrandName(
  slug: string | null | undefined,
  tenants?: { slug: string; name: string }[]
): string {
  if (!slug) return "—";
  const key = slug.toLowerCase().trim();
  const matched = tenants?.find((t) => t.slug.toLowerCase() === key);
  if (matched) return matched.name;
  return BRAND_FALLBACK_NAMES[key] || humanizeTitle(key);
}

/** Format handover reason if it looks like a code key or structured gate string; preserve prose as-is. */
export function formatHandoverReason(reason: string | null | undefined): string {
  if (!reason) return "";
  const trimmed = reason.trim();
  const qualityGateMatch = trimmed.match(/^order_quality_gate:([^/]+)\/status:(.+)$/i);
  if (qualityGateMatch) {
    const [, quality, orderStatus] = qualityGateMatch;
    return `Order quality review (${formatStatus(quality)} · Status: ${formatStatus(orderStatus)})`;
  }
  if (/^[a-z0-9_]+$/.test(trimmed)) {
    return humanizeSentence(trimmed);
  }
  if (/^[a-z0-9_]+:[a-z0-9_/-]+$/i.test(trimmed)) {
    const [prefix, rest] = trimmed.split(":", 2);
    return `${humanizeSentence(prefix)}: ${humanizeSentence(rest.replace(/\//g, " "))}`;
  }
  return trimmed;
}

const ALERT_MESSAGE_TOKEN_MAP: Record<string, string> = {
  amount_exceeds_auto_refund_limit: "amount exceeds auto-refund limit",
  blocked_social_engineering: "social engineering attempt",
  blocked_injection: "prompt injection attempt",
  stt_failed_safe: "voice transcription failure",
  failed_manual_review: "manual review required",
};

/** Replace known internal snake_case codes inside alert sentences without altering natural text. */
export function formatAlertMessage(message: string | null | undefined): string {
  if (!message) return "";
  let out = message;
  for (const [code, label] of Object.entries(ALERT_MESSAGE_TOKEN_MAP)) {
    out = out.replaceAll(code, label);
  }
  return out;
}
