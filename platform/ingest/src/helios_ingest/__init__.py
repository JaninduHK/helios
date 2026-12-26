"""HELIOS ingest: download public data and build the derived tables (platform spec §7).

Two stages, both idempotent:
  download  -> raw files under <data>/raw, <data>/weather, <data>/plants.csv (seed layout)
  build     -> <out>/<table>.parquet, upserted on each table's key, never duplicated
"""
