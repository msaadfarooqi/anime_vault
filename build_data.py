"""One-time build: catalog.csv.csv (or catalog.csv) -> data.json."""

from scraper import ALT_CSV_PATH, CSV_PATH, DATA_PATH, build_from_csv

if __name__ == "__main__":
    source = CSV_PATH if CSV_PATH.exists() else ALT_CSV_PATH
    catalog = build_from_csv(source, DATA_PATH)
    print(f"wrote {DATA_PATH.name}: {catalog['items']} titles, {len(catalog['franchises'])} franchises")
