import os
import pandas as pd
import requests
from snowflake.connector import connect
from dotenv import load_dotenv

load_dotenv()

### 1. CONNECT TO SNOWFLAKE ###
conn = connect(
    user="YULIAN",
    password="iO485UpG9wrixR",
    account="FIQDBVN-BJ05421",
    warehouse="COMPUTE_WH",
    database="MUSIC",
    schema="ENRICH"
)
cur = conn.cursor()

print("Connected to Snowflake")

### 2. LOAD STAGING SONGS ###
query = """
SELECT DISTINCT 
    TITLE_CLEAN,
    ARTIST_CLEAN
FROM MUSIC.DBT_YSYMKANYNETS.STG_SONGS
WHERE TITLE_CLEAN IS NOT NULL 
  AND ARTIST_CLEAN IS NOT NULL
"""

df = pd.read_sql(query, conn)
print(f"Loaded {len(df)} songs for enrichment")

### 3. ENRICH USING SPOTIFY ###
token = "BQDrmq5n1WngPvQCCxJ_ZEqlEL42ECIcNLtNZVaTy5P4nc5mDRDm8lrJmbgoWg2zWYgnFd0YJs8SPrdaa0oSDN9Bj9ubnzGpV6lu7YwRi5gwWlCfwhD2abmONzTKJM-9eY0WZfo3VNo"
headers = {"Authorization": f"Bearer {token}"}

results = []

for i, row in df.iterrows():
    title = row["TITLE_CLEAN"]
    artist = row["ARTIST_CLEAN"]

    query = f"{title} {artist}".replace(" ", "%20")
    url = f"https://api.spotify.com/v1/search?q={query}&type=track&limit=1"

    try:
        r = requests.get(url, headers=headers).json()
        track = r["tracks"]["items"][0]

        results.append({
            "TITLE_CLEAN": title,
            "ARTIST_CLEAN": artist,
            "SPOTIFY_ID": track["id"],
            "ALBUM": track["album"]["name"],
            "RELEASE_DATE": track["album"]["release_date"],
            "POPULARITY": track["popularity"],
            "PREVIEW_URL": track.get("preview_url")
        })

    except Exception as e:
        results.append({
            "TITLE_CLEAN": title,
            "ARTIST_CLEAN": artist,
            "SPOTIFY_ID": None,
            "ALBUM": None,
            "RELEASE_DATE": None,
            "POPULARITY": None,
            "PREVIEW_URL": None
        })

    if i % 100 == 0:
        print(f"Processed {i}/{len(df)}")

### Convert to DataFrame ###
enriched_df = pd.DataFrame(results)

### 4. CREATE TARGET TABLE ###
cur.execute("""
CREATE OR REPLACE TABLE MUSIC.ENRICH.SONG_METADATA (
    TITLE_CLEAN STRING,
    ARTIST_CLEAN STRING,
    SPOTIFY_ID STRING,
    ALBUM STRING,
    RELEASE_DATE STRING,
    POPULARITY INT,
    PREVIEW_URL STRING
)
""")
print("Created SONG_METADATA table")

### 5. UPLOAD RESULTS ###
enriched_df = enriched_df.where(pd.notnull(enriched_df), None)

write_sql = """
INSERT INTO MUSIC.DBT_YSYMKANYNETS.ENRICH.SONG_METADATA
(title_clean, artist_clean, spotify_id, album, release_date, popularity, preview_url)
VALUES (%(title_clean)s, %(artist_clean)s, %(spotify_id)s, %(album)s, %(release_date)s, %(popularity)s, %(preview_url)s)
"""

cur.executemany(write_sql, enriched_df.to_dict("records"))
conn.commit()

print("Upload complete!")
print(f"Enriched {len(enriched_df)} songs")
