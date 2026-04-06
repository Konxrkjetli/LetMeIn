import os
import json
import pandas as pd
import joblib
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score, precision_score

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(BASE_DIR, 'data', 'DATASET.csv')
MODELS_DIR = os.path.join(BASE_DIR, 'ml', 'models')
os.makedirs(MODELS_DIR, exist_ok=True)

# --- Module: Data Preprocessing ---
def preprocess_data(df):
    """Engineers temporal features and binary target from raw CSV."""
    df['date_time'] = pd.to_datetime(df['date_time'])
    df['hour_of_day'] = df['date_time'].dt.hour
    df['day_of_week'] = df['date_time'].dt.dayofweek
    df['is_congested'] = (df['occupancy_rate_percent'] > 85).astype(int)
    return df

# --- Module: Feature Engineering ---
def build_features(df):
    """Creates the one-hot encoded feature matrix and target vector."""
    X_base = df[['hour_of_day', 'day_of_week', 'vehicle_type']]
    X = pd.get_dummies(X_base, columns=['vehicle_type'])
    y = df['is_congested']
    
    feature_columns = list(X.columns)
    joblib.dump(feature_columns, os.path.join(MODELS_DIR, 'feature_columns.pkl'))
    print(f"Feature columns exported: {feature_columns}")
    
    return X, y

# --- Module: Model Training ---
def train_knn(X_train, y_train):
    """Trains the K-Nearest Neighbors classifier."""
    knn = KNeighborsClassifier(n_neighbors=5, weights='distance')
    knn.fit(X_train, y_train)
    joblib.dump(knn, os.path.join(MODELS_DIR, 'knn_model.pkl'))
    return knn

def train_logistic_regression(X_train, y_train):
    """Trains the Logistic Regression classifier."""
    lr = LogisticRegression(max_iter=1000)
    lr.fit(X_train, y_train)
    joblib.dump(lr, os.path.join(MODELS_DIR, 'lr_model.pkl'))
    return lr

# --- Module: Evaluation & Metrics Export ---
def evaluate_and_export(knn, lr, X_test, y_test):
    """Calculates F1-Score and Precision for both models and exports to metrics.json."""
    knn_preds = knn.predict(X_test)
    lr_preds = lr.predict(X_test)
    
    print("\n" + "=" * 50)
    print("[KNN Classification Report]")
    print(classification_report(y_test, knn_preds))
    
    print("=" * 50)
    print("[Logistic Regression Classification Report]")
    print(classification_report(y_test, lr_preds))
    
    # Calculate F1-Score and Precision for both models
    metrics = {
        "knn": {
            "f1_score": round(f1_score(y_test, knn_preds, average='weighted'), 4),
            "precision": round(precision_score(y_test, knn_preds, average='weighted'), 4)
        },
        "logistic_regression": {
            "f1_score": round(f1_score(y_test, lr_preds, average='weighted'), 4),
            "precision": round(precision_score(y_test, lr_preds, average='weighted'), 4)
        }
    }
    
    # Export metrics.json for the backend API
    metrics_path = os.path.join(MODELS_DIR, 'metrics.json')
    with open(metrics_path, 'w') as f:
        json.dump(metrics, f, indent=2)
    
    print(f"\n📊 Metrics exported to {metrics_path}")
    print(f"   KNN     → F1: {metrics['knn']['f1_score']}  |  Precision: {metrics['knn']['precision']}")
    print(f"   LogReg  → F1: {metrics['logistic_regression']['f1_score']}  |  Precision: {metrics['logistic_regression']['precision']}")
    
    return metrics

# --- Main Orchestrator ---
def train_classification_models():
    print(f"Loading data from {CSV_PATH}...")
    df = pd.read_csv(CSV_PATH)
    
    print("Preprocessing Features for V3 Binary Classification...")
    df = preprocess_data(df)
    
    X, y = build_features(df)
    
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    print("--------------------------------------------------")
    print("1. Training K-Nearest Neighbors Classifier...")
    knn = train_knn(X_train, y_train)
    
    print("--------------------------------------------------")
    print("2. Training Logistic Regression Classifier...")
    lr = train_logistic_regression(X_train, y_train)
    
    # Evaluate both models and export metrics
    evaluate_and_export(knn, lr, X_test, y_test)
    
    print("\nSUCCESS: V3 Models + Metrics Exported to ./ml/models/")

if __name__ == "__main__":
    train_classification_models()
