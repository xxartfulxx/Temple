#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
from typing import Iterable, List, Sequence


DOC_TEMPLATES = [
    (
        "{corpus_id}_charter",
        "{title_prefix} Charter",
        "# Charter Link\n"
        "Summary: The charter ties the agreement to its signing place.\n"
        "Entity: {agreement_name}, {place}\n"
        "The {agreement_name} was signed at {place} after the storm season.\n\n"
        "# Codename Slip\n"
        "Summary: A separate slip stores the agreement codename.\n"
        "Entity: {accord_alias}\n"
        "The codename written on the separate slip was {accord_alias}."
    ),
    (
        "{corpus_id}_protocol",
        "{title_prefix} Protocol",
        "# Protocol Draft\n"
        "Summary: The protocol keeps the agreement codename unchanged.\n"
        "Entity: {keeper}, {agreement_name}\n"
        "The protocol drafted by {keeper} keeps the {agreement_name} codename unchanged.\n\n"
        "# Relay Note\n"
        "Summary: The relay note names the district for the spare relays.\n"
        "Entity: {project_code}, {district}\n"
        "The spare relays for {project_code} were moved to {district}."
    ),
    (
        "{corpus_id}_supplies",
        "{title_prefix} Supplies",
        "# Satchel Record\n"
        "Summary: The satchel record stores the herb code for the crossing.\n"
        "Entity: {herb_code}\n"
        "The courier satchel packed for the crossing carried herb code {herb_code}.\n\n"
        "# Remedy Record\n"
        "Summary: The remedy kit repeats the same herb code.\n"
        "Entity: {herb_code}\n"
        "The flood remedy kit repeated the same herb code {herb_code}."
    ),
    (
        "{corpus_id}_rename",
        "{title_prefix} Rename Slip",
        "# Rename Note\n"
        "Summary: The rename slip identifies the clerk behind the project rename.\n"
        "Entity: {rename_clerk}, {rename_target}\n"
        "The clerk who changed Project {old_project} to {rename_target} was {rename_clerk}.\n\n"
        "# Bell Line\n"
        "Summary: The bell line stores the dusk floodgate sequence.\n"
        "Entity: {gate_sequence}\n"
        "The floodgate opens after dusk only with sequence {gate_sequence}."
    ),
    (
        "{corpus_id}_observance",
        "{title_prefix} Observance Ledger",
        "# Review Day\n"
        "Summary: The review day entry names the shared review day.\n"
        "Entity: {review_day}\n"
        "The alignment review takes place on {review_day}.\n\n"
        "# Oil Appendix\n"
        "Summary: The appendix repeats the oil code shared by two kits.\n"
        "Entity: {oil_code}\n"
        "The lamp crate and the storm kit both used {oil_code}."
    ),
    (
        "{corpus_id}_signal",
        "{title_prefix} Signal Brief",
        "# Brief Link\n"
        "Summary: The brief link names the first brief author.\n"
        "Entity: {brief_author}, {brief_name}\n"
        "The first {brief_name} was filed by {brief_author}.\n\n"
        "# Alias Line\n"
        "Summary: The alias line stores the brief alias.\n"
        "Entity: {signal_alias}\n"
        "The alias assigned to that brief was {signal_alias}."
    ),
    (
        "{corpus_id}_relay",
        "{title_prefix} Relay Patch",
        "# Patch Header\n"
        "Summary: The relay patch keeps the alias from the first brief.\n"
        "Entity: {brief_author}, {brief_name}\n"
        "The relay patch keeps the alias from {brief_author}'s first {brief_name}.\n\n"
        "# Crystal Shelf\n"
        "Summary: The shelf line names the crystal room.\n"
        "Entity: {crystal_room}\n"
        "The spare relay crystal was stored in {crystal_room}."
    ),
    (
        "{corpus_id}_shutters",
        "{title_prefix} Shutter Record",
        "# Shutter Line\n"
        "Summary: The shutter line stores the eclipse shutter sequence.\n"
        "Entity: {shutter_sequence}\n"
        "The eclipse shutters lower only with sequence {shutter_sequence}.\n\n"
        "# Audit Window\n"
        "Summary: The audit window stores the shared audit day and seal color.\n"
        "Entity: {review_day}, {seal_color}\n"
        "The alignment audit begins on {review_day}. Inspectors attach the {seal_color} seal before the roof winch test."
    ),
    (
        "{corpus_id}_intake",
        "{title_prefix} Intake Vault",
        "# Valve Note\n"
        "Summary: The valve note stores the intake gate code.\n"
        "Entity: {valve_code}\n"
        "The intake gate can cycle only after valve code {valve_code} is entered.\n\n"
        "# Shelf Record\n"
        "Summary: The shelf record stores the archive seal shelf.\n"
        "Entity: {shelf_code}\n"
        "The archive seal waited on {shelf_code} before inspection."
    ),
    (
        "{corpus_id}_convoy",
        "{title_prefix} Convoy Register",
        "# Crate Stamp\n"
        "Summary: The crate stamp stores the night convoy code.\n"
        "Entity: {caravan_code}\n"
        "The night convoy crate was stamped with {caravan_code}.\n\n"
        "# Ledger Office\n"
        "Summary: The ledger office line names the office keeping the duplicate ledger.\n"
        "Entity: {ledger_office}\n"
        "The duplicate ledger was kept in {ledger_office}."
    ),
    (
        "{corpus_id}_sentinel",
        "{title_prefix} Sentinel Roll",
        "# Badge Roll\n"
        "Summary: The badge roll stores the dock sentinel identifier.\n"
        "Entity: {badge_id}\n"
        "The dock sentinel was assigned badge id {badge_id}.\n\n"
        "# Crossmark\n"
        "Summary: The crossmark repeats the sentinel badge for patrol copies.\n"
        "Entity: {badge_id}\n"
        "Patrol copies repeated the same badge id {badge_id}."
    ),
]


QUESTION_TEMPLATES = [
    ("q01", "What codename did {keeper} keep from the {agreement_name} signed at {place}?", "{accord_alias}", ["{corpus_id}_charter", "{corpus_id}_protocol"]),
    ("q02", "Where was the {agreement_name} signed?", "{place}", ["{corpus_id}_charter"]),
    ("q03", "Who kept the {agreement_name} codename unchanged in the new protocol?", "{keeper}", ["{corpus_id}_protocol"]),
    ("q04", "What district stores the spare relays for {project_code}?", "{district}", ["{corpus_id}_protocol"]),
    ("q05", "What herb code appears in both the courier satchel and the flood remedy kit?", "{herb_code}", ["{corpus_id}_supplies"]),
    ("q06", "Who changed Project {old_project} to {rename_target}?", "{rename_clerk}", ["{corpus_id}_rename"]),
    ("q07", "What sequence opens the floodgate after dusk?", "{gate_sequence}", ["{corpus_id}_rename"]),
    ("q08", "What day is shared by the alignment review and the alignment audit?", "{review_day}", ["{corpus_id}_observance", "{corpus_id}_shutters"]),
    ("q09", "What oil code is shared by the lamp crate and the storm kit?", "{oil_code}", ["{corpus_id}_observance"]),
    ("q10", "Who filed the first {brief_name}?", "{brief_author}", ["{corpus_id}_signal"]),
    ("q11", "What alias did the relay patch keep from {brief_author}'s first {brief_name}?", "{signal_alias}", ["{corpus_id}_signal", "{corpus_id}_relay"]),
    ("q12", "What room stored the spare relay crystal?", "{crystal_room}", ["{corpus_id}_relay"]),
    ("q13", "What sequence lowers the eclipse shutters?", "{shutter_sequence}", ["{corpus_id}_shutters"]),
    ("q14", "What valve code is required before the intake gate can cycle?", "{valve_code}", ["{corpus_id}_intake"]),
    ("q15", "Which shelf held the archive seal before inspection?", "{shelf_code}", ["{corpus_id}_intake"]),
    ("q16", "What color seal had to be attached before the roof winch test?", "{seal_color}", ["{corpus_id}_shutters"]),
    ("q17", "What caravan code was stamped on the night convoy crate?", "{caravan_code}", ["{corpus_id}_convoy"]),
    ("q18", "Which office kept the duplicate ledger?", "{ledger_office}", ["{corpus_id}_convoy"]),
    ("q19", "What badge id was assigned to the dock sentinel?", "{badge_id}", ["{corpus_id}_sentinel"]),
    ("q20", "Which new name replaced Project {old_project}?", "{rename_target}", ["{corpus_id}_rename"]),
]


THEMES = [
    ("harbor", "Harbor", "Lantern Bay", "Mira Sol", "Glasswake", "Iven Mar", "TIDE-OFFICE"),
    ("observatory", "Observatory", "Morrow Crest", "Oren Vale", "Starfall", "Toma Reef", "SKY-OFFICE"),
    ("foundry", "Foundry", "Ash Wharf", "Rhea Flint", "Molten Gate", "Pavel Dorn", "HEAT-OFFICE"),
    ("orchard", "Orchard", "Pearl Orchard", "Lina Grove", "Sun Orchard", "Beren Vale", "BLOOM-OFFICE"),
    ("transit", "Transit", "Bridgepoint", "Dara Pike", "Signal Run", "Keir Holt", "RAIL-OFFICE"),
    ("citadel", "Citadel", "Crown Steps", "Sorin Hale", "Rampart Line", "Elia Thorn", "WARD-OFFICE"),
    ("archives", "Archives", "Slate Reach", "Niva Sorn", "Ledger Path", "Marek Voss", "STACK-OFFICE"),
    ("delta", "Delta", "Marrow Dock", "Tali Venn", "River Glass", "Faron Pike", "DELTA-OFFICE"),
    ("summit", "Summit", "Helm Ridge", "Cira Holt", "Snow Market", "Pavel Reed", "RIDGE-OFFICE"),
    ("spire", "Spire", "Beacon Rise", "Jora Venn", "Tower Thread", "Sera Flint", "SPIRE-OFFICE"),
]

VARIANTS = [
    ("alpha", "Alpha", "accord", "EMBER", "LATTICE", "NORTH", "BLUE", "NINE", "AMBER", "Sera Vonn", "quiet-channel brief", "SABLE", "K", "737", "55", "C", "COPPER", "81", "17"),
    ("beta", "Beta", "compact", "POLAR", "AURORA", "EAST", "SILVER", "FIVE", "LANTERN", "Nera Quill", "quiet-signal brief", "ORBIT", "H", "808", "18", "A", "BRASS", "42", "23"),
    ("gamma", "Gamma", "pact", "CINDER", "ANVIL", "IRON", "RED", "THREE", "EMBER", "Jalen Pyre", "smoke-channel brief", "FORGE", "F", "616", "63", "D", "IRON", "64", "31"),
    ("delta", "Delta", "bond", "VERDANT", "ARBOR", "SOUTH", "MOSS", "ELEVEN", "CEDAR", "Milo Reed", "canopy brief", "ORCHID", "G", "144", "72", "B", "GREEN", "53", "44"),
    ("sigma", "Sigma", "treaty", "TRACK", "RAIL", "WEST", "FROST", "SEVEN", "CINDER", "Rina Holt", "switch-channel brief", "TRACKER", "R", "880", "27", "E", "SILVER", "95", "52"),
]


DEFAULT_SAMPLE_CORPUS_IDS = (
    "harbor_alpha",
    "observatory_beta",
)


def build_corpora(
    themes: Sequence[tuple[str, ...]] | None = None,
    variants: Sequence[tuple[str, ...]] | None = None,
) -> List[dict]:
    corpora = []
    active_themes = themes if themes is not None else THEMES
    active_variants = variants if variants is not None else VARIANTS

    for theme_index, theme in enumerate(active_themes):
        theme_slug, title_prefix, place, keeper, old_project, rename_clerk, ledger_office = theme
        for variant_index, variant in enumerate(active_variants):
            (
                variant_slug,
                variant_label,
                agreement_kind,
                alias_prefix,
                project_prefix,
                district_prefix,
                herb_prefix,
                day_name,
                oil_prefix,
                brief_author,
                brief_name,
                signal_prefix,
                room_letter,
                shutter_suffix,
                valve_suffix,
                shelf_letter,
                seal_color,
                caravan_suffix,
                badge_suffix,
            ) = variant

            sequence_base = 100 + ((theme_index + 1) * 37) + ((variant_index + 1) * 11)
            corpus_id = f"{theme_slug}_{variant_slug}"
            corpora.append(
                {
                    "corpus_id": corpus_id,
                    "title": f"{title_prefix} {variant_label} Records",
                    "title_prefix": f"{title_prefix} {variant_label}",
                    "description": f"{title_prefix} {variant_label} records with exact short answers and cross-document references.",
                    "agreement_name": f"{title_prefix.lower()} {agreement_kind}",
                    "place": place,
                    "accord_alias": f"{alias_prefix}-{theme_index + 2}{variant_index + 1}",
                    "keeper": keeper,
                    "project_code": f"{project_prefix}-{theme_index + 3}{variant_index + 2}",
                    "district": f"{district_prefix}-{title_prefix.upper()}",
                    "herb_code": f"{herb_prefix}-{title_prefix.upper()}",
                    "old_project": old_project,
                    "rename_target": f"{old_project} {variant_label}",
                    "rename_clerk": rename_clerk,
                    "gate_sequence": f"SEQ-{sequence_base}",
                    "review_day": f"DAY-{day_name}",
                    "oil_code": f"{oil_prefix}-OIL",
                    "brief_author": brief_author,
                    "brief_name": brief_name,
                    "signal_alias": f"{signal_prefix}-{theme_index + 4}{variant_index + 1}",
                    "crystal_room": f"ROOM-{room_letter}{theme_index + 3}",
                    "shutter_sequence": f"SEQ-{shutter_suffix}",
                    "valve_code": f"VALVE-{valve_suffix}",
                    "shelf_code": f"SHELF-{shelf_letter}{variant_index + 2}",
                    "seal_color": seal_color,
                    "caravan_code": f"CRATE-{caravan_suffix}",
                    "ledger_office": ledger_office,
                    "badge_id": f"BADGE-{badge_suffix}",
                }
            )
    return corpora


def build_payloads(
    themes: Sequence[tuple[str, ...]] | None = None,
    variants: Sequence[tuple[str, ...]] | None = None,
) -> List[dict]:
    payloads = []
    for corpus in build_corpora(themes=themes, variants=variants):
        payloads.append(
            {
                "id": corpus["corpus_id"],
                "title": corpus["title"],
                "description": corpus["description"],
                "documents": render_documents(corpus),
                "questions": render_questions(corpus),
            }
        )
    return payloads


def render_documents(corpus):
    documents = []
    for doc_id_template, title_template, text_template in DOC_TEMPLATES:
        documents.append(
            {
                "id": doc_id_template.format(**corpus),
                "title": title_template.format(**corpus),
                "text": text_template.format(**corpus),
            }
        )
    return documents


def render_questions(corpus):
    questions = []
    for suffix, prompt_template, answer_template, evidence_templates in QUESTION_TEMPLATES:
        questions.append(
            {
                "id": f"{corpus['corpus_id']}_{suffix}",
                "prompt": prompt_template.format(**corpus),
                "answer": answer_template.format(**corpus),
                "evidence": [template.format(**corpus) for template in evidence_templates],
            }
        )
    return questions


def parse_corpus_ids(values: Iterable[str]) -> List[str]:
    corpus_ids: List[str] = []
    for value in values:
        corpus_ids.extend(item.strip() for item in value.split(",") if item.strip())
    return corpus_ids


def select_payloads(payloads: Sequence[dict], corpus_ids: Sequence[str]) -> List[dict]:
    if not corpus_ids:
        return list(payloads)

    selected = []
    wanted = set(corpus_ids)
    for payload in payloads:
        if payload["id"] in wanted:
            selected.append(payload)

    found = {payload["id"] for payload in selected}
    missing = [corpus_id for corpus_id in corpus_ids if corpus_id not in found]
    if missing:
        missing_display = ", ".join(missing)
        raise SystemExit(f"unknown corpus id(s): {missing_display}")
    return selected


def write_payloads(output_dir: Path, payloads: Sequence[dict]) -> List[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    for stale_file in output_dir.glob("*.json"):
        stale_file.unlink()

    written_paths: List[Path] = []
    for payload in payloads:
        output_path = output_dir / f"{payload['id']}.json"
        output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        written_paths.append(output_path)
    return written_paths


def main():
    parser = argparse.ArgumentParser(description="Generate deterministic Temple proof corpora.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory to write corpus JSON files into.",
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Write only the small committed sample corpus set.",
    )
    parser.add_argument(
        "--corpus-id",
        action="append",
        default=[],
        help="Specific corpus id(s) to write. Repeat or pass a comma-separated list.",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    output_dir = args.output_dir
    if output_dir is None:
        output_dir = root / ("sample_corpora" if args.sample else "corpora")

    payloads = build_payloads()
    selected_ids = list(DEFAULT_SAMPLE_CORPUS_IDS if args.sample else ())
    selected_ids.extend(parse_corpus_ids(args.corpus_id))
    payloads = select_payloads(payloads, selected_ids)
    if not payloads:
        raise SystemExit("no corpora selected")

    for output_path in write_payloads(output_dir, payloads):
        print(f"wrote {output_path}")


if __name__ == "__main__":
    main()
