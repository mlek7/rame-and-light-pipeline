# QA Verification Skill (V8 Dual-Engine)
Run automated hard QA gates before any video enters the publishing queue:
- Technical media specs, LUFS/true-peak, audio clipping & silence detection.
- Shorts: 9:16 safe-zone bboxes, hook quality, visual pacing, strict `short_independence`.
- Long-Form: 4–6 chapter continuity, visual pacing, `< 2MB` auto-selected thumbnail, archival vs. AI disclosure.
- Monetization compliance (`MonetizationRiskReport` must not be `HIGH`).
