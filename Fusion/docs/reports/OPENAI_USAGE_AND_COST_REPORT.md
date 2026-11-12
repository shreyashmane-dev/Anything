# FUSION-AI — OPENAI TOKEN USAGE & COST CONTROL REPORT

**Document ID:** `FUSION-FIN-OAI-03`  
**Date:** 2026-11-08  
**Component:** Financial Guardrail & Token Accounting Engine  
**Exchange Rate:** 1 USD = 87.00 INR (Configurable via `OPENAI_USD_TO_INR_RATE`)  

---

## 1. Executive Summary

To prevent unexpected billing surges and grant users complete financial transparency, FUSION-AI incorporates an application-side token accounting and monthly spending guardrail system (`backend/core/llm/pricing.py`).

---

## 2. Model Pricing Matrix (Per 1 Million Tokens)

| Model Name | Input Price (USD) | Output Price (USD) | Input (INR) | Output (INR) | Primary Use Case in FUSION |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`gpt-4o-mini`** | **$0.15** | **$0.60** | **₹13.05** | **₹52.20** | **Default: Multi-tool routing, voice, chat** |
| **`gpt-4o`** | $2.50 | $10.00 | ₹217.50 | ₹870.00 | Complex reasoning & technical synthesis |
| **`o3-mini`** | $1.10 | $4.40 | ₹95.70 | ₹382.80 | Advanced STEM, math & logic tasks |
| **`gpt-4-turbo`** | $10.00 | $30.00 | ₹870.00 | ₹2,610.00 | Legacy high-context capacity |

*Note: Pricing is configurable in `backend/core/llm/pricing.py` and defaults to official OpenAI enterprise rates.*

---

## 3. Token & Cost Accounting Formulas

For any given request:
$$\text{Cost}_{\text{USD}} = \left(\frac{\text{Prompt Tokens}}{1,000,000} \times \text{Rate}_{\text{input}}\right) + \left(\frac{\text{Completion Tokens}}{1,000,000} \times \text{Rate}_{\text{output}}\right)$$
$$\text{Cost}_{\text{INR}} = \text{Cost}_{\text{USD}} \times \text{Rate}_{\text{USD}\to\text{INR}}$$

Every transaction records:
- `user_id` (foreign key to authorized user)
- `request_id` (OpenAI trace identifier)
- `model` (e.g. `gpt-4o-mini`)
- `prompt_tokens` & `completion_tokens`
- `estimated_cost_usd` & `estimated_cost_inr`
- `purpose` (`chat`, `tool_call`, `briefing`)
- `status` (`success`, `quota_exhausted`, `auth_error`, `timeout`)
- `created_at` (UTC timestamp)

---

## 4. Spending Guardrail Enforcement Workflow

```mermaid
sequenceDiagram
    participant User as Operator / Settings
    participant GW as UnifiedModelGateway
    participant Guard as Spending Guardrail
    participant DB as SQLite WAL (openai_usage)
    participant OAI as OpenAI API
    
    User->>GW: Request ("Launch Excel and create budget")
    GW->>Guard: check_spending_guardrail(user_id)
    Guard->>DB: Query current month total_cost_inr
    DB-->>Guard: Returns sum (e.g. ₹42.50 spent of ₹100.00 allowance)
    
    alt Allowance == ₹0 (Zero-Cost Standby)
        Guard-->>GW: Blocked: zero_allowance_configured
        GW->>User: Fall back to local engine (₹0 cost guarantee)
    else Spent >= Allowance (Cap Exceeded)
        Guard-->>GW: Blocked: monthly_allowance_exceeded
        GW->>User: Fall back to local engine (hard cutoff)
    else Spent >= 80% of Allowance (Warning Threshold)
        Guard-->>GW: Allowed with warning flag (80% used)
        GW->>OAI: Execute Chat Completion with Tools
        OAI-->>GW: Return completion & usage metrics
        GW->>DB: record_openai_usage(...)
        GW-->>User: Result + Spending Warning
    else Within Budget (< 80%)
        Guard-->>GW: Allowed
        GW->>OAI: Execute Chat Completion with Tools
        OAI-->>GW: Return completion & usage metrics
        GW->>DB: record_openai_usage(...)
        GW-->>User: Result
    end
```

---

## 5. Important Operator Notice & Best Practices

> [!IMPORTANT]
> **Application-Side Estimate Disclaimer:** FUSION-AI's token and cost calculations are local application-side estimates derived from reported token usage. They do not constitute an authoritative billing statement from OpenAI.
> 
> **Operator Recommendation:** Operators must configure hard monthly spending limits, soft alerts, and payment methods directly in their OpenAI dashboard at [platform.openai.com/account/billing/limits](https://platform.openai.com/account/billing/limits).

