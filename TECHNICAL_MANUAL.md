# LetMeIN V3 — Technical Manual

> **Project Title:** LetMeIN — Predictive Society Parking Management System  
> **Version:** V3 Production  
> **Architecture:** Flask Backend + PostgreSQL + KNN/Logistic Regression ML + Vanilla JS Frontend  

---

## Table of Contents

1. [System Architecture Overview](#1-system-architecture-overview)
2. [Database Design: Third Normal Form (3NF)](#2-database-design-third-normal-form-3nf)
3. [Machine Learning: KNN vs Logistic Regression](#3-machine-learning-knn-vs-logistic-regression)
4. [PostgreSQL Trigger: Society Safety Mechanism](#4-postgresql-trigger-society-safety-mechanism)
5. [API Route Reference](#5-api-route-reference)
6. [Frontend Architecture](#6-frontend-architecture)
7. [Setup & Deployment Guide](#7-setup--deployment-guide)

---

## 1. System Architecture Overview

```
┌─────────────┐     HTTP/JSON      ┌─────────────────┐     SQL      ┌──────────────┐
│  Frontend    │ ◄──────────────► │  Flask Backend   │ ◄─────────► │  PostgreSQL   │
│  (HTML/JS)   │                   │  (Python 3.x)    │              │  (letmein_dev)│
│  Chart.js    │                   │  6 API Routes    │              │  4 Tables     │
│  Tailwind    │                   │  ML Models (.pkl)│              │  1 Trigger    │
└─────────────┘                   └─────────────────┘              │  1 Procedure  │
                                                                    └──────────────┘
```

### Data Flow
1. `init_db.py` reads the CSV dataset, cleans it, and populates PostgreSQL.
2. The **trigger** automatically flags violations during data insertion.
3. `train.py` trains KNN and Logistic Regression models, exporting `.pkl` files and `metrics.json`.
4. The Flask backend serves live data, predictions, forecasts, and gate access via REST APIs.
5. The frontend polls these APIs using `async/await` patterns with `try-catch` error handling.

---

## 2. Database Design: Third Normal Form (3NF)

### Why 3NF?
Third Normal Form eliminates transitive dependencies, ensuring:
- **No data redundancy** — each fact is stored once.
- **Referential integrity** — foreign keys enforce valid relationships.
- **Efficient updates** — modifying a tower name only touches `Parking_Lots`.

### Schema Diagram

```
Parking_Lots (1) ──────< (N) Occupancy_History
     │
     └──────────────────< (N) Violations

Users (independent — queried for Gate Access)
```

### Table Definitions

| Table | Purpose | Key Columns |
|-------|---------|-------------|
| `Parking_Lots` | Society Tower registry | `LotID (PK)`, `BlockName`, `ZoneType` |
| `Users` | Gate access registry | `UserID (PK)`, `Username`, `Email`, `LicensePlate (UNIQUE)` |
| `Occupancy_History` | Temporal congestion records | `RecordID (PK)`, `LotID (FK)`, `OccupancyRate`, `IsCongested`, `VehicleType` |
| `Violations` | Auto-flagged illegal overstays | `id (PK)`, `spot_id (FK → LotID)`, `type`, `severity`, `timestamp` |

### 3NF Proof
- **1NF**: All columns hold atomic values. No repeating groups.
- **2NF**: All non-key attributes depend on the full primary key (no partial dependencies).
- **3NF**: No transitive dependencies — `ZoneType` depends on `LotID` (not on any other non-key column).

---

## 3. Machine Learning: KNN vs Logistic Regression

### Why Two Models?

| Aspect | KNN | Logistic Regression |
|--------|-----|---------------------|
| **Type** | Instance-based (lazy learner) | Parametric (eager learner) |
| **How it works** | Finds the K nearest historical data points and votes | Fits a sigmoid curve to estimate probability of congestion |
| **Strengths** | Adapts to local patterns; no assumptions about data distribution | Fast inference; provides probability scores via `predict_proba()` |
| **Weaknesses** | Slow on large datasets; sensitive to irrelevant features | Assumes linear decision boundary |
| **Use in LetMeIN** | History-based classification (pattern matching) | Probability-based forecasting (24-hour curve) |

### Binary Classification Target
```python
df['is_congested'] = (df['occupancy_rate_percent'] > 85).astype(int)
# 0 = Available, 1 = Congested
```

### Feature Engineering
```
Features: [hour_of_day, day_of_week, vehicle_type (one-hot encoded)]
Target:   is_congested (0 or 1)
```

### Uncertainty Flag
When KNN and Logistic Regression **disagree** on a prediction, the system returns:
```json
{ "uncertainty_flag": true }
```
This signals to the frontend that the models have conflicting assessments, prompting the user to exercise caution.

### Metrics (F1-Score & Precision)
Both metrics are calculated using `sklearn.metrics` with `average='weighted'` to handle class imbalance:
- **F1-Score**: Harmonic mean of precision and recall — balances false positives and false negatives.
- **Precision**: Proportion of positive identifications that were actually correct.

These are exported to `ml/models/metrics.json` and served via `/api/metrics`.

---

## 4. PostgreSQL Trigger: Society Safety Mechanism

### The Problem
Occupancy rates exceeding 100% represent **illegal over-capacity** — a fire safety and structural risk in residential societies.

### The Solution: Automatic Audit Trigger

```sql
CREATE OR REPLACE FUNCTION flag_illegal_overstay()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.OccupancyRate > 100 THEN
        INSERT INTO Violations (spot_id, type, severity, timestamp)
        VALUES (
            NEW.LotID,
            'Illegal Overstay',
            CASE
                WHEN NEW.OccupancyRate > 150 THEN 'CRITICAL'
                WHEN NEW.OccupancyRate > 120 THEN 'HIGH'
                ELSE 'MEDIUM'
            END,
            NOW()
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

### How It Works
1. **Event**: Every `INSERT` into `Occupancy_History` triggers the function.
2. **Condition**: If the new record's `OccupancyRate > 100`, a violation is recorded.
3. **Severity Classification**:
   - `> 150%` → `CRITICAL`
   - `> 120%` → `HIGH`  
   - `> 100%` → `MEDIUM`
4. **Audit Trail**: The `Violations` table maintains a complete forensic log with timestamps.

### Society Safety Impact
- Zero manual intervention required — violations are automatically detected and logged.
- The frontend UI displays **Neon Orange** pulsing bars for any tower exceeding capacity.
- Historical violation data can be queried for society management reviews.

---

## 5. API Route Reference

| Route | Method | Purpose | Parameters |
|-------|--------|---------|------------|
| `/live` | GET | Live tower occupancy from PostgreSQL | — |
| `/predict` | POST | Binary congestion classification | `hour`, `day_of_week`, `vehicle_type` |
| `/api/metrics` | GET | ML model F1-Score & Precision | — |
| `/api/gate_access` | POST | License plate verification | `license_plate` |
| `/api/forecast` | POST | 24-hour probability forecast | `day_of_week`, `vehicle_type` |
| `/api/peak_hours` | GET | Top 3 congested hours (stored procedure) | — |

---

## 6. Frontend Architecture

### Modular JavaScript Design
All frontend logic follows a **Modular Design Pattern** with separated functions:

| Module | Function | Responsibility |
|--------|----------|----------------|
| Live Grid | `fetchLiveStatus()` | Polls `/live`, renders tower cards |
| Classifiers | `executeClassifiers()` | Triggers `/predict`, handles uncertainty |
| Metrics | `fetchMetrics()` | Loads F1/Precision from `/api/metrics` |
| Gate Access | `handleGateAccess()` | Queries `/api/gate_access` for license plates |
| Forecast | `loadForecastChart()` | Renders Chart.js line graph from `/api/forecast` |
| Live Clock | `initLiveClock()` | Orchestrates 30-second auto-sync |

### Key UI Features
- **Neon Orange Bars**: CSS gradient animation (`neon-orange-bar`) for violation towers.
- **Uncertainty Flag**: Yellow pulsing alert when KNN and LogReg disagree.
- **Gate Simulator**: Green/Red flash response for license plate verification.
- **24-Hour Chart**: Chart.js line graph with color-coded data points (green < 40%, amber 40-70%, red > 70%).

---

## 7. Setup & Deployment Guide

### Prerequisites
- Python 3.10+
- PostgreSQL 14+
- Node.js (for Tailwind CDN — no installation needed)

### Step-by-Step

```bash
# 1. Create PostgreSQL database
psql -U postgres -c "CREATE DATABASE letmein_dev;"

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Run database migration (creates tables, trigger, seeds data)
python db/init_db.py

# 4. Train ML models (exports .pkl files + metrics.json)
python ml/train.py

# 5. Start the backend API server
python backend/app.py

# 6. Serve the frontend (in a separate terminal)
cd frontend && python -m http.server 8000

# 7. Open the dashboard
# Navigate to http://localhost:8000
```

### Test License Plates (Gate Access)
| Plate | Owner | Expected |
|-------|-------|----------|
| `MH12AB1234` | Arjun Sharma | ✅ GRANTED |
| `MH14CD5678` | Priya Patel | ✅ GRANTED |
| `KA01EF9012` | Rohan Verma | ✅ GRANTED |
| `XX00ZZ9999` | Not registered | 🚫 DENIED |

---

*Generated for LetMeIN V3 Production — Society Parking Management System*
