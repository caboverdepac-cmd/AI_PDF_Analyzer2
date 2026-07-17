from pathlib import Path
import json

MANIFEST_PATH = Path(__file__).resolve().parent.parent / "output" / "encounter_splitter" / "Set_1_split_manifest_20260610_163019.json"

def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

def main():
    data = load_json(MANIFEST_PATH)

    encounters = (
        data.get("encounters")
        or data.get("split_encounters")
        or data.get("items")
        or []
    )

    print("\nEncounter Fragmentation Inspection")
    print("=" * 80)
    print(f"Manifest: {MANIFEST_PATH}")
    print(f"Encounter records found: {len(encounters)}")
    print("=" * 80)

    for idx, enc in enumerate(encounters, start=1):
        patient = enc.get("patient_name") or enc.get("patient") or ""
        dos = enc.get("dos") or enc.get("date_of_service") or ""
        account = enc.get("account") or enc.get("account_number") or enc.get("mrn") or ""
        quality = enc.get("encounter_quality") or enc.get("quality") or ""
        status = enc.get("status") or enc.get("audit_status") or ""
        encounter_id = enc.get("encounter_id") or enc.get("id") or f"encounter_{idx:03d}"
        pages = enc.get("pages") or enc.get("page_range") or enc.get("source_pages") or ""

        print(f"\n{encounter_id}")
        print(f"  patient: {patient}")
        print(f"  dos:     {dos}")
        print(f"  account: {account}")
        print(f"  quality: {quality}")
        print(f"  status:  {status}")
        print(f"  pages:   {pages}")

    print("\nKnown target patients")
    print("=" * 80)

    for target in ["GIBBS", "FRANCIS"]:
        print(f"\n{target}")
        print("-" * 80)
        for idx, enc in enumerate(encounters, start=1):
            patient = (enc.get("patient_name") or enc.get("patient") or "").upper()
            if target in patient:
                print(json.dumps(enc, indent=2))

if __name__ == "__main__":
    main()
