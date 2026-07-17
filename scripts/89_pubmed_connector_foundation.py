from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = PROJECT_ROOT / "output"
MANIFEST_DIR = OUTPUT_DIR / "manifests"
PUBMED_PROFILE_DIR = OUTPUT_DIR / "pubmed_profiles"

PUBMED_PROFILE_DIR.mkdir(parents=True, exist_ok=True)


ICD_CLINICAL_MAP = {
    "R49.0": {
        "condition": "Dysphonia",
        "search_terms": [
            "dysphonia",
            "hoarseness",
            "voice disorder",
            "laryngeal symptoms",
        ],
    },
    "J30.1": {
        "condition": "Allergic rhinitis due to pollen",
        "search_terms": [
            "allergic rhinitis",
            "seasonal allergic rhinitis",
            "pollen allergy",
            "nasal allergy",
        ],
    },
    "R09.81": {
        "condition": "Nasal congestion",
        "search_terms": [
            "nasal congestion",
            "nasal obstruction",
            "rhinitis symptoms",
        ],
    },
    "R09.82": {
        "condition": "Postnasal drip",
        "search_terms": [
            "postnasal drip",
            "upper airway cough syndrome",
            "rhinitis postnasal drainage",
        ],
    },
    "H69.82": {
        "condition": "Left eustachian tube dysfunction",
        "search_terms": [
            "eustachian tube dysfunction",
            "aural fullness",
            "middle ear pressure",
        ],
    },
}


CPT_CLINICAL_MAP = {
    "31231": {
        "procedure": "Diagnostic nasal endoscopy",
        "search_terms": [
            "diagnostic nasal endoscopy",
            "nasal endoscopy",
            "rhinoscopy",
            "endoscopic evaluation nasal cavity",
        ],
    },
    "96127": {
        "procedure": "Brief emotional or behavioral assessment",
        "search_terms": [
            "brief emotional behavioral assessment",
            "depression screening",
            "anxiety screening",
            "behavioral health screening",
        ],
    },
}


def now_timestamp() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(payload, indent=4),
        encoding="utf-8",
    )


def newest_manifest(note_name: str | None = None) -> Path | None:
    manifests = list(MANIFEST_DIR.glob("*_manifest.json"))

    if note_name:
        note_name = Path(note_name).stem.lower()

        filtered = [
            p
            for p in manifests
            if note_name in p.name.lower()
        ]

        if filtered:
            manifests = filtered

    if not manifests:
        return None

    return max(
        manifests,
        key=lambda p: p.stat().st_mtime
    )


def normalize_code(code: str) -> str:
    return code.strip().upper()


def is_em_code(cpt: str) -> bool:
    try:
        value = int(cpt)
    except Exception:
        return False

    return 99202 <= value <= 99499


def unique_sorted(values: list[str]) -> list[str]:
    output = []

    for value in values:
        value = value.strip()

        if value and value not in output:
            output.append(value)

    return sorted(output, key=lambda x: x.lower())


def build_condition_profiles(icd_codes: list[str]) -> list[dict]:
    profiles = []

    for code in icd_codes:

        code = normalize_code(code)

        mapped = ICD_CLINICAL_MAP.get(code)

        if mapped:

            profiles.append(
                {
                    "icd": code,
                    "condition": mapped["condition"],
                    "search_terms": mapped["search_terms"],
                }
            )

    return profiles


def build_procedure_profiles(cpt_codes: list[str]) -> list[dict]:
    profiles = []

    for code in cpt_codes:

        if is_em_code(code):
            continue

        mapped = CPT_CLINICAL_MAP.get(code)

        if not mapped:
            continue

        profiles.append(
            {
                "cpt": code,
                "procedure": mapped["procedure"],
                "search_terms": mapped["search_terms"],
            }
        )

    return profiles


def build_pubmed_queries(
    condition_profiles: list[dict],
    procedure_profiles: list[dict],
) -> list[dict]:

    queries = []

    for condition in condition_profiles:

        queries.append(
            {
                "type": "condition",
                "label": condition["condition"],
                "query": " OR ".join(
                    f'"{term}"'
                    for term in condition["search_terms"]
                ),
                "purpose": "clinical evidence support",
            }
        )

    for procedure in procedure_profiles:

        queries.append(
            {
                "type": "procedure",
                "label": procedure["procedure"],
                "query": " OR ".join(
                    f'"{term}"'
                    for term in procedure["search_terms"]
                ),
                "purpose": "procedure medical necessity support",
            }
        )

    return queries


def build_profile(
    manifest: dict,
    manifest_path: Path,
) -> dict:

    documented_icds = (
        manifest.get("documented_icds")
        or []
    )

    documented_cpts = (
        manifest.get("documented_cpts")
        or []
    )

    condition_profiles = (
        build_condition_profiles(
            documented_icds
        )
    )

    procedure_profiles = (
        build_procedure_profiles(
            documented_cpts
        )
    )

    profile = {
        "note_name":
            manifest.get("note_name"),

        "source_manifest":
            str(manifest_path),

        "coding_summary": {
            "recommended_em":
                manifest.get("recommended_em"),

            "mdm_overall":
                manifest.get("mdm_overall"),

            "modifier_25":
                manifest.get("modifier_25"),

            "documented_cpts":
                documented_cpts,

            "documented_icds":
                documented_icds,
        },

        "clinical_profile": {
            "conditions":
                condition_profiles,

            "procedures":
                procedure_profiles,
        },

        "pubmed_queries":
            build_pubmed_queries(
                condition_profiles,
                procedure_profiles,
            ),

        "guardrails": {
            "pubmed_may_support": [
                "clinical evidence retrieval",
                "medical necessity support",
                "documentation coaching",
                "literature summary",
            ],

            "pubmed_must_not_determine": [
                "CPT selection",
                "ICD selection",
                "E/M level",
                "Modifier 25 support",
                "billing decisions",
            ],
        },

        "timestamp":
            now_timestamp(),
    }

    return profile


def output_path(note_name: str) -> Path:
    return (
        PUBMED_PROFILE_DIR
        / f"{note_name}_pubmed_profile.json"
    )


def resolve_manifest(value: str) -> Path:

    candidate = Path(value)

    if (
        candidate.exists()
        and candidate.suffix.lower() == ".json"
    ):
        return candidate.resolve()

    manifest = newest_manifest(value)

    if not manifest:
        raise FileNotFoundError(
            f"No manifest found for {value}"
        )

    return manifest


def parse_args():

    parser = argparse.ArgumentParser(
        description=
        "Create PubMed profile from audit manifest."
    )

    parser.add_argument(
        "note",
        nargs="?",
        default="test_note_001"
    )

    return parser.parse_args()


def main():

    args = parse_args()

    manifest_path = resolve_manifest(
        args.note
    )

    manifest = load_json(
        manifest_path
    )

    profile = build_profile(
        manifest,
        manifest_path
    )

    output_file = output_path(
        profile["note_name"]
    )

    save_json(
        output_file,
        profile
    )

    print()
    print(
        "PubMed Connector Foundation"
    )
    print(
        "=" * 100
    )

    print(
        f"Profile Created: {output_file}"
    )

    print()
    print(
        f"Conditions: "
        f"{len(profile['clinical_profile']['conditions'])}"
    )

    print(
        f"Procedures: "
        f"{len(profile['clinical_profile']['procedures'])}"
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())