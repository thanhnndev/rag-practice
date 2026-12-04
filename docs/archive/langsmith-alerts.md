# LangSmith Alert Configuration Guide

## Overview

LangSmith provides built-in monitoring and alerting capabilities for traced LLM runs. Alert rules are configured through the **LangSmith web dashboard** — not via the Python SDK. Once configured, alerts notify your team via email, Slack webhook, or other notification channels when error rates, latency thresholds, or other metrics exceed acceptable limits.

For the **Luật Giáo Dục (Legal Education Law) agent**, alerts are critical for catching:

- **RAG pipeline failures**: Vector DB connection errors, embedding API timeouts, GraphRAG retrieval failures
- **LLM provider outages**: DashScope or OpenAI API degradation
- **Anomalous latency**: Spikes caused by expensive retrieval paths or network issues
- **Error cascades**: Repeated failures that may indicate misconfigured endpoints or expired API keys

---

## Prerequisites

- Access to the LangSmith project at [smith.langchain.com](https://smith.langchain.com)
- **LangSmith Plus** or higher plan (alerting is not available on the free Developer tier)
- A notification endpoint (email address, Slack webhook URL, or PagerDuty integration)

---

## Step-by-Step Alert Configuration

### Step 1: Navigate to Your Project

1. Log in to [smith.langchain.com](https://smith.langchain.com)
2. From the project list, select **`luat-giao-duc-agent`**
3. Confirm you can see the Runs dashboard with trace data

### Step 2: Open Alert Rules Settings

1. In the left sidebar, click **Settings** (gear icon)
2. Select **Monitoring** from the Settings menu
3. Click **Alert Rules** to view existing rules or create new ones

### Step 3: Create Error Rate Alert

1. Click **+ Create Alert Rule**
2. Configure the following:

   | Field            | Value                          |
   |------------------|--------------------------------|
   | **Metric**       | Error Rate                     |
   | **Condition**    | `>` (greater than)             |
   | **Threshold**    | `10%`                          |
   | **Time Window**  | `5 minutes`                    |
   | **Name**         | `High Error Rate`              |
   | **Description**  | `RAG pipeline or LLM API error rate exceeds 10% over 5 minutes` |

3. This alert fires when more than 10% of runs in any 5-minute window have `error=true`, indicating systematic failures in the legal knowledge retrieval or LLM response pipeline.

### Step 4: Create Latency P95 Alert

1. Click **+ Create Alert Rule**
2. Configure the following:

   | Field            | Value                          |
   |------------------|--------------------------------|
   | **Metric**       | Latency (p95)                  |
   | **Condition**    | `>` (greater than)             |
   | **Threshold**    | `30 seconds`                   |
   | **Time Window**  | `5 minutes`                    |
   | **Name**         | `High Latency (p95)`           |
   | **Description**  | `95th percentile response time exceeds 30 seconds` |

3. The 30-second threshold accounts for the GraphRAG retrieval path, which can be slower than direct vector search. If your system uses vector-only retrieval, consider lowering this to `15 seconds`.

### Step 5: Create Token Usage Spike Alert (Optional)

1. Click **+ Create Alert Rule**
2. Configure the following:

   | Field            | Value                          |
   |------------------|--------------------------------|
   | **Metric**       | Total Tokens (average)         |
   | **Condition**    | `>` (greater than)             |
   | **Threshold**    | `50,000 tokens`                |
   | **Time Window**  | `10 minutes`                   |
   | **Name**         | `Token Usage Spike`            |
   | **Description**  | `Average token consumption per run exceeds 50K — possible infinite tool-call loop` |

3. Useful for catching agent loops that get stuck in repeated tool-call cycles (e.g., the retrieval tool returning empty results and the agent retrying indefinitely).

### Step 6: Create Run Volume Drop Alert (Optional)

1. Click **+ Create Alert Rule**
2. Configure the following:

   | Field            | Value                          |
   |------------------|--------------------------------|
   | **Metric**       | Run Count                      |
   | **Condition**    | `<` (less than)                |
   | **Threshold**    | `1 run per 5 minutes`          |
   | **Time Window**  | `15 minutes`                   |
   | **Name**         | `Low Traffic — Possible Outage`|
   | **Description**  | `Agent received fewer than expected requests — possible upstream outage` |

3. Helps detect when the FastAPI server becomes unreachable or when the API gateway drops traffic.

### Step 7: Configure Notification Channels

1. In **Settings → Monitoring → Notification Channels**, click **+ Add Channel**
2. Choose your notification method:

   **Email:**
   - Enter one or more email addresses (comma-separated)
   - Recommended: team distribution list (e.g., `dev-team@your-org.com`)

   **Slack Webhook:**
   - Paste the Slack Incoming Webhook URL
   - To create one: Slack → Channel Settings → Integrations → Add an App → Incoming Webhooks
   - Recommended: create a dedicated `#langsmith-alerts` channel

   **Webhook (generic):**
   - URL: your endpoint that accepts POST requests with JSON payloads
   - The payload includes: alert name, metric value, threshold, timestamp, and a link to the relevant LangSmith runs

3. Assign notification channels to each alert rule:
   - Go back to **Alert Rules**
   - Click the alert name to edit it
   - Under **Notifications**, select the channels to notify
   - Click **Save**

---

## Recommended Thresholds for Luật Giáo Dục System

| Alert Rule            | Metric      | Threshold     | Time Window | Severity |
|-----------------------|-------------|---------------|-------------|----------|
| High Error Rate       | Error Rate  | > 10%         | 5 minutes   | Critical |
| High Latency (p95)    | p95 Latency | > 30 seconds  | 5 minutes   | Warning  |
| Token Usage Spike     | Avg Tokens  | > 50,000      | 10 minutes  | Warning  |
| Low Traffic           | Run Count   | < 1 per 5 min | 15 minutes  | Info     |

### Rationale

- **Error rate > 10%**: A single transient error is expected (network blips, rate limits). Sustained error rates above 10% indicate a systemic issue (expired API key, DB down, embedding model unavailable).
- **Latency p95 > 30s**: The GraphRAG pipeline involves multiple steps (FAQ check → vector search → graph traversal → reranking → LLM generation). Normal p95 should be under 15s. Spikes above 30s suggest a degraded dependency.
- **Token spike > 50K**: Normal queries consume 2K–8K tokens. Values above 50K typically indicate the agent is stuck in a tool-call retry loop.
- **Low traffic**: During business hours, the agent should receive regular queries. A drop to near-zero for 15+ minutes suggests the API server is unreachable.

---

## Important Notes

- **Alerts are configured via the LangSmith web UI**, not through the SDK. The Python SDK (`langsmith.Client`) is used for sending traces and querying run data, but alert rule management is a dashboard-only feature.
- Alert rules are **project-scoped**. Each LangSmith project (e.g., `luat-giao-duc-agent`) has its own independent alert configuration.
- The **Developer plan** has a 14-day retention window and does **not** include alerting. Upgrade to **Plus** or **Enterprise** for production alerting.
- Alert evaluation runs **every 5 minutes** by default. You cannot configure shorter intervals.
- When an alert fires, the notification includes a **direct link** to the filtered LangSmith runs that triggered it, enabling immediate investigation.

---

## Investigating an Alert

When an alert fires:

1. Click the link in the notification to open the filtered runs view
2. Look for patterns:
   - **Same error type repeated**: Likely a dependency failure (check DashScope/OpenAI status, Qdrant connectivity)
   - **Error on specific tool**: Indicates a problem with that tool's implementation (e.g., `search_legal_knowledge` failing due to empty vector index)
   - **Errors at specific times**: May correlate with deployment windows or batch jobs
3. Use the **Trace Waterfall** view to identify which step in the pipeline failed
4. Check the `error_type` and `error_message` metadata fields (set by T01 error annotation) for precise diagnostics

---

## Links

- [LangSmith Monitoring Documentation](https://docs.smith.langchain.com/monitoring)
- [LangSmith Alert Rules Guide](https://docs.smith.langchain.com/monitoring/alerts)
- [LangSmith Pricing Plans](https://www.langchain.com/pricing-langsmith)
- [LangSmith Python SDK Reference](https://docs.smith.langchain.com/reference/sdk)
