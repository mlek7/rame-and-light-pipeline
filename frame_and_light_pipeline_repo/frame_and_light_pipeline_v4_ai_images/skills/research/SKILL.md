---
name: research
description: Researches creative photography storytelling topics, ranks them by originality, search demand, and visual metaphor potential, and enforces strict deduplication against stored topics.
---

# Research Skill

## Objective
Discover fresh, non-tutorial, emotion-and-metaphor-driven photography explainer topics for hobbyists and beginners (ages 18–35) and persist top-ranked candidates with dated source URLs.

## Workflow
1. Load `config/ranking_weights` and all existing topic slugs + token sets from the state store.
2. Gather candidate photography questions, myths, optical phenomena, and seasonal light hooks:
   - Production: Gemini (`gemini-2.5-flash`) with Google Search Grounding (`google_search` tool) returning grounded candidates and dated `source_urls`.
   - Zero-cost / Offline Dry-Run: Curated editorial topic bank with verified photography reference URLs and live fetch timestamps.
3. Score each candidate using weighted criteria:
   - `originality` (0–10) × `originality_w`
   - `search_demand` (0–10) × `search_demand_w`
   - `visual_metaphor` (0–10) × `visual_metaphor_w`
   - Template & hook multipliers learned from weekly Analytics feedback.
4. Enforce strict deduplication:
   - Reject exact canonical slug match (`sha256(normalized_slug)`).
   - Reject semantic near-duplicates whose normalized keyword Jaccard similarity >= `0.65` against any previously saved topic.
5. Persist top `N` unique topics (`status="NEW"`) with dated `source_urls[]`.
