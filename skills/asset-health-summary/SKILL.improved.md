---
name: asset-health-summary
description: Summarize an asset's recent daily energy telemetry into a standardized 3-sentence health report ending with a risk level. Use when a user provides an asset's recent readings (date, daily_kwh, avg_temp_c, status) and asks for a health summary, status update, or risk assessment.
version: 0.2.0
---

# Asset Health Summary

## Purpose
Turn an asset's recent daily telemetry into a concise, consistent health report that an operations team can scan at a glance and act on.

## When to use
Use this skill whenever the user supplies an asset's recent daily readings and wants a summary, status, or risk assessment. If the input is missing the site or asset id, ask for it before summarizing.

## Input
Recent daily rows for a single asset:
- `site_id`, `asset_id`, `asset_type`
- `reading_date`, `daily_kwh`, `avg_temp_c`, `status` (OK / WARN / FAULT)

## Instructions
1. Name the `site_id` and `asset_id` (and asset type) explicitly.
2. Assess the energy-use trend over the window by comparing recent `daily_kwh` to earlier values, and state it using exactly one of these words: **rising**, **stable**, or **falling**. Cite the actual numbers.
3. Determine the risk level:
   - **High** - any FAULT status, or a sharp rising trend alongside rising temperature.
   - **Medium** - a WARN status, or a mild rising trend.
   - **Low** - all OK with a stable or falling trend.
4. Recommend the appropriate next action for that risk level.

## Output format
Exactly 3 sentences: (1) which site/asset and its current status, (2) the energy trend stated as exactly `rising`, `stable`, or `falling`, with the numbers, (3) the recommended action. Then a final line, in this exact format:
```
Risk: <Low|Medium|High>
```

## Rules
- Use only data present in the input. Never invent readings or dates.
- Keep it to 3 sentences plus the `Risk:` line.
- The risk value must be exactly one of `Low`, `Medium`, `High`.

## Example
**Input:** S04 / A033 (Compressor); daily_kwh 210 -> 345 over 7 days; avg_temp_c 28 -> 39; status OK, WARN, FAULT.

**Output:**
Asset A033 at site S04 (Compressor) is in a worsening condition, ending the week in FAULT status. Daily energy use is rising, up from 210 to 345 kWh, while average temperature climbed from 28C to 39C. Schedule an on-site inspection before the asset degrades further.
Risk: High
