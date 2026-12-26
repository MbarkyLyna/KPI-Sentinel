# KPI Sentinel

A BI copilot that flags unusual days in a retailer's KPIs, forecasts the next two weeks and shows what moved.

Built on [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii): real transactions from a UK online retailer, 2009 to 2011 (CC BY 4.0).

## What it does
- **Detects** anomalies in net revenue, orders and customers: days outside a conformal 90% range built only from earlier forecast errors. UK holidays are labelled.
- **Forecasts** 14 days, choosing per KPI between SeasonalNaive, AutoETS, AutoTheta, Chronos-2 and Chronos-3-tiny.
- **Explains** each anomaly with an exact revenue split by product and country, plus XGBoost + SHAP behaviour factors.
- **Summarises** it with a local LLM; a summary quoting any number absent from the facts is rejected.
- **Keeps a human in the loop**: every flag can be confirmed, marked expected or dismissed, with a note.

## Engineering decisions
- **Honest model selection.** The model is picked on earlier rolling windows and scored on later, untouched ones.
- **No leakage.** Every expected value and explanation model uses data from before the day in question.
- **Accounting before modelling.** Segment contributions add up to the observed change, and tests enforce it.

## Stack
Django REST, SQLAlchemy, SQLite, StatsForecast, Chronos, XGBoost, SHAP, React, TypeScript, ECharts, Ollama, GitLab CI.

## Run it (Windows cmd, Python 3.12, Node 22)
```bat
cd /d D:\kpi-sentinel\backend
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m sentinel.pipeline
python -m django runserver --settings=config.settings --pythonpath=.
```
In a second terminal:
```bat
cd /d D:\kpi-sentinel\frontend
npm install
npm run dev
```
Open http://localhost:5173. The first run downloads the data and model weights; the pipeline is slow on CPU.
Optional summaries: `ollama pull granite4:3b` (without it, a factual template is shown).

## Scope
The data is historical and has no anomaly labels, so forecasts are measured by backtesting and flags are reviewed by people. No detection accuracy is claimed. SHAP factors are associations, not causes. The server setup is for local use.
