import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os

NUM_ROWS = 5000
LOTS = [
    {"id": 1, "name": "North Garage", "capacity": 200, "type": "business"},
    {"id": 2, "name": "South Lot", "capacity": 150, "type": "entertainment"}
]

def generate_occupancy(lot_type, hour, day_of_week, capacity):
    # Add some randomized noise to simulate real-world variance
    noise = np.random.normal(0, 0.08)
    
    if lot_type == "business":
        # Business district: High occupancy on weekdays 8 AM - 5 PM
        if day_of_week < 5: # Monday to Friday
            if 8 <= hour <= 17:
                base_occupancy = 0.85 + noise
            elif 7 <= hour < 8 or 17 < hour <= 19:
                base_occupancy = 0.5 + noise
            else:
                base_occupancy = 0.15 + noise
        else: # Weekend
            base_occupancy = 0.2 + noise
    else: 
        # Entertainment/Stadium district: Peak on weekends or weekday evenings
        if day_of_week >= 5: # Weekend (Sat, Sun)
            if 12 <= hour <= 23:
                base_occupancy = 0.9 + noise
            else:
                base_occupancy = 0.35 + noise
        else: # Weekday
            if 18 <= hour <= 23:
                base_occupancy = 0.7 + noise
            else:
                base_occupancy = 0.2 + noise
                
    # Ensure occupancy rate stays within valid bounds [0, 1]
    base_occupancy = max(0, min(1, base_occupancy))
    return int(base_occupancy * capacity)

def main():
    print(f"Generating {NUM_ROWS} rows of synthetic parking data...")
    
    data = []
    
    # Let's start timestamp at beginning of the year
    current_time = datetime(2025, 1, 1, 0, 0)
    
    for _ in range(NUM_ROWS):
        # Evenly distribute data between the standard lots
        lot = np.random.choice(LOTS)
        
        # Advance time by 1 hour incrementally to build a timeseries 
        # (Though we can randomize it, strict hourly data helps modeling)
        current_time += timedelta(hours=1)
        
        hour = current_time.hour
        day_of_week = current_time.weekday()
        
        occupied_spaces = generate_occupancy(lot["type"], hour, day_of_week, lot["capacity"])
        
        data.append({
            "RecordID": len(data) + 1,
            "LotID": lot["id"],
            "Timestamp": current_time.strftime("%Y-%m-%d %H:%M:%S"),
            "OccupiedSpaces": occupied_spaces,
            "Hour": hour,
            "DayOfWeek": day_of_week
        })
        
    df = pd.DataFrame(data)
    
    # Save the CSV in the current relative data directory
    output_dir = os.path.dirname(os.path.abspath(__file__))
    output_file = os.path.join(output_dir, "parking_data.csv")
    
    df.to_csv(output_file, index=False)
    print(f"Data successfully generated and saved to {output_file}\n")
    
    # Quick sanity check printout
    print("Sample Rows:")
    print(df.head())

if __name__ == "__main__":
    main()
