# Contributing to DriftGuard

We welcome contributions from developers, data scientists, domain experts, and anyone passionate about industrial AI. Whether you're fixing a bug, adding a feature, or improving documentation — every contribution matters.

## 🎯 Areas We Need Help

| Area | Skills Needed | Priority |
|------|--------------|----------|
| 🧠 New ML models (LSTM, Transformer-based detection) | Python, PyTorch/TensorFlow | High |
| 🌐 Cloud deployment (AWS, GCP, Azure) | DevOps, Terraform, K8s | High |
| 📊 Additional visualizations | Streamlit, Plotly, D3.js | Medium |
| 🔌 Integrations (Kafka, MQTT, OPC-UA) | Streaming, IoT protocols | High |
| 🤖 LLM-powered diagnostics | LangChain, OpenAI API | High |
| 📖 Documentation improvements | Technical writing | Low barrier |
| 🧪 More test coverage | pytest, testing | Low barrier |
| 🔔 Alert notifications (Slack, Teams, email) | APIs, webhooks | Medium |
| 📈 Model drift detection | Statistics, MLOps | Medium |
| 🏭 Multi-well fleet correlation | Time-series, statistics | High |

## 🚀 Quick Start for Contributors

```bash
# Fork and clone
git clone https://github.com/YOUR_USERNAME/driftguard.git
cd driftguard

# Set up environment
python -m venv .venv && source .venv/bin/activate
pip install -e .
pip install streamlit plotly pytest

# Run tests
pytest tests/ -v

# Run the dashboard locally
streamlit run dashboard/app.py

# Run with Docker
cp .env.example .env
docker compose up
```

## 📋 How to Contribute

### Bug Reports
1. Check existing [issues](https://github.com/DMN-SOLUTIONS/driftguard/issues) first
2. Create a new issue with:
   - Steps to reproduce
   - Expected vs actual behavior
   - Environment details (OS, Python version, Docker version)

### Feature Requests
1. Open an issue with the `enhancement` label
2. Describe the use case and expected behavior
3. If possible, propose an implementation approach

### Pull Requests
1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature-name`
3. Make your changes with clear, descriptive commits
4. Add/update tests for new functionality
5. Ensure all tests pass: `pytest tests/ -v`
6. Submit a PR with:
   - Summary of changes
   - Link to related issue
   - Screenshots (for UI changes)

## 🏗️ Architecture Overview

```
driftguard/
├── driftguard/
│   ├── agents/           ← Add new agents here
│   │   ├── sentinel/     ← Anomaly detection
│   │   ├── diagnostician/← Root cause analysis
│   │   ├── prescriptor/  ← Action recommendations
│   │   └── compliance/   ← Regulatory monitoring
│   ├── orchestrator/     ← Agent coordination logic
│   ├── shared/           ← Shared schemas, config, utilities
│   └── api/              ← FastAPI endpoints
├── dashboard/            ← Streamlit UI (pure API client)
└── tests/                ← pytest test suite
```

### Adding a New Agent

1. Create a new directory: `driftguard/agents/your_agent/`
2. Implement the agent class with `__init__()` and a main method
3. Add Pydantic schemas for input/output in `shared/schemas/`
4. Register it in the orchestrator pipeline
5. Add tests in `tests/`
6. Document in the README

## 📐 Code Style

- Python 3.11+ with type hints
- Pydantic for data validation
- structlog for logging
- Docstrings on all public functions
- Keep functions focused and under 50 lines where possible

## 🤝 Code of Conduct

- Be respectful and inclusive
- Provide constructive feedback
- Help newcomers get started
- Credit others' contributions

## 💬 Getting Help

- Open a [Discussion](https://github.com/DMN-SOLUTIONS/driftguard/discussions) for questions
- Tag `@DMN-SOLUTIONS` in issues for guidance
- Check existing issues and PRs for context

---

Thank you for helping make industrial AI more accessible and actionable! 🛡️
