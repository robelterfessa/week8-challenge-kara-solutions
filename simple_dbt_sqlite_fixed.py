"""
Task 2 Simplified Version using SQLite - FIXED VERSION
For Interim Submission - Shows understanding of data modeling
"""

import sqlite3
import json
from pathlib import Path

print("=" * 60)
print("TASK 2: DATA MODELING & TRANSFORMATION (SIMPLIFIED)")
print("Using SQLite for Interim Submission")
print("=" * 60)

# Create database
db_file = "medical_warehouse_interim.db"
conn = sqlite3.connect(db_file)
cursor = conn.cursor()

print(f"✅ Database created: {db_file}")

# ============================================================================
# 1. CREATE RAW TABLE AND LOAD DATA
# ============================================================================
print("\n1. Creating raw table and loading data...")

cursor.execute("""
CREATE TABLE IF NOT EXISTS raw_telegram_messages (
    message_id INTEGER PRIMARY KEY,
    channel_name TEXT NOT NULL,
    message_date TIMESTAMP,
    message_text TEXT,
    has_media BOOLEAN,
    image_path TEXT,
    views INTEGER DEFAULT 0,
    forwards INTEGER DEFAULT 0,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# Load JSON data
data_folder = Path("data/raw/telegram_messages")
loaded_count = 0

for date_folder in data_folder.iterdir():
    if date_folder.is_dir():
        for json_file in date_folder.glob("*.json"):
            print(f"   Loading: {json_file.name}")
            
            with open(json_file, 'r', encoding='utf-8') as f:
                messages = json.load(f)
            
            for msg in messages:
                try:
                    cursor.execute("""
                        INSERT OR IGNORE INTO raw_telegram_messages 
                        (message_id, channel_name, message_date, message_text, 
                         has_media, image_path, views, forwards)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        msg.get('message_id'),
                        msg.get('channel_name'),
                        msg.get('message_date'),
                        msg.get('message_text', ''),
                        msg.get('has_media', False),
                        msg.get('image_path'),
                        msg.get('views', 0),
                        msg.get('forwards', 0)
                    ))
                    loaded_count += 1
                except Exception as e:
                    print(f"      Error: {e}")

conn.commit()
print(f"   ✅ Loaded {loaded_count} messages")

# ============================================================================
# 2. CREATE STAGING LAYER (Cleaned data)
# ============================================================================
print("\n2. Creating staging layer (cleaned data)...")

cursor.execute("""
CREATE TABLE IF NOT EXISTS staging_messages AS
SELECT 
    message_id,
    channel_name,
    datetime(message_date) as message_date,
    COALESCE(message_text, '') as message_text,
    COALESCE(has_media, 0) as has_media,
    image_path,
    COALESCE(views, 0) as views,
    COALESCE(forwards, 0) as forwards,
    LENGTH(COALESCE(message_text, '')) as message_length,
    CASE WHEN image_path IS NOT NULL THEN 1 ELSE 0 END as has_image,
    -- Date parts for analysis
    strftime('%Y', message_date) as message_year,
    strftime('%m', message_date) as message_month,
    strftime('%d', message_date) as message_day
FROM raw_telegram_messages
WHERE message_date IS NOT NULL 
  AND message_text IS NOT NULL
  AND message_text != ''
""")

cursor.execute("SELECT COUNT(*) FROM staging_messages")
staging_count = cursor.fetchone()[0]
print(f"   ✅ Staging table created with {staging_count} cleaned messages")

# ============================================================================
# 3. CREATE DIMENSION TABLES (Star Schema)
# ============================================================================
print("\n3. Creating dimension tables (Star Schema)...")

# Dim_Channels
cursor.execute("""
CREATE TABLE IF NOT EXISTS dim_channels AS
SELECT
    ROW_NUMBER() OVER (ORDER BY channel_name) as channel_key,
    channel_name,
    CASE 
        WHEN LOWER(channel_name) LIKE '%pharma%' THEN 'Pharmaceutical'
        WHEN LOWER(channel_name) LIKE '%cosmetic%' THEN 'Cosmetics'
        ELSE 'Medical'
    END as channel_type,
    MIN(message_date) as first_post_date,
    MAX(message_date) as last_post_date,
    COUNT(*) as total_posts,
    ROUND(AVG(views), 2) as avg_views,
    ROUND(AVG(forwards), 2) as avg_forwards
FROM staging_messages
GROUP BY channel_name
""")

cursor.execute("SELECT COUNT(*) FROM dim_channels")
dim_channels_count = cursor.fetchone()[0]
print(f"   ✅ dim_channels created: {dim_channels_count} channels")

# Dim_Dates (Simplified)
cursor.execute("""
CREATE TABLE IF NOT EXISTS dim_dates AS
SELECT 
    DISTINCT 
    strftime('%Y%m%d', message_date) as date_key,
    date(message_date) as full_date,
    strftime('%w', message_date) as day_of_week,
    CASE strftime('%w', message_date)
        WHEN '0' THEN 'Sunday'
        WHEN '1' THEN 'Monday'
        WHEN '2' THEN 'Tuesday'
        WHEN '3' THEN 'Wednesday'
        WHEN '4' THEN 'Thursday'
        WHEN '5' THEN 'Friday'
        WHEN '6' THEN 'Saturday'
    END as day_name,
    strftime('%W', message_date) as week_of_year,
    strftime('%m', message_date) as month,
    CASE strftime('%m', message_date)
        WHEN '01' THEN 'January'
        WHEN '02' THEN 'February'
        WHEN '03' THEN 'March'
        WHEN '04' THEN 'April'
        WHEN '05' THEN 'May'
        WHEN '06' THEN 'June'
        WHEN '07' THEN 'July'
        WHEN '08' THEN 'August'
        WHEN '09' THEN 'September'
        WHEN '10' THEN 'October'
        WHEN '11' THEN 'November'
        WHEN '12' THEN 'December'
    END as month_name,
    strftime('%Y', message_date) as year
FROM staging_messages
WHERE message_date IS NOT NULL
""")

cursor.execute("SELECT COUNT(*) FROM dim_dates")
dim_dates_count = cursor.fetchone()[0]
print(f"   ✅ dim_dates created: {dim_dates_count} unique dates")

# ============================================================================
# 4. CREATE FACT TABLE
# ============================================================================
print("\n4. Creating fact table...")

cursor.execute("""
CREATE TABLE IF NOT EXISTS fact_messages AS
SELECT
    s.message_id,
    c.channel_key,
    d.date_key,
    s.message_text,
    s.message_length,
    s.views,
    s.forwards,
    s.has_image,
    s.has_media,
    s.message_year,
    s.message_month,
    s.message_day
FROM staging_messages s
LEFT JOIN dim_channels c ON s.channel_name = c.channel_name
LEFT JOIN dim_dates d ON date(s.message_date) = d.full_date
""")

cursor.execute("SELECT COUNT(*) FROM fact_messages")
fact_count = cursor.fetchone()[0]
print(f"   ✅ fact_messages created: {fact_count} fact records")

# ============================================================================
# 5. DATA QUALITY CHECKS
# ============================================================================
print("\n5. Running data quality checks...")

checks = [
    ("No null message_ids", "SELECT COUNT(*) FROM fact_messages WHERE message_id IS NULL"),
    ("No null channel_keys", "SELECT COUNT(*) FROM fact_messages WHERE channel_key IS NULL"),
    ("No future dates", "SELECT COUNT(*) FROM staging_messages WHERE date(message_date) > date('now')"),
    ("Positive views", "SELECT COUNT(*) FROM staging_messages WHERE views < 0"),
]

print("   Data Quality Report:")
print("   " + "-" * 40)

all_passed = True
for check_name, query in checks:
    cursor.execute(query)
    result = cursor.fetchone()[0]
    status = "✅ PASS" if result == 0 else "❌ FAIL"
    print(f"   {check_name}: {status} ({result} issues)")
    if result > 0:
        all_passed = False

# ============================================================================
# 6. GENERATE SUMMARY REPORT
# ============================================================================
print("\n6. Generating summary report...")

# Get table sizes
tables = ['raw_telegram_messages', 'staging_messages', 'dim_channels', 'dim_dates', 'fact_messages']
summary = []

for table in tables:
    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    count = cursor.fetchone()[0]
    summary.append((table, count))

# Write summary to file with UTF-8 encoding
with open('data_model_summary.txt', 'w', encoding='utf-8') as f:
    f.write("=" * 60 + "\n")
    f.write("DATA MODEL SUMMARY - INTERIM SUBMISSION\n")
    f.write("=" * 60 + "\n\n")
    
    f.write("TABLE COUNTS:\n")
    f.write("-" * 40 + "\n")
    for table, count in summary:
        f.write(f"{table:25s}: {count:6d} records\n")
    
    f.write("\n" + "=" * 60 + "\n")
    f.write("STAR SCHEMA IMPLEMENTED:\n")
    f.write("-" * 60 + "\n")
    f.write("Dimension Tables:\n")
    f.write("  • dim_channels   - Telegram channel information\n")
    f.write("  • dim_dates      - Date dimension for time analysis\n")
    f.write("\nFact Table:\n")
    f.write("  • fact_messages  - Message facts with foreign keys\n")
    f.write("\nData Quality: " + ("ALL CHECKS PASSED" if all_passed else "SOME ISSUES FOUND"))
    f.write("\n" + "=" * 60)

print("   ✅ Summary saved to: data_model_summary.txt")

# ============================================================================
# 7. SAVE SCHEMA DIAGRAM (TEXT-BASED) - FIXED ENCODING
# ============================================================================
print("\n7. Creating schema diagram...")

# Use simple ASCII characters instead of arrows
schema_diagram = """
                  STAR SCHEMA DIAGRAM
                  ====================

        +----------------+    +----------------+
        |  dim_channels  |    |   dim_dates    |
        +----------------+    +----------------+
        | channel_key PK |    | date_key   PK  |
        | channel_name   |    | full_date      |
        | channel_type   |    | day_of_week    |
        | first_post_date|    | day_name       |
        | last_post_date |    | week_of_year   |
        | total_posts    |    | month          |
        | avg_views      |    | month_name     |
        | avg_forwards   |    | year           |
        +----------------+    +----------------+
                 |                    |
                 |                    |
                 +---------+  +-------+
                           |  |
                  +------------------+
                  |   fact_messages  |
                  +------------------+
                  | message_id   PK  |
                  | channel_key  FK --> dim_channels
                  | date_key     FK --> dim_dates
                  | message_text     |
                  | message_length   |
                  | views            |
                  | forwards         |
                  | has_image        |
                  | has_media        |
                  +------------------+

LAYERS:
1. RAW: raw_telegram_messages (original scraped data)
2. STAGING: staging_messages (cleaned & standardized)
3. MART: dim_* + fact_* (analytical star schema)
"""

with open('schema_diagram.txt', 'w', encoding='utf-8') as f:
    f.write(schema_diagram)

print("   ✅ Schema diagram saved to: schema_diagram.txt")

# ============================================================================
# 8. CREATE SIMPLE QUERY EXAMPLE
# ============================================================================
print("\n8. Creating example queries...")

example_queries = """
EXAMPLE QUERIES - STAR SCHEMA IN ACTION
========================================

1. Most Active Channels:
SELECT 
    c.channel_name,
    c.channel_type,
    COUNT(f.message_id) as message_count,
    AVG(f.views) as avg_views
FROM fact_messages f
JOIN dim_channels c ON f.channel_key = c.channel_key
GROUP BY c.channel_name, c.channel_type
ORDER BY message_count DESC;

2. Daily Message Trends:
SELECT 
    d.full_date,
    d.day_name,
    COUNT(f.message_id) as daily_messages
FROM fact_messages f
JOIN dim_dates d ON f.date_key = d.date_key
GROUP BY d.full_date, d.day_name
ORDER BY d.full_date;

3. Channel Performance:
SELECT 
    c.channel_name,
    c.total_posts,
    c.avg_views,
    c.avg_forwards,
    COUNT(CASE WHEN f.has_image = 1 THEN 1 END) as posts_with_images
FROM dim_channels c
LEFT JOIN fact_messages f ON c.channel_key = f.channel_key
GROUP BY c.channel_name, c.total_posts, c.avg_views, c.avg_forwards;
"""

with open('example_queries.sql', 'w', encoding='utf-8') as f:
    f.write(example_queries)

print("   ✅ Example queries saved to: example_queries.sql")

# Close connection
cursor.close()
conn.close()

print("\n" + "=" * 60)
print("TASK 2 COMPLETED FOR INTERIM SUBMISSION!")
print("=" * 60)
print("\n✅ Created: medical_warehouse_interim.db (SQLite)")
print("✅ Implemented full star schema")
print("✅ Ran data quality checks")
print("✅ Generated documentation")
print("\n📊 STATISTICS:")
print(f"   Raw messages: {loaded_count}")
print(f"   Cleaned messages: {staging_count}")
print(f"   Channels: {dim_channels_count}")
print(f"   Unique dates: {dim_dates_count}")
print(f"   Fact records: {fact_count}")
print("\n📁 Files created:")
print("   - medical_warehouse_interim.db")
print("   - data_model_summary.txt")
print("   - schema_diagram.txt")
print("   - example_queries.sql")