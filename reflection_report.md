# Reflection Report — Munder Difflin Multi-Agent Quoting System

This report explains the agent architecture and the reasoning behind it,
discusses the evaluation results captured in `test_results.csv` and the
system's specific strengths, and proposes concrete, system-specific
improvements. It accompanies the workflow diagram in `agent_workflow.md` and
the implementation in `project_starter.py`.

---

## 1. Architecture and agent roles

The system is an **orchestrator-with-managed-workers** design built on
smolagents `ToolCallingAgent`. Four agents divide the work with no overlapping
duties, and each customer request flows through a single delegation boundary.

### The four agents

- **Orchestrator Agent** (`orchestrator_agent`). Holds **no domain tools of its
  own** — it is constructed with `tools=[]` and `managed_agents=[the three
  workers]`. Its job is to (a) receive the raw customer request as task input,
  (b) decide *live*, through its own reasoning, which worker(s) to call and in
  what order, and (c) synthesize the single customer-facing natural-language
  reply. It is the **only** component that emits prose to the customer.

- **Inventory Agent** (`inventory_agent`). Checks stock via `check_all_inventory`
  / `check_stock_level`, and — when stock is short of the requested quantity —
  estimates the supplier delivery date via `check_supplier_delivery`. It returns
  a per-item snapshot (stock, unit price, delivery date, stock status).

- **Quoting Agent** (`quoting_agent`). Builds the itemized quote, applies the
  bulk discount, and grounds pricing against history via `search_past_quotes`
  and the financial snapshot via `get_financial_snapshot`. It returns per-item
  `line_total`, `discount_pct`, a `total_amount`, and a `rationale`.

- **Ordering / Sales Agent** (`ordering_agent`). Verifies cash via
  `check_available_cash`, then records the sale via `record_transaction` when the
  order is fulfillable, or returns a decline-with-reason otherwise. It returns
  the final `status` and updated cash.

### The decisions that shaped this architecture

Three design decisions drove the shape of the system, and each fixed a concrete
failure mode observed during development:

1. **The orchestrator owns no domain tools and delegates live.** Rather than a
   fixed "classify → route Inventory → Quoting → Ordering" pipeline, the call
   order emerges from the orchestrator's reasoning per request. This keeps each
   worker's responsibility clean and testable (verified structurally in
   `test_orchestrator.py`: the orchestrator has zero domain tools and manages
   exactly three workers) while still allowing the natural Inventory → Quoting →
   Ordering sequence to occur because each phase consumes the previous phase's
   output.

2. **The request date and `request_id` live in code custody, not in the LLM.**
   Both are set in plain Python at the delegation boundary
   (`run_test_scenarios` sets `current_request_id` and `current_request_date`
   contextvars) and read directly by the date-sensitive tools — the tools take
   **no date parameter**, and `record_transaction` dates the sale from the
   request. This was not cosmetic: the first live run declined **all** requests
   because the agents were passing pre-seed dates to the tools, so cash read as
   `$0`. Moving the date into code custody eliminated an entire class of
   LLM-hallucinated-argument bugs at the source.

3. **`status` is derived in code from the cash-balance delta, not parsed from
   LLM prose.** Because the orchestrator emits only customer-facing text, the
   evaluation does not try to parse "fulfilled/declined" out of that text.
   Instead it compares cash before and after each request: cash moved ⇒
   `ORDER_FULFILLED`, else `ORDER_DECLINED`. This is sound because all seeded
   transactions are dated `2025-01-01` and requests are processed in ascending
   date order, so the only thing that can move cash within a request is a sale
   booked this run. Status therefore never depends on the model self-reporting
   accurately.

A shared **scoped-JSON envelope** (`build_tool_envelope` / `build_agent_envelope`,
returning `{status, request_id, data|result, errors}`) wraps every tool and
worker response, so the orchestrator consumes uniformly-shaped structured data
and the workers never emit customer prose.

---

## 2. Evaluation results and system strengths

The full, uncapped submission run processed all **20** requests in
`quote_requests_sample.csv` in ascending date order. The results in
`test_results.csv`:

| Metric | Target | Result |
|---|---|---|
| Requests fulfilled | ≥ 3 | **5** (requests 4, 7, 10, 14, 17) |
| Requests changing cash balance | ≥ 3 | **5** |
| Declines with justification | ≥ 1 | **15** |
| Leaked internals (ids, margins, errors) | 0 | **0** |

Cash rose monotonically from **$45,059.70** to **$51,100.55** across the run, as
each fulfilled sale brought revenue in; no fulfilled request ever drove cash
down, consistent with these being sales *to* customers.

### Specific strengths visible in the data

- **Fulfilled quotes are genuinely itemized, with a correct bulk discount on the
  clearest case.** Request 4 fulfilled 500 cardstock + 250 A4 sheets for
  **$5,191.25** and correctly stated a **15% bulk discount** — matching the coded
  policy (`BULK_DISCOUNT_PCT = 15` at/above `BULK_DISCOUNT_THRESHOLD = 100`
  units). Request 10 broke its $680.00 total into per-item lines ($425.00 glossy
  + $255.00 cardstock). Each fulfilled reply also carries a delivery date that
  meets the customer's requested timeline.

- **Declines are specific and defensible, not blanket refusals.** The declines
  are driven by real, per-item reasoning rather than a catch-all "no". Request 5
  was declined because the earliest restock date (April 9) fell *after* the
  required delivery date (April 15 — i.e. the deadline could not be met);
  request 1 itemized which items were out of stock and their estimated delivery
  dates. This shows the deadline-aware fulfillment logic (fulfill only when cash
  covers the total **and** every item is deliverable by the requested date) is
  working end-to-end.

- **No internal leakage on the full set.** A scan of all 20 responses found no
  transaction ids, profit margins, or internal error text — closing an
  internal-leakage regression seen in an earlier run, where a message had leaked
  transaction ids. The final orchestrator prompt keeps customer text clean
  across every row.

- **Robust status accounting.** Because status is derived from the cash delta
  rather than the model's own words, the five fulfilled rows are exactly the five
  rows where cash moved — the ledger and the reported status cannot disagree.

---

## 3. Concrete, system-specific improvements

Each of the following is grounded in a specific weakness observed in this run's
data or code, not a generic suggestion.

### 3.1 Enforce the bulk discount in a tool, not in the LLM prompt

The bulk-discount rate is currently *described* in the Quoting Agent's
instructions and *computed by the model*. The data shows this drifts: **request
14** ordered 500 sheets of cardstock — well above the coded threshold of 100
units — yet the response applied a **10% discount** ($67.50), when the coded
policy (`BULK_DISCOUNT_PCT = 15`) should have produced 15% ($63.75). The policy
lives in two places (a Python constant *and* prose the LLM re-derives), and the
LLM won the tie-break with the wrong number.
**Fix:** move discount computation into a deterministic pricing tool that takes
quantity and unit price and returns the discounted `line_total`, so the rate is
enforced by code and the constant is the single source of truth. The LLM would
then only *report* the number the tool computed, eliminating rate drift.

### 3.2 Add a proactive restock / purchasing capability

Every one of the 15 declines in this run was ultimately stock-driven (out of
stock, or the reorder could not beat the customer's deadline), and
`inventory_value` stayed flat at **$4,940.30** across all 20 requests — the
business never buys stock in, it only sells. The Inventory Agent *estimates*
supplier delivery dates but no agent ever places a replenishment order.
**Fix:** give the Ordering Agent (or a new Purchasing Agent) the ability to book
a `stock_orders` purchase transaction via `create_transaction` when a requested
item is low and cash allows, using the existing supplier-delivery estimate to
decide whether restocking in time is feasible. This would convert a class of
"out of stock → decline" outcomes into "restock now → fulfill on the requested
date," directly lifting the fulfillment rate instead of leaving demand on the
table.

### 3.3 Support partial fulfillment of multi-item orders

The current fulfillment rule is all-or-nothing: if *any* line item cannot be
delivered by the requested date, the whole order is declined (e.g. request 9,
where two of three items were deliverable by April 8 but the A4 paper only by
April 11, sank the entire order). For a paper wholesaler this leaves recoverable
revenue on the table.
**Fix:** extend the Ordering Agent to offer a partial quote — fulfill the
deliverable line items now and either back-order or explicitly exclude the rest —
returning a structured `partial_fulfillment` status. This needs a matching
`status` value in the evaluation and an orchestrator message template that
distinguishes "fully fulfilled", "partially fulfilled", and "declined".

---

## Note on the workflow diagram

The tool boxes in `agent_workflow.md` show the actual `@tool` wrapper signatures
(`check_all_inventory()`, `check_supplier_delivery(order_qty)`,
`record_transaction(txn_details)`, …), each annotated with the starter helper it
wraps; none takes a date argument. The diagram also includes a
`run_test_scenarios()` code-custody node showing where `current_request_id` /
`current_request_date` are set and read by every tool (see §1, decision 2). The
diagram and this report therefore describe the same implementation.
