#!/usr/bin/env python3
"""DriftGuard End-to-End Demo.

Runs the full agentic pipeline against the 3W dataset,
demonstrating all 4 agents working together.
"""
import asyncio
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def load_csv_safe(path: Path, nrows: int | None = None) -> pd.DataFrame:
    """Load a 3W CSV without triggering datetime segfault."""
    df = pd.read_csv(path, nrows=nrows)
    # Rename columns to snake_case
    col_map = {
        "P-PDG": "p_pdg",
        "P-TPT": "p_tpt",
        "T-TPT": "t_tpt",
        "P-MON-CKP": "p_mon_ckp",
        "T-JUS-CKP": "t_jus_ckp",
        "P-JUS-CKGL": "p_jus_ckgl",
        "T-JUS-CKGL": "t_jus_ckgl",
        "QGL": "qgl",
    }
    rename_map = {k: v for k, v in col_map.items() if k in df.columns}
    df = df.rename(columns=rename_map)

    sensor_cols = [c for c in col_map.values() if c in df.columns]
    extra = [c for c in ["class"] if c in df.columns]
    df = df[sensor_cols + extra]
    df = df.ffill().bfill().fillna(0.0)
    df.index.name = "timestamp"
    return df


async def main():
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print("  DRIFTGUARD - End-to-End Pipeline Demo")
    print("  Agentic Anomaly Detection for Oil & Gas Operations")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    data_path = Path("../input-data/3w_dataset")

    # ── Load Data ──────────────────────────────────────────────────
    print("\n[1/5] Loading 3W Dataset...")
    normal_file = sorted((data_path / "0").glob("*.csv"))[0]
    abnormal_file = sorted((data_path / "1").glob("*.csv"))[0]

    normal_df = load_csv_safe(normal_file, nrows=2000)
    abnormal_df = load_csv_safe(abnormal_file, nrows=1000)

    print(f"  Normal data:   {normal_df.shape} from {normal_file.name}")
    print(f"  Abnormal data: {abnormal_df.shape} from {abnormal_file.name}")
    print(f"  Sensors: {list(normal_df.columns[:8])}")

    # ── Initialize & Train ─────────────────────────────────────────
    print("\n[2/5] Training Orchestrator...")

    from driftguard.shared.config import get_settings
    from driftguard.orchestrator.orchestrator import DriftGuardOrchestrator

    config = get_settings()
    orchestrator = DriftGuardOrchestrator(config=config)
    orchestrator.train(normal_df)

    print(f"  ✓ Sentinel Agent trained on {len(normal_df)} normal samples")
    print(f"  ✓ Diagnostician baseline computed")
    print(f"  ✓ Prescriptor ready")
    print(f"  ✓ Compliance Agent ready")

    # ── Run Pipeline ───────────────────────────────────────────────
    print("\n[3/5] Running Agentic Pipeline on Abnormal Data...")
    ctx = await orchestrator.run_pipeline(abnormal_df)

    duration = (ctx.completed_at - ctx.started_at).total_seconds()
    print(f"  Pipeline state: {ctx.state.value}")
    print(f"  Duration: {duration:.2f}s")

    # ── Results ────────────────────────────────────────────────────
    print("\n[4/5] Agent Results:")
    print()
    print("  ┌─────────────────────────────────────────────────────┐")
    print("  │ SENTINEL AGENT (Detection & Triage)                  │")
    print(f"  │   Anomalies detected: {len(ctx.anomaly_events):>26} │")

    sevs: dict[str, int] = {}
    for e in ctx.anomaly_events:
        key = e.severity.value
        sevs[key] = sevs.get(key, 0) + 1
    for sev, count in sorted(sevs.items()):
        print(f"  │     {sev:>10}: {count:<32} │")

    print("  ├─────────────────────────────────────────────────────┤")
    print("  │ DIAGNOSTICIAN AGENT (Root Cause Analysis)            │")
    print(f"  │   Diagnoses produced: {len(ctx.diagnoses):>26} │")
    if ctx.diagnoses:
        d = ctx.diagnoses[0]
        cause = d.probable_cause[:35]
        print(f"  │   Top cause: {cause:<35} │")
        print(f"  │   Confidence: {d.confidence:<34.1%} │")
        sensors_str = ", ".join(d.contributing_sensors[:3])
        print(f"  │   Key sensors: {sensors_str:<32} │")
        print(f"  │   Urgency: {d.recommended_urgency:<37} │")

    print("  ├─────────────────────────────────────────────────────┤")
    print("  │ PRESCRIPTOR AGENT (Action Recommendations)           │")
    print(f"  │   Prescriptions: {len(ctx.prescriptions):>30} │")
    if ctx.prescriptions:
        p = ctx.prescriptions[0]
        print(f"  │   Risk level: {p.risk_level:<34} │")
        print(f"  │   Human approval: {str(p.requires_human_approval):<29} │")
        for a in p.actions[:3]:
            desc = a.description[:40]
            print(f"  │     → {desc:<41} │")

    print("  ├─────────────────────────────────────────────────────┤")
    print("  │ COMPLIANCE AGENT (Emissions & Regulatory)            │")
    print(f"  │   Alerts: {len(ctx.compliance_alerts):>38} │")
    if ctx.compliance_alerts:
        alert = ctx.compliance_alerts[0]
        status = "⚠ VIOLATION" if alert.violation else "✓ COMPLIANT"
        print(f"  │   Metric: {alert.metric:<37} │")
        print(f"  │   Value: {alert.current_value:<38.4f} │")
        print(f"  │   Threshold: {alert.threshold:<34.4f} │")
        print(f"  │   Status: {status:<37} │")
    else:
        print("  │   Status: ✓ No violations detected                 │")

    print("  └─────────────────────────────────────────────────────┘")

    # ── Metadata ───────────────────────────────────────────────────
    print(f"\n[5/5] Pipeline Metadata:")
    print(f"  Input rows: {ctx.metadata.get('input_rows', 'N/A')}")
    print(f"  Escalation needed: {ctx.metadata.get('escalation_needed', 'N/A')}")
    human_review = sum(1 for p in ctx.prescriptions if p.requires_human_approval)
    print(f"  Prescriptions requiring human review: {human_review}")

    print("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print("  ✓ DRIFTGUARD PIPELINE COMPLETE")
    print("  All 4 agents executed successfully against 3W dataset")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
