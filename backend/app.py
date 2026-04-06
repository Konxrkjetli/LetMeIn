from flask import Flask, request, jsonify
from flask_cors import CORS
import joblib
import json
import numpy as np
import pandas as pd
import psycopg2
import psycopg2.extras
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
# Enable CORS for the frontend securely
CORS(app)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS_DIR = os.path.join(BASE_DIR, 'ml', 'models')

KNN_MODEL_PATH = os.path.join(MODELS_DIR, 'knn_model.pkl')
LR_MODEL_PATH = os.path.join(MODELS_DIR, 'lr_model.pkl')
FEATURE_COLUMNS_PATH = os.path.join(MODELS_DIR, 'feature_columns.pkl')
METRICS_PATH = os.path.join(MODELS_DIR, 'metrics.json')

DB_PASS = 'Cla200@727'
DB_NAME = 'letmein_dev'

# --- Module: Database Connection ---
def get_db_connection():
    """Returns a fresh PostgreSQL connection."""
    return psycopg2.connect(host='localhost', user='postgres', password=DB_PASS, dbname=DB_NAME)

# --- Module: Model Loader ---
def load_model(path):
    """Safely loads a pickled model from disk."""
    try:
        if os.path.exists(path):
            return joblib.load(path)
    except Exception as e:
        print(f"Model loading error for {path}: {e}")
    return None

# --- Module: Feature Preprocessor ---
def preprocess_input(data, feature_cols):
    """Converts raw input into a model-ready DataFrame with proper dummy encoding."""
    input_data = pd.DataFrame([{
        'hour_of_day': int(data['hour']),
        'day_of_week': int(data['day_of_week']),
        'vehicle_type': data['vehicle_type']
    }])
    X_input = pd.get_dummies(input_data, columns=['vehicle_type'])
    X_input = X_input.reindex(columns=feature_cols, fill_value=0)
    return X_input

# =============================================================
# Route: Live Society Tower Status
# =============================================================
@app.route('/live', methods=['GET'])
def live_status():
    """
    Hooks directly into PostgreSQL to grab the very latest row per Society Block,
    exposing dynamic occupancy, vehicles parked, and violation alerts.
    """
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""
            SELECT p.BlockName, o.OccupancyRate, o.VehicleType, o.ViolationReported
            FROM Parking_Lots p
            LEFT JOIN LATERAL (
                SELECT OccupancyRate, VehicleType, ViolationReported 
                FROM Occupancy_History 
                WHERE LotID = p.LotID 
                ORDER BY Timestamp DESC 
                LIMIT 1
            ) o ON True
            ORDER BY p.LotID ASC;
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()
        
        results = []
        for r in rows:
            raw_occupancy = float(r["occupancyrate"]) if r["occupancyrate"] is not None else 0.0
            is_violation = True if raw_occupancy > 100 else False
            capped_occupancy = min(100.0, raw_occupancy)
            
            block_name = r["blockname"].replace("Block", "Tower") if r["blockname"] else "Tower Unknown"

            results.append({
                "block": block_name,
                "occupancy": capped_occupancy,
                "is_violation": is_violation,
                "vehicle": r["vehicletype"] if r["vehicletype"] else "Car",
                "violation": "Yes" if r["violationreported"] == 1 else "No"
            })
        return jsonify(results)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# Route: ML Prediction with Uncertainty Flag
# =============================================================
@app.route('/predict', methods=['POST'])
def predict():
    """
    Predicts a Binary Class (Congested vs Available) utilizing the One-Hot dummy matrices.
    Returns an 'uncertainty_flag' if the two models disagree.
    """
    data = request.json
    
    if not data or 'hour' not in data or 'day_of_week' not in data or 'vehicle_type' not in data:
        return jsonify({"error": "Missing parameters (hour, day_of_week, vehicle_type)"}), 400
        
    knn_model = load_model(KNN_MODEL_PATH)
    lr_model = load_model(LR_MODEL_PATH)
    feature_cols = load_model(FEATURE_COLUMNS_PATH)
    
    if None in [knn_model, lr_model, feature_cols]:
        return jsonify({"error": "Classification Models structurally missing."}), 503
        
    try:
        X_input = preprocess_input(data, feature_cols)
        
        knn_pred = int(knn_model.predict(X_input)[0])
        lr_pred = int(lr_model.predict(X_input)[0])
        
        # Uncertainty Flag: models disagree on the prediction
        uncertainty_flag = knn_pred != lr_pred
        
        return jsonify({
            "knn_prediction": "Congested (>85%)" if knn_pred == 1 else "Available",
            "lr_prediction": "Congested (>85%)" if lr_pred == 1 else "Available",
            "uncertainty_flag": uncertainty_flag
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# Route: ML Model Metrics (F1-Score, Precision)
# =============================================================
@app.route('/api/metrics', methods=['GET'])
def get_metrics():
    """Returns the F1-Score and Precision for both ML models from metrics.json."""
    try:
        if not os.path.exists(METRICS_PATH):
            return jsonify({"error": "metrics.json not found. Run train.py first."}), 404
        
        with open(METRICS_PATH, 'r') as f:
            metrics = json.load(f)
        
        return jsonify(metrics)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# Route: Authentication
# =============================================================
@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    required_fields = ['name', 'email', 'password', 'flat_number', 'license_plate']
    if not data or not all(field in data for field in required_fields):
        return jsonify({"error": "Missing required fields"}), 400
    
    name = data['name'].strip()
    email = data['email'].strip().lower()
    password = data['password']
    flat_number = data['flat_number'].strip()
    license_plate = data['license_plate'].strip().upper()
    
    hashed_pw = generate_password_hash(password)
    
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO Users (Username, Email, PasswordHash, FlatNumber, LicensePlate)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING UserID;
        """, (name, email, hashed_pw, flat_number, license_plate))
        user_id = cur.fetchone()[0]
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Registration successful", "user_id": user_id}), 201
    except psycopg2.IntegrityError as e:
        if conn:
            conn.rollback()
        return jsonify({"error": "Email or License Plate already registered"}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    if not data or 'email' not in data or 'password' not in data:
        return jsonify({"error": "Missing email or password"}), 400
        
    email = data['email'].strip().lower()
    password = data['password']
    
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT * FROM Users WHERE Email = %s", (email,))
        user = cur.fetchone()
        cur.close()
        conn.close()
        
        if user and check_password_hash(user['passwordhash'], password):
            # Don't send password hash back
            user_data = {
                "id": user['userid'],
                "name": user['username'],
                "email": user['email'],
                "flat_number": user['flatnumber'],
                "license_plate": user['licenseplate'],
                "role": user['role'],
                "status": user['status']
            }
            return jsonify({"message": "Login successful", "user": user_data}), 200
        else:
            return jsonify({"error": "Invalid email or password"}), 401
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# Route: Admin Tier APIs
# =============================================================
@app.route('/api/admin/users', methods=['GET'])
def get_users():
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT UserID, Username, Email, FlatNumber, LicensePlate, Role, Status FROM Users ORDER BY UserID ASC")
        users = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(users), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/admin/user/status', methods=['POST'])
def update_user_status():
    data = request.json
    if 'user_id' not in data or 'status' not in data:
        return jsonify({"error": "Missing parameters"}), 400
    
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("UPDATE Users SET Status = %s WHERE UserID = %s", (data['status'], data['user_id']))
        conn.commit()
        cur.close()
        conn.close()
        return jsonify({"message": "Status updated successfully"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/admin/violations', methods=['GET'])
def get_violations():
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""
            SELECT v.id as violationid, p.BlockName as blockname, v.timestamp as violationtime, v.type as excessvehicles, v.severity
            FROM Violations v
            JOIN Parking_Lots p ON v.spot_id = p.LotID
            ORDER BY v.timestamp DESC
            LIMIT 50
        """)
        violations = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(violations), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/wrapped', methods=['GET'])
def get_wrapped_data():
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        
        # 1. Most Congested Tower (Last 7 Days) using AVG and MAX
        cur.execute("""
            SELECT p.BlockName, AVG(o.OccupancyRate) as avg_occ, MAX(o.OccupancyRate) as max_occ
            FROM Occupancy_History o
            JOIN Parking_Lots p ON o.LotID = p.LotID
            WHERE o.Timestamp >= NOW() - INTERVAL '7 days'
            GROUP BY p.BlockName
            ORDER BY avg_occ DESC
            LIMIT 1
        """)
        most_congested = cur.fetchone()

        # 2. Peak Parking Time using AVG
        cur.execute("""
            SELECT o.DayOfWeek, o.Hour, AVG(o.OccupancyRate) as avg_occ
            FROM Occupancy_History o
            WHERE o.Timestamp >= NOW() - INTERVAL '7 days'
            GROUP BY o.DayOfWeek, o.Hour
            ORDER BY avg_occ DESC
            LIMIT 1
        """)
        peak_time = cur.fetchone()
        
        cur.close()
        conn.close()

        # 3. ML Truth Loading from metrics
        ml_truth = {"knn_f1": "N/A", "logreg_f1": "N/A"}
        metrics_path = os.path.join(os.path.dirname(__file__), '..', 'ml', 'models', 'metrics.json')
        if os.path.exists(metrics_path):
            with open(metrics_path, 'r') as f:
                metrics = json.load(f)
                ml_truth['knn_f1'] = f"{(metrics.get('knn', {}).get('f1_score', 0) * 100):.1f}%"
                ml_truth['logreg_f1'] = f"{(metrics.get('logistic_regression', {}).get('f1_score', 0) * 100):.1f}%"

        days_map = {0: 'Mondays', 1: 'Tuesdays', 2: 'Wednesdays', 3: 'Thursdays', 4: 'Fridays', 5: 'Saturdays', 6: 'Sundays'}

        return jsonify({
            "status": "success",
            "most_congested_tower": most_congested['blockname'] if most_congested else "Insufficient Data",
            "peak_parking_time": f"{days_map.get(peak_time['dayofweek'], 'Unknown')} at {peak_time['hour']}:00" if peak_time else "Insufficient Data",
            "ml_truth": ml_truth
        }), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# Route: Gate Access Simulator
# =============================================================
@app.route('/api/gate_access', methods=['POST'])
def gate_access():
    """
    Checks a license plate against the Users table.
    Returns welcome message or access denied.
    """
    data = request.json
    
    if not data or 'license_plate' not in data:
        return jsonify({"error": "Missing license_plate parameter"}), 400
    
    plate = data['license_plate'].strip().upper()
    
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT Username, Email, LicensePlate, Status FROM Users WHERE UPPER(LicensePlate) = %s", (plate,))
        user = cur.fetchone()
        cur.close()
        conn.close()
        
        if user:
            if user['status'] != 'Active':
                return jsonify({
                    "status": "DENIED",
                    "message": f"ACCESS DENIED - Account is {user['status']}!"
                }), 403
            
            return jsonify({
                "status": "GRANTED",
                "message": f"Welcome, {user['username']}!",
                "username": user['username'],
                "email": user['email'],
                "license_plate": user['licenseplate']
            })
        else:
            return jsonify({
                "status": "DENIED",
                "message": "Access Denied. License plate not registered in the society.",
                "license_plate": plate
            })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# Route: 24-Hour Forecast (Probability-based)
# =============================================================
@app.route('/api/forecast', methods=['POST'])
def forecast():
    """
    Generates a 24-hour congestion probability forecast using 
    Logistic Regression's predict_proba for smooth charting.
    """
    data = request.json
    
    if not data or 'day_of_week' not in data or 'vehicle_type' not in data:
        return jsonify({"error": "Missing parameters (day_of_week, vehicle_type)"}), 400
    
    lr_model = load_model(LR_MODEL_PATH)
    feature_cols = load_model(FEATURE_COLUMNS_PATH)
    
    if None in [lr_model, feature_cols]:
        return jsonify({"error": "Logistic Regression model not found."}), 503
    
    try:
        forecast_points = []
        
        for hour in range(24):
            input_data = pd.DataFrame([{
                'hour_of_day': hour,
                'day_of_week': int(data['day_of_week']),
                'vehicle_type': data['vehicle_type']
            }])
            X_input = pd.get_dummies(input_data, columns=['vehicle_type'])
            X_input = X_input.reindex(columns=feature_cols, fill_value=0)
            
            # Use predict_proba for smooth probability curve
            proba = lr_model.predict_proba(X_input)[0]
            congestion_prob = round(float(proba[1]) * 100, 2) if len(proba) > 1 else 0.0
            
            forecast_points.append({
                "hour": hour,
                "congestion_probability": congestion_prob
            })
        
        return jsonify({"forecast": forecast_points})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# Route: Peak Hours (Stored Procedure)
# =============================================================
@app.route('/api/peak_hours', methods=['GET'])
def peak_hours():
    """Calls the PostgreSQL stored procedure get_peak_hours()."""
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT * FROM get_peak_hours();")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        
        return jsonify([dict(r) for r in rows])
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# =============================================================
# App Entry Point
# =============================================================
if __name__ == '__main__':
    print("V3 Production Routing Engaged on 5000.")
    print("  Routes: /live, /predict, /api/metrics, /api/gate_access, /api/forecast, /api/peak_hours")
    app.run(debug=True, port=5000)
