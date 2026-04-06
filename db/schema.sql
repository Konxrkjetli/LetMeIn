-- LetMeIN V3 Production Database Schema
-- ==========================================
-- IMPORTANT: Connect to 'letmein_dev' database before running this script.
-- If the database doesn't exist yet, run: CREATE DATABASE letmein_dev;

-- 1. Clean existing objects (safe re-run)
DROP TRIGGER IF EXISTS trg_flag_illegal_overstay ON Occupancy_History;
DROP FUNCTION IF EXISTS flag_illegal_overstay();
DROP FUNCTION IF EXISTS get_peak_hours();
DROP TABLE IF EXISTS Violations CASCADE;
DROP TABLE IF EXISTS Occupancy_History CASCADE;
DROP TABLE IF EXISTS Users CASCADE;
DROP TABLE IF EXISTS Parking_Lots CASCADE;

-- 2. Create Parking Lots Table (Society Towers)
CREATE TABLE Parking_Lots (
    LotID SERIAL PRIMARY KEY,
    BlockName VARCHAR(100) UNIQUE NOT NULL,
    ZoneType VARCHAR(50) NOT NULL
);

-- 3. Create Users Table (Gate Access Registry)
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

-- 4. Create Occupancy History Table (Temporal Records)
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

-- 5. Create Violations Table (Audit Layer)
CREATE TABLE Violations (
    id SERIAL PRIMARY KEY,
    spot_id INT REFERENCES Parking_Lots(LotID) ON DELETE CASCADE,
    type VARCHAR(100) NOT NULL DEFAULT 'Illegal Overstay',
    severity VARCHAR(20) NOT NULL DEFAULT 'HIGH',
    timestamp TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 6. PostgreSQL Trigger: Auto-flag occupancy_rate > 100 as Illegal Overstay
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

CREATE TRIGGER trg_flag_illegal_overstay
    AFTER INSERT ON Occupancy_History
    FOR EACH ROW
    EXECUTE FUNCTION flag_illegal_overstay();

-- 7. Stored Procedure: get_peak_hours()
-- Returns the top 3 most congested hours from Occupancy_History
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

-- 8. Seed Base Society Tower Data
INSERT INTO Parking_Lots (LotID, BlockName, ZoneType) VALUES
    (1, 'Block A', 'Residential'),
    (2, 'Block B', 'Office'),
    (3, 'Block C', 'Mall'),
    (4, 'Block D', 'Hospital'),
    (5, 'Block E', 'Commercial');

-- 9. Seed Gate Access User Registry
INSERT INTO Users (Username, Email, PasswordHash, FlatNumber, LicensePlate, Role) VALUES
    ('Admin Master', 'admin@society.in', 'scrypt:32768:8:1$dummyhash', 'Admin Lounge', 'ADMIN1', 'admin'),
    ('Arjun Sharma', 'arjun@society.in', 'scrypt:32768:8:1$dummyhash', 'A-101', 'MH12AB1234', 'resident'),
    ('Priya Patel', 'priya@society.in', 'scrypt:32768:8:1$dummyhash', 'A-102', 'MH14CD5678', 'resident'),
    ('Rohan Verma', 'rohan@society.in', 'scrypt:32768:8:1$dummyhash', 'B-201', 'KA01EF9012', 'resident'),
    ('Neha Gupta', 'neha@society.in', 'scrypt:32768:8:1$dummyhash', 'B-202', 'DL05GH3456', 'resident'),
    ('Vikram Singh', 'vikram@society.in', 'scrypt:32768:8:1$dummyhash', 'C-301', 'TN07IJ7890', 'resident');
