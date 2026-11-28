
from database import get_db

try:
    with get_db() as db:
        result = db.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_name IN (
                'products',
                'store_listings',
                'price_observations'
            )
            ORDER BY table_name;
        """).fetchall()

        print("Successfully connected to Supabase!")
        print("\nTables found:")

        for table in result:
            print(f"- {table['table_name']}")

except Exception as error:
    print("Database connection failed:")
    print(error)
