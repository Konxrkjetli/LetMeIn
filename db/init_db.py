import os
import pandas as pd
import psycopg2
import psycopg2.extras
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from werkzeug.security import generate_password_hash

DB_PASS = 'Cla200@727'
DB_NAME = 'letmein_dev'

ZONE_MAP = {
    'Residential': 'Block A',
    'Office': 'Block B',
    'Mall': 'Block C',
    'Hospital': 'Block D',
    'Commercial': 'Block E'
}

# --- Module: Data Cleaning ---
def clean_dataframe(df):
    """Cleans and engineers features from the raw CSV dataset."""
    df['date_time'] = pd.to_datetime(df['date_time'])
    df['hour_of_day'] = df['date_time'].dt.hour
    df['day_of_week'] = df['date_time'].dt.dayofweek
    
    # Map the zone
    df['society_block'] = df['zone'].map(ZONE_MAP)
    
    # ML Target variable creation
    df['is_congested'] = (df['occupancy_rate_percent'] > 85).astype(int)
    
    # Standardize violation status explicitly
    df['violation_reported'] = df['violation_reported'].apply(lambda x: 1 if str(x).strip().lower() == 'yes' else 0)
    
    return df

# --- Module: Schema Builder ---
def create_core_tables(cur):
    """Creates the core 3NF relational tables."""
    print("Building modern 3NF Schema...")
    cur.execute("""
        CREATE TABLE Parking_Lots (
            LotID SERIAL PRIMARY KEY,
            BlockName VARCHAR(100) UNIQUE NOT NULL,
            ZoneType VARCHAR(50) NOT NULL
        );
    """)
    
    cur.execute("""
        CREATE TABLE Users (
            UserID SERIAL PRIMARY KEY,
            Username VARCHAR(100) NOT NULL,
            Email VARCHAR(255) UNIQUE NOT NULL,
            PasswordHash VARCHAR(255) NOT NULL,
            FlatNumber VARCHAR(50),
            LicensePlate VARCHAR(20) UNIQUE,
            Role VARCHAR(20) DEFAULT 'resident',
            Status VARCHAR(20) DEFAULT 'Active'
        );
    """)
    
    cur.execute("""
        CREATE TABLE Occupancy_History (
            RecordID SERIAL PRIMARY KEY,
            LotID INT REFERENCES Parking_Lots(LotID) ON DELETE CASCADE,
            Timestamp TIMESTAMP NOT NULL,
            VehicleType VARCHAR(50),
            OccupancyRate FLOAT,
            IsCongested INT,
            ViolationReported INT,
            Hour INT,
            DayOfWeek INT
        );
    """)

# --- Module: Audit Layer (Violations + Trigger) ---
def create_violations_layer(cur):
    """Creates the Violations table and the PostgreSQL trigger for automatic overstay detection."""
    print("Deploying Audit Layer: Violations table + Trigger...")
    
    cur.execute("""
        CREATE TABLE Violations (
            id SERIAL PRIMARY KEY,
            spot_id INT REFERENCES Parking_Lots(LotID) ON DELETE CASCADE,
            type VARCHAR(100) NOT NULL DEFAULT 'Illegal Overstay',
            severity VARCHAR(20) NOT NULL DEFAULT 'HIGH',
            timestamp TIMESTAMP NOT NULL DEFAULT NOW()
        );
    """)
    
    # PostgreSQL Trigger Function: flag_illegal_overstay
    cur.execute("""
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
    """)
    
    cur.execute("""
        CREATE TRIGGER trg_flag_illegal_overstay
            AFTER INSERT ON Occupancy_History
            FOR EACH ROW
            EXECUTE FUNCTION flag_illegal_overstay();
    """)

# --- Module: Stored Procedure ---
def create_stored_procedures(cur):
    """Creates stored procedures for analytics."""
    print("Creating Stored Procedure: get_peak_hours()...")
    
    cur.execute("""
        CREATE OR REPLACE FUNCTION get_peak_hours()
        RETURNS TABLE (peak_hour INT, avg_occupancy FLOAT, record_count BIGINT) AS $$
        BEGIN
            RETURN QUERY
            SELECT
                o.Hour AS peak_hour,
                ROUND(AVG(o.OccupancyRate)::numeric, 2)::FLOAT AS avg_occupancy,
                COUNT(*)::BIGINT AS record_count
            FROM Occupancy_History o
            GROUP BY o.Hour
            ORDER BY avg_occupancy DESC
            LIMIT 3;
        END;
        $$ LANGUAGE plpgsql;
    """)

# --- Module: User Seeding ---
def seed_users(cur):
    """Seeds the Users table with gate access registry data."""
    print("Seeding Gate Access User Registry...")
    dummy_password = generate_password_hash('password123')
    admin_password = generate_password_hash('admin123')
    cur.execute("""
        INSERT INTO Users (Username, Email, PasswordHash, FlatNumber, LicensePlate, Role) VALUES
            ('Admin Master', 'admin@society.in', %s, 'Admin', 'ADMIN1', 'admin'),
            ('Arjun Sharma', 'arjun@society.in', %s, 'A-101', 'MH12AB1234', 'resident'),
            ('Priya Patel', 'priya@society.in', %s, 'A-102', 'MH14CD5678', 'resident'),
            ('Rohan Verma', 'rohan@society.in', %s, 'B-201', 'KA01EF9012', 'resident'),
            ('Neha Gupta', 'neha@society.in', %s, 'B-202', 'DL05GH3456', 'resident'),
            ('Vikram Singh', 'vikram@society.in', %s, 'C-301', 'TN07IJ7890', 'resident')
        ON CONFLICT DO NOTHING;
    """, (admin_password, dummy_password, dummy_password, dummy_password, dummy_password, dummy_password))

# --- Module: Data Seeding ---
def seed_occupancy_data(cur, df):
    """Seeds foundational Society Blocks and bulk occupancy records."""
    print("Seeding foundational Society Blocks...")
    blocks = df[['society_block', 'zone']].drop_duplicates().values.tolist()
    psycopg2.extras.execute_values(
        cur,
        "INSERT INTO Parking_Lots (BlockName, ZoneType) VALUES %s ON CONFLICT DO NOTHING",
        [tuple(x) for x in blocks]
    )
    
    # Build relational map
    cur.execute("SELECT BlockName, LotID FROM Parking_Lots")
    lot_map = dict(cur.fetchall())
    df['lot_id'] = df['society_block'].map(lot_map)
    
    print("Flushing bulk congestion records (trigger will auto-flag violations)...")
    records = df[['lot_id', 'date_time', 'vehicle_type', 'occupancy_rate_percent', 'is_congested', 'violation_reported', 'hour_of_day', 'day_of_week']].values.tolist()
    
    psycopg2.extras.execute_values(
        cur,
        "INSERT INTO Occupancy_History (LotID, Timestamp, VehicleType, OccupancyRate, IsCongested, ViolationReported, Hour, DayOfWeek) VALUES %s",
        [tuple(x) for x in records]
    )
    
    return len(records)

# --- Main Migration Orchestrator ---
def run_migration():
    print("=" * 60)
    print("LetMeIN V3 — Production Database Migration")
    print("=" * 60)
    print("Connecting to PostgreSQL to inject V3 Schema...")
    conn = None
    try:
        conn = psycopg2.connect(host='localhost', user='postgres', password=DB_PASS, dbname=DB_NAME)
        cur = conn.cursor()
        
        print("Dropping old incompatible tables...")
        cur.execute("DROP TRIGGER IF EXISTS trg_flag_illegal_overstay ON Occupancy_History;")
        cur.execute("DROP FUNCTION IF EXISTS flag_illegal_overstay();")
        cur.execute("DROP FUNCTION IF EXISTS get_peak_hours();")
        cur.execute("DROP TABLE IF EXISTS Violations CASCADE;")
        cur.execute("DROP TABLE IF EXISTS Occupancy_History CASCADE;")
        cur.execute("DROP TABLE IF EXISTS Users CASCADE;")
        cur.execute("DROP TABLE IF EXISTS Parking_Lots CASCADE;")
        conn.commit()
        
        # Module 1: Create core tables
        create_core_tables(cur)
        conn.commit()
        
        # Module 2: Deploy the Audit Layer
        create_violations_layer(cur)
        conn.commit()
        
        # Module 3: Deploy stored procedures
        create_stored_procedures(cur)
        conn.commit()
        
        # Module 4: Seed users
        seed_users(cur)
        conn.commit()
        
        # Module 5: Load and seed occupancy data
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        csv_path = os.path.join(base_dir, 'data', 'DATASET.csv')
        
        print(f"Reading and cleaning data from {csv_path}...")
        df = pd.read_csv(csv_path)
        df = clean_dataframe(df)
        
        record_count = seed_occupancy_data(cur, df)
        conn.commit()
        
        # Verify violations were auto-generated by the trigger
        cur.execute("SELECT COUNT(*) FROM Violations;")
        violation_count = cur.fetchone()[0]
        
        # Verify peak hours procedure works
        cur.execute("SELECT * FROM get_peak_hours();")
        peaks = cur.fetchall()
        
        print(f"\n{'=' * 60}")
        print(f"SUCCESS: V3 Migration Complete!")
        print(f"  - Occupancy Records Injected: {record_count}")
        print(f"  - Violations Auto-Flagged by Trigger: {violation_count}")
        print(f"  - Top 3 Peak Hours: {peaks}")
        print(f"  - Users Seeded: 5 (Gate Access Ready)")
        print(f"{'=' * 60}")
        
    except Exception as e:
        print(f"Database Migration Error: {e}")
    finally:
        if conn:
            cur.close()
            conn.close()

if __name__ == "__main__":
    run_migration()
