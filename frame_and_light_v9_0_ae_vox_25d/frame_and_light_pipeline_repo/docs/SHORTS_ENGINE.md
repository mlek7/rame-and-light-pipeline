# Engine B — Independent Vertical Shorts System (`SHORT_FORM`)

## Strict Independence Guarantee
Engine B has its own research queue (`data/topics.json`), job store (`data/videos.json`), scripting agent (`src/pipeline/agents/script.py`), vertical darkroom renderer (`src/pipeline/render/`), QA verifier (`src/pipeline/agents/qa.py`), and multi-platform publisher (`src/pipeline/agents/publishing.py`).
- **Topic Isolation:** `ResearchAgent` inspects `longform_topics.json` solely to **block** overlapping candidates (`Jaccard > 0.55` or matching slug).
- **Asset Isolation:** `AssetRegistry` checks SHA-256 hashes across pipelines and blocks any reused Long-Form image (`CROSS_PIPELINE_BLOCKED`).
- **QA Enforcement:** `QAAgent._check_short_independence()` rejects any Short with cross-pipeline collisions or `lf_` ID contamination.
