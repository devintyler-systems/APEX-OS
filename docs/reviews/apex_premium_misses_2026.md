# APEX 2026 premium-position misses: mechanism review

Session 127, written before the v2.4 full batch so any prompt change lands in the one paid run.
Evidence is pre-R1 only (`v_draft_audit_2026` / `apex_predraft_2026` / `consensus_predraft_2026`).
v2.4 rows are post-draft and are cited only to show what the next run will see, never as grading evidence.

## Verdicts

| Player | Pick | Pre-R1 APEX (raw → composite) | PVC applied | Consensus | Mechanism verdict | Fix status |
|---|---|---|---|---|---|---|
| Ty Simpson, QB | 13 | QB-4 Game Manager Elevated, 71.4 → 44.8 DAY3 (APEX #177) | 0.628 | #29 | **PVC effect + genuine disagreement.** The QB-4 archetype weight (0.628) discounted a "limited ceiling" judgment the traits already scored. The archetype itself (analyst-forced, S75) is a defensible mechanism call: FM-6 Role Mismatch / FM-3 Processing Wall. Teams paid top-15 for it; the override said no landing spot justified that. | Discount removed (PVC ceiling; v2.4 uses position PVC only). Keep the forced QB-4: grade on career outcome. |
| Colton Hood, CB | 37 | CB-3 Press Man Corner, 80.3 → 54.6 DAY3 (#109) | 0.68 | #32 | **PVC effect only.** Archetype, traits (Tier A) and analyst capital (R1 16–25) were close to the market. The CB-3 archetype weight of 0.68 alone dropped him ~70 ranks. | Fixed: CB-3 weight 1.0 (d2b01b2), ceiling, v2.4. Live 78.3 DAY1. No change. |
| Brandon Cisse, CB | 52 | CB-3 Press Man Corner, 74.2 → 50.5 DAY3 (#140) | 0.68 | #34 | **PVC effect + open thesis.** Same 0.68 discount. Analyst capital (R1 25–32 / Top R2) was right on the market. The FM-1 Athleticism Mirage / Conley warning (Q3 production decline vs elite WRs, Q4 reactive processing) is a real bust thesis, not a scoring error. | Fixed as Hood. Live 73.4 DAY1. Keep FM-1; grade on outcome. |
| Zion Young, EDGE | 45 | EDGE-5 Hybrid Tweener Rusher, 56.4 → 36.8 UDFA-P (#211), Tier C | 0.653 | #148 (43 at R2) | **Archetype misassignment from bad identity + missing data.** The narrative evaluated a 6'2" 245 lb body; he measures 6'5 6/8", 262 lb, 33.5" arm. "Tweener" is a size call on the wrong size (CLAUDE.md: archetypes by mechanism, never size). His ghost LB record (pid 10) was hard-coded to ILB in `TOP50_POSITION_OVERRIDES` (v2.2: ILB-3 Run-First Enforcer), and the ghost split also undercounted his consensus (#148 pre-R1). | Identity merged; live v2.3 rescored EDGE-3 Power-Counter 67.2 DAY2. This PR gives his v2.4 prompt his measured 40 (4.75) and 10-yd (1.72). No forced archetype. |

**Common cause.** Three of four misses were not scouting errors: the archetype-weight PVC layer multiplied raw scores by 0.63–0.68 on premium positions, which the PVC ceiling and v2.4's position-only PVC already remove. Only Young was a true evaluation miss, and it traces to the identity split and missing measurables, both since fixed.

**What still counts against APEX.** Simpson (QB-4 at #13) and Cisse (FM-1) remain live disagreements with the market. They are graded on career outcomes, not draft slot.

## Eli Heidenreich (Navy, R7 #230, PIT) — position fix

- Ranking sources: RB (bnbfootball, cbssports, pfsn, drafttek), FB (pff), WR (nfldraftbuzz). Drafted as an RB/WR.
- `prospects.position_raw = WR` sent both v2.3 and v2.4 to the WR library (v2.3: WR-1 Route Technician 67.8).
- The pre-R1 ILB-2 Coverage Eraser (74.0, APEX_HIGH +221) was scored on ghost LB record 213, not on his play.
  It is a data artifact in the frozen baseline and inflates APEX's miss count; the baseline stays write-once.
- **Fix (this PR):** `TOP50_POSITION_OVERRIDES[4032] = "RB"` plus an `ARCHETYPE_OVERRIDES` direction (not forced):
  evaluate both run and receiving roles, test RB-4 Chess Piece first, assign by mechanism. No capital override.
  PVC moves from WR 0.90 to RB 0.70, which is the intended structural value of the role.

## Measurables guard finding (affects 61 batch prompts)

The v2.4 guard dropped every bigboard_2026 timed field on the premise that its columns are shifted. The shift is
per row: 43 of 611 bigboard rows have an implausible forty. On the other rows, bigboard matches jfosterfilm on forty
170/173, 10-yd 168/168, broad 85/85, vertical 90/100, but on shuttle only 87/137 and 3-cone 79/128.

**Fix (this PR):** an unshifted bigboard row (plausible forty) fills forty, 10-yd, vertical and broad when jfosterfilm
has no value; a shifted row contributes nothing timed; shuttle and 3-cone never come from bigboard. 61 scored
players gain timed data in their prompt (Young among them). Simpson's shifted row stays blocked.

## Follow-ups (not in this PR)

- Grader: flag picks whose pre-R1 baseline row came from a different-position ghost record (Heidenreich) and report
  metrics with and without them.
- `TOP50_POSITION_OVERRIDES` still holds entries for inactive ghost PIDs (4, 5, 10, 12). Harmless today; remove when
  next touching the dict.
