Subject: Safe v1 launch plan for Aurora, ByteKart, and GreenLeaf support

Hi,

I understand the goal of automating support quickly across all three brands. After last month's cross-brand leak and duplicate refunds, I recommend a phased launch rather than letting AI handle everything unchecked next week.

**Ready next week:**
- Brand-isolated support for Aurora, ByteKart, and GreenLeaf in Bangla, English, and Banglish (database-enforced isolation so no brand or customer can see another's orders).
- Order lookup, pre-shipping cancellations and address changes, return/delivery policy answers, and instant handover to a human agent.
- Automatic processing of duplicate or out-of-order messages without repeating actions.
- Safe refunds up to BDT 2,000 using idempotency keys and provider reconciliation, eliminating duplicate payouts.
- A simple approval screen for refunds above BDT 2,000, live policy updates without engineering redeploys, and full audit history.
- Clean order import flagging bad records (negative totals, impossible dates, missing statuses) instead of guessing.

**Not automated next week (and why):**
- **Refunds above BDT 2,000:** stay behind one-click human approval to protect cash flow.
- **Quarantined or missing-status orders:** escalate to staff so we never act on incomplete data.
- **Warranty duration promises (ByteKart):** blocked by policy; replies direct customers to the box warranty card.
- **Full channel rollout (WhatsApp/Messenger):** launches after the webhook passes one week of real traffic review.

This gives your team immediate speed safely, with clear paths to expand automation once we review week-one accuracy together.

<br>
Best Regards,<br><br>
Md. Musfiqur Rahaman <br>
Lead Engineer <br>
BhoroshaDesk
