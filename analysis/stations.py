"""Build the offline station lookup. See README for the directory source."""

import json
import sys
from pathlib import Path

import duckdb


def build(directory: Path, history: Path):
    db = duckdb.connect()
    db.read_parquet(str(directory)).create_view("names")
    db.read_parquet(str(history / "*.parquet")).create_view("runs")
    rows = db.sql("""
        WITH active AS (
          SELECT station_code code, count(*) popularity
          FROM runs WHERE regexp_full_match(station_code,'[A-Z]{1,5}')
          GROUP BY station_code
        ), labels AS (
          SELECT split_part(entity_uid,':',2) code, trim(station_name) label,
                 count(*) frequency
          FROM names WHERE station_name IS NOT NULL GROUP BY 1,2
          QUALIFY row_number() OVER (PARTITION BY code ORDER BY frequency DESC, label)=1
        )
        SELECT code,label FROM active LEFT JOIN labels USING(code)
        ORDER BY popularity DESC, code
    """).fetchall()
    overrides = {
        "CSMT": "Mumbai CSMT",
        "MMCT": "Mumbai Central",
        "LTT": "Mumbai Lokmanya Tilak",
        "SBC": "KSR Bengaluru",
        "YPR": "Bengaluru Yesvantpur",
        "SMVB": "Bengaluru SMVT",
        "HWH": "Howrah Junction",
        "SDAH": "Sealdah",
        "NDLS": "New Delhi",
        "NZM": "Delhi Hazrat Nizamuddin",
        "PUNE": "Pune Junction",
        "MAS": "Chennai Central",
        "DLI": "Old Delhi",
        "ANVT": "Delhi Anand Vihar Terminal",
        "MAO": "Madgaon Junction",
        "TVC": "Thiruvananthapuram Central",
        "ERS": "Ernakulam Junction",
        "UJN": "Ujjain Junction",
        "KYN": "Kalyan Junction",
        "BCT": "Mumbai Central",
        "BDTS": "Mumbai Bandra Terminus",
        "DR": "Mumbai Dadar",
        "SUR": "Solapur",
        "JP": "Jaipur Junction",
        "BZA": "Vijayawada Junction",
    }
    data = {code: overrides.get(code, (label or "").title()) for code, label in rows}
    print(len(data), sum(bool(name) for name in data.values()), list(data.items())[:12])
    (Path(__file__).resolve().parents[1] / "web/stations.json").write_text(
        json.dumps(data, indent=2) + "\n"
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
