# Agent Workflow Diagram

## Architecture Overview

Four agents, no overlapping duties. The Orchestrator holds no domain tools of its own — it only decides, live, which managed agent to call and composes that agent's task text.

- **Orchestrator Agent**: Receives the customer request as its task input, delegates via `managed_agents`, and synthesizes the final response. Holds no inventory/pricing/transaction tools itself.
- **Inventory Agent**: Checks stock via `check_all_inventory()` / `check_stock_level(item_name)`, and estimates supplier delivery for a reorder via `check_supplier_delivery(order_qty)`.
- **Quoting Agent**: Generates itemized quotes, applies bulk discounts, references historical pricing via `search_past_quotes(search_terms)`, checks financial health via `get_financial_snapshot()`.
- **Ordering / Sales Agent**: Verifies cash via `check_available_cash()`, then finalizes the sale via `record_transaction(txn_details)`.

> **Date & id custody (code, not LLM).** `run_test_scenarios()` sets the
> `current_request_id` and `current_request_date` contextvars in plain Python at
> the delegation boundary. Every tool reads them directly, so **no tool takes a
> date argument** and `record_transaction` dates the sale from the request. This
> keeps the id and date out of LLM-supplied arguments entirely.

## Mermaid Diagram

```mermaid
graph TD
    classDef orchestrator fill:#f9e6cb,stroke:#d4a017,stroke-width:2px,color:#333;
    classDef inventoryAgent fill:#a8e6cf,stroke:#3d8b4e,stroke-width:2px,color:#333;
    classDef quotingAgent fill:#ffd3b6,stroke:#c06529,stroke-width:2px,color:#333;
    classDef orderingAgent fill:#dcd3ff,stroke:#6b4fa0,stroke-width:2px,color:#333;
    classDef tool fill:#ffe8e8,stroke:#c53a3a,stroke-width:1.5px,color:#333,stroke-dasharray: 5 5;
    classDef customer fill:#d4f0ff,stroke:#2a7ab5,stroke-width:2px,color:#333;
    classDef dataStore fill:#f0f0f0,stroke:#666,stroke-width:1px,color:#333;
    classDef codeCustody fill:#fff6d6,stroke:#b58900,stroke-width:2px,color:#333,stroke-dasharray: 3 3;

    Customer(["Customer<br/>Quote Request"]):::customer

    Eval["<b>run_test_scenarios()</b> (code)<br/><i>Sets, in plain Python at the<br/>delegation boundary:</i><br/>current_request_id<br/>current_request_date<br/><i>(contextvars — never LLM-supplied)</i>"]:::codeCustody

    Orchestrator["<b>Orchestrator Agent</b><br/><i>Responsibilities:</i><br/>- Receive request as task input<br/>- Decide live, via managed_agents,<br/>&nbsp;&nbsp;which worker(s) to call and when<br/>- Compose each worker's task text<br/>- Synthesize final NL response<br/><i>No domain tools of its own —<br/>no classification step, no fixed route</i>"]:::orchestrator

    class Orchestrator orchestrator

    InventoryAgent["<b>Inventory Agent</b><br/>- Check stock + unit prices<br/>- Estimate supplier delivery for reorders<br/>- Return per-item stock_status (Flow 2)"]:::inventoryAgent

    Inv_All["<b>check_all_inventory()</b><br/><i>Purpose:</i> list every in-stock item + unit price<br/><i>Wraps helper:</i> get_all_inventory()<br/><i>→ envelope: {item: {stock, unit_price}}</i>"]:::tool
    Inv_Stock["<b>check_stock_level(item_name)</b><br/><i>Purpose:</i> current stock for one item<br/><i>Wraps helper:</i> get_stock_level()<br/><i>→ envelope: {item_name, current_stock}</i>"]:::tool
    Inv_Delivery["<b>check_supplier_delivery(order_qty)</b><br/><i>Purpose:</i> estimate reorder delivery date<br/><i>Wraps helper:</i> get_supplier_delivery_date()<br/><i>→ envelope: {delivery_date, lead_days}</i>"]:::tool

    InventoryAgent -->|"(no args)"| Inv_All
    Inv_All -->|"stock + unit_price"| InventoryAgent
    InventoryAgent -->|"item_name"| Inv_Stock
    Inv_Stock -->|"current_stock"| InventoryAgent
    InventoryAgent -->|"order_qty"| Inv_Delivery
    Inv_Delivery -->|"delivery_date, lead_days"| InventoryAgent

    QuotingAgent["<b>Quoting Agent</b><br/>- Generate quote<br/>- Apply bulk discounts<br/>- Compare historical pricing<br/>- Return itemized line_totals + rationale"]:::quotingAgent

    Quote_SearchHistory["<b>search_past_quotes(search_terms, limit=5)</b><br/><i>Purpose:</i> find comparable historical quotes<br/><i>Wraps helper:</i> search_quote_history()<br/><i>→ envelope: {matches[]}</i>"]:::tool
    Quote_FinReport["<b>get_financial_snapshot()</b><br/><i>Purpose:</i> cash + inventory value + top sellers<br/><i>Wraps helper:</i> generate_financial_report()<br/><i>→ envelope: {cash_balance, inventory_value,<br/>top_selling_products}</i>"]:::tool

    QuotingAgent -->|"search_terms, limit=5"| Quote_SearchHistory
    Quote_SearchHistory -->|"matches[]"| QuotingAgent
    QuotingAgent -->|"(no args)"| Quote_FinReport
    Quote_FinReport -->|"cash_balance, inventory_value,<br/>top_selling_products"| QuotingAgent

    OrderingAgent["<b>Ordering / Sales Agent</b><br/>- Check cash balance<br/>- Finalize transaction (dated from request)<br/>- Return status + updated cash (Flow 6)"]:::orderingAgent

    Ord_Transaction["<b>record_transaction(txn_details)</b><br/><i>Purpose:</i> book the sale (date from contextvar)<br/><i>Wraps helper:</i> create_transaction()<br/><i>Input: dict{item_name, transaction_type,<br/>quantity, price}</i><br/><i>→ envelope: {transaction_id, transaction_type}</i>"]:::tool
    Ord_CashBal["<b>check_available_cash()</b><br/><i>Purpose:</i> current operating cash balance<br/><i>Wraps helper:</i> get_cash_balance()<br/><i>→ envelope: {cash_balance}</i>"]:::tool

    OrderingAgent -->|"txn_details dict"| Ord_Transaction
    Ord_Transaction -->|"transaction_id"| OrderingAgent
    OrderingAgent -->|"(no args)"| Ord_CashBal
    Ord_CashBal -->|"cash_balance"| OrderingAgent

    DB[("<b>munder_difflin.db</b><br/>transactions<br/>inventory<br/>quote_requests<br/>quotes")]:::dataStore

    Customer -->|"1. Request<br/>(items, qty, event context)"| Eval
    Eval -->|"request + date, request_id set in code"| Orchestrator

    Orchestrator -->|"2. managed_agents call:<br/>inventory_agent(task=...)"| InventoryAgent
    InventoryAgent -->|"stock + delivery result"| Orchestrator

    Orchestrator -->|"3. managed_agents call:<br/>quoting_agent(task=...)"| QuotingAgent
    QuotingAgent -->|"items[], line_totals,<br/>total_amount, rationale"| Orchestrator

    Orchestrator -->|"4. managed_agents call:<br/>ordering_agent(task=...)"| OrderingAgent
    OrderingAgent -->|"status,<br/>updated_cash_balance"| Orchestrator

    Orchestrator -->|"5. Final NL response<br/>(quote/decline + timeline)"| Customer

    Eval -.->|"current_request_date / current_request_id<br/>read by every tool"| Inv_All
    Eval -.-> Inv_Stock
    Eval -.-> Inv_Delivery
    Eval -.-> Quote_FinReport
    Eval -.-> Ord_Transaction
    Eval -.-> Ord_CashBal

    Inv_All -.->|reads| DB
    Inv_Stock -.->|reads| DB
    Inv_Delivery -.->|reads| DB
    Quote_SearchHistory -.->|reads| DB
    Quote_FinReport -.->|reads| DB
    Ord_Transaction -.->|writes| DB
    Ord_CashBal -.->|reads| DB
```

## Legend

| Element | Meaning |
|---|---|
| Customer (blue) | External entity |
| Orchestrator (gold) | No domain tools; decides delegation live, synthesizes final NL response only |
| Inventory / Quoting / Ordering (green/orange/purple) | Workers — structured (scoped-JSON envelope) data only, no customer-facing text |
| Dashed red boxes | `@tool` wrappers around `project_starter.py` helpers; each returns a scoped-JSON envelope |
| Dashed gold box (`run_test_scenarios`) | Code-custody boundary — sets `current_request_id` / `current_request_date` contextvars that every tool reads |
| Cylinder | Shared SQLite store |

## Key changes from earlier version

- **Live delegation, not a fixed route.** Steps 2–4 are no longer a hardcoded "route to Inventory → Quoting → Ordering". They're `managed_agents` tool calls the Orchestrator's own reasoning issues per request — typically in this order because each phase needs the last one's output, but decided live. The Orchestrator has no "classify request" or "check cash balance threshold" step — cash checking is the Ordering Agent's job alone.
- **Tools take no date argument (code-custody dates).** The tool boxes show the actual `@tool` wrapper signatures — `check_all_inventory()`, `check_supplier_delivery(order_qty)`, `record_transaction(txn_details)`, etc. None accepts a date: the request date and `request_id` are set in plain Python by `run_test_scenarios()` (the gold box) and read from contextvars inside each tool. This is what fixed the original all-declines bug (agents were passing pre-seed dates, so cash read as $0). Each tool returns a `{status, request_id, data, errors}` envelope rather than a raw helper value.