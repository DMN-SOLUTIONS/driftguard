<p align="center">
  <img src="assets/banner.svg" alt="DriftGuard Banner" width="100%"/>
</p>

<p align="center">
  <strong>Multi-agent AI system that detects, diagnoses, and remediates anomalies in oil & gas well operations.</strong>
</p>

<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/Quick_Start-blue?style=for-the-badge&logo=rocket" alt="Quick Start"/></a>
  <a href="#docker"><img src="https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker"/></a>
  <a href="#live-demo"><img src="https://img.shields.io/badge/Live_Dashboard-Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Dashboard"/></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-3776AB?logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License"/>
  <img src="https://img.shields.io/badge/tests-11%20passed-10B981" alt="Tests"/>
  <img src="https://img.shields.io/badge/agents-4%20active-0EA5E9" alt="Agents"/>
  <img src="https://img.shields.io/badge/coverage-Sentinel%20%7C%20Diagnostician%20%7C%20Prescriptor%20%7C%20Compliance-F59E0B" alt="Coverage"/>
  <br/>
  <img src="https://img.shields.io/github/last-commit/DMN-SOLUTIONS/driftguard" alt="Last Commit"/>
  <img src="https://img.shields.io/github/issues/DMN-SOLUTIONS/driftguard" alt="Issues"/>
  <img src="https://img.shields.io/github/contributors/DMN-SOLUTIONS/driftguard" alt="Contributors"/>
  <img src="https://img.shields.io/github/stars/DMN-SOLUTIONS/driftguard?style=social" alt="Stars"/>
</p>

---

## 🎯 Why DriftGuard?

For opt-in, read-only MQTT and OPC UA sensor ingestion, see the
[industrial ingestion guide](docs/industrial-ingestion.md).

Oil and gas operations generate **thousands of sensor alerts daily**. In 2026, the industry faces three compounding challenges:

| Challenge | Impact | DriftGuard Solution |
|-----------|--------|-------------------|
| **False Alarm Fatigue** | 85% of alerts are noise — operators ignore critical warnings | Sentinel Agent triages with confidence scoring, suppresses noise |
| **Methane Compliance** | EPA/OGMP 2.0 demands continuous monitoring with audit trails | Compliance Agent tracks emissions + generates regulatory reports |
| **Pilot-to-Production Gap** | 95% of AI pilots deliver no P&L impact (MIT, 2025) | Agentic system that acts autonomously, not just predicts |

> *"The question is no longer whether you can detect anomalies — it's what happens in the 30 seconds after detection."*

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      ORCHESTRATOR                                │
│            Hierarchical Agent Coordination Layer                 │
└──────┬──────────────┬──────────────┬──────────────┬─────────────┘
       │              │              │              │
┌──────▼──────┐ ┌────▼───────┐ ┌────▼───────┐ ┌───▼──────────┐
│ 🔍 SENTINEL │ │ 🩺 DIAGNOST│ │ 💊 PRESC-  │ │ 📋 COMPLIANCE│
│             │ │   -ICIAN   │ │   RIPTOR   │ │              │
│ Isolation   │ │ Z-score    │ │ Action     │ │ Methane      │
│ Forest +    │ │ analysis + │ │ catalog +  │ │ emissions +  │
│ Severity    │ │ Domain     │ │ Risk-based │ │ Regulatory   │
│ Triage      │ │ knowledge  │ │ escalation │ │ thresholds   │
└─────────────┘ └────────────┘ └────────────┘ └──────────────┘
       │              │              │              │
┌──────▼──────────────▼──────────────▼──────────────▼─────────────┐
│               SHARED INFRASTRUCTURE                              │
│     Pydantic Schemas • Structured Logging • Configuration       │
├─────────────────────────────────────────────────────────────────┤
│                     FastAPI Gateway                              │
│          REST API (port 8000) • Swagger Docs                    │
├─────────────────────────────────────────────────────────────────┤
│                   Streamlit Dashboard                            │
│     File Upload • Pipeline Viz • Process Logs (port 8501)       │
└─────────────────────────────────────────────────────────────────┘
```

---

## ⚡ Quick Start

### See It In Action

<p align="center">
  <video src="https://github.com/DMN-SOLUTIONS/driftguard/raw/main/assets/demo.mp4" width="100%" controls autoplay muted loop>
    Your browser does not support the video tag. <a href="assets/demo.mp4">Download the demo video</a>.
  </video>
</p>

<p align="center"><em>DriftGuard pipeline: upload data → auto-detect → diagnose → prescribe → comply</em></p>

### Docker (Recommended)

```bash
git clone https://github.com/YOUR_USERNAME/driftguard.git
cd driftguard
cp .env.example .env
docker compose up
```

Open **http://localhost:8501** — upload a CSV and click Run Pipeline.

### Local Development

```bash
git clone https://github.com/YOUR_USERNAME/driftguard.git
cd driftguard
python -m venv .venv && source .venv/bin/activate
pip install -e .
pip install streamlit plotly

# Run dashboard
streamlit run dashboard/app.py

# Or run API only
python -m driftguard.main

# Run tests
pytest tests/ -v
```

---

## 🖥️ Dashboard

<table>
<tr>
<td width="50%">

### Pipeline Tab
- Upload CSV or select sample data
- Auto-splits: 70% training / 30% analysis
- Real-time progress tracking
- Agent result cards with metrics

</td>
<td width="50%">

### Process Log Tab
- Timestamped execution log
- Color-coded levels (INFO / WARNING / ERROR)
- Downloadable as text file
- Per-agent activity tracking

</td>
</tr>
</table>

### Sensor Data Tab
- Interactive time-series charts for all 8 sensors
- Statistical summary table (mean, std, min, max)
- Raw data preview

### UI Features
- 🌙 **Dark / Light Mode** toggle in sidebar
- 📡 **Activity Monitor** — real-time log of pipeline actions in the sidebar
- 🔗 **DMN Solutions branding** — clickable logo links to [dmnsolutions.com.au](https://www.dmnsolutions.com.au/services)
- ⚠️ **Error reporting** — full tracebacks shown on failure with downloadable logs

---

## 🤖 Agents

### 🔍 Sentinel Agent
**Role:** First line of defense — detects anomalies and triages by severity.

- **Model:** Isolation Forest (200 estimators, 5% contamination)
- **Triage levels:** NOISE → WATCH → ACT → CRITICAL
- **Key metric:** Reduces false positives by ~80% through confidence-gated escalation

### 🩺 Diagnostician Agent
**Role:** Root cause analysis on escalated anomalies.

- **Method:** Z-score analysis against baseline + domain knowledge correlation
- **Knowledge base:** 8 event type signatures from 3W dataset (BSW increase, DHSV closure, slugging, etc.)
- **Output:** Probable cause, confidence score, contributing sensors, urgency level

### 💊 Prescriptor Agent
**Role:** Translates diagnoses into actionable remediation steps.

- **Action catalog:** 6+ predefined actions (choke adjustment, gas-lift tuning, inspection scheduling, emergency shutdown)
- **Risk assessment:** LOW / MEDIUM / HIGH with human approval gates
- **Escalation:** Automatic for critical events or high-risk actions

### 📋 Compliance Agent
**Role:** Regulatory emissions monitoring and audit reporting.

- **Metrics:** Methane emissions (daily/hourly kg), intensity percentage
- **Frameworks:** EPA NSPS OOOOa/b/c, OGMP 2.0, EU Methane Regulation
- **Output:** Compliance alerts, violation detection, audit-ready reports

---

## 📊 Data

Built for the [**Petrobras 3W Dataset**](https://github.com/petrobras/3W) — a curated collection of real and simulated offshore oil well events.

| Property | Value |
|----------|-------|
| **Sensors** | P-PDG, P-TPT, T-TPT, P-MON-CKP, T-JUS-CKP, P-JUS-CKGL, T-JUS-CKGL, QGL |
| **Event Types** | 9 (Normal + 8 fault types) |
| **Real wells** | 17 production wells |
| **Time resolution** | 1 second |
| **License** | CC BY 4.0 |

---

## 🐳 Docker

```yaml
# docker-compose.yml provides two services:
services:
  dashboard:   # Streamlit UI on port 8501
  api:         # FastAPI backend on port 8000
```

```bash
# Start both services
docker compose up -d

# View logs
docker compose logs -f

# Stop
docker compose down
```

**Image details:**
- Base: `python:3.11-slim` (multi-stage build)
- Security: Non-root user, tini init system
- Size: ~450MB compressed

---

## 🧪 Testing

```bash
# Run all tests (11 tests covering full pipeline)
pytest tests/ -v

# Run E2E demo against real 3W data
python run_demo.py
```

**Test coverage:**
- ✅ Full pipeline integration (async)
- ✅ Sentinel anomaly detection
- ✅ Sentinel false positive rate
- ✅ Diagnostician diagnosis quality
- ✅ Diagnostician baseline validation
- ✅ Orchestrator training
- ✅ Orchestrator error handling
- ✅ Pipeline state management

---

## 📁 Project Structure

```
driftguard/
├── driftguard/
│   ├── agents/
│   │   ├── sentinel/        # Anomaly detection + severity triage
│   │   ├── diagnostician/   # Root cause analysis + domain knowledge
│   │   ├── prescriptor/     # Action recommendations + escalation
│   │   └── compliance/      # Emissions monitoring + regulatory
│   ├── orchestrator/        # Pipeline state machine + coordination
│   ├── shared/
│   │   ├── schemas/         # Pydantic event models
│   │   ├── config.py        # Environment configuration
│   │   ├── data_loader.py   # 3W dataset loading + feature engineering
│   │   └── logging.py       # Structured logging (structlog)
│   ├── api/                 # FastAPI REST gateway
│   └── main.py              # Uvicorn entry point
├── dashboard/
│   ├── app.py               # Streamlit main application
│   ├── components.py        # Reusable UI components
│   └── logger.py            # Process execution logger
├── tests/                   # pytest suite
├── assets/                  # Banner and images
├── scripts/                 # Docker entrypoint
├── Dockerfile               # Multi-stage container build
├── docker-compose.yml       # Service orchestration
├── pyproject.toml           # Project metadata + dependencies
├── requirements.txt         # Pinned production dependencies
├── run_demo.py              # E2E demo script
└── .env.example             # Environment template
```

---

## 🛠️ Tech Stack

| Component | Technology | Version |
|-----------|-----------|---------|
| API | FastAPI | 0.115.0 |
| ML | scikit-learn (Isolation Forest) | 1.5.1 |
| Data | pandas + NumPy | 2.2.2 / 1.26.4 |
| Validation | Pydantic | 2.8.2 |
| Dashboard | Streamlit + Plotly | 1.37+ |
| Logging | structlog | 24.4.0 |
| Container | Docker + Compose | multi-stage |
| Testing | pytest + pytest-asyncio | 8.3.2 |

---

## 🗺️ Roadmap

- [ ] LLM-powered Diagnostician (natural language root cause explanations)
- [ ] WebSocket real-time streaming for live sensor feeds
- [ ] Model drift detection (monitor Sentinel's own performance)
- [ ] Multi-well orchestration (fleet-level anomaly correlation)
- [ ] Grafana/Prometheus metrics export
- [ ] Kubernetes deployment manifests

---

## 🤝 Contributing

We welcome contributions! Whether you're adding new ML models, cloud deployments, integrations, or documentation — check our [Contributing Guide](CONTRIBUTING.md) to get started.

**Looking for a place to start?** Browse issues labeled [`good first issue`](https://github.com/DMN-SOLUTIONS/driftguard/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) or [`help wanted`](https://github.com/DMN-SOLUTIONS/driftguard/issues?q=is%3Aissue+is%3Aopen+label%3A%22help+wanted%22).

---

## 🙏 Acknowledgments

This project builds upon the foundational work of **Suleman Mohammed** and his [Industrial Time-Series Anomaly Detection for Oil Wells](https://github.com/g-hi/industrial-time-series-anomaly-detection-3w) project, which demonstrated how machine learning can support predictive monitoring using the Petrobras 3W dataset with supervised classification, feature engineering, and dashboard-based monitoring.

DriftGuard extends this concept into a fully **agentic architecture** — moving beyond detection into autonomous diagnosis, prescription, and compliance monitoring. While the original project answers *"Is this reading abnormal?"*, DriftGuard answers *"Why is it abnormal, what should we do about it, and are we still compliant?"*

---

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.

---

<p align="center">
  <img src="https://img.shields.io/badge/Built_with-Purpose-0EA5E9?style=flat-square" alt="Built with Purpose"/>
  <br/>
  <em>Because every suppressed false alarm is an operator who stays focused on what matters.</em>
</p>
