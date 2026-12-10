"""Database seeder for Backtrack.

Resets the SQLite database and reports 12 campus items (5 true lost/found
pairs + 2 decoys) through the real agentic Orchestrator, using the stock
photos in ``seed_images/`` (credits in ``docs/CREDITS.md``). Prints the match
table and checks that every true pair scores >= 0.65 and every decoy < 0.50.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SEED_IMAGES_DIR = Path(__file__).resolve().parent / "seed_images"

PAIR_THRESHOLD = 0.65
DECOY_CEILING = 0.50


@dataclass(frozen=True)
class SeedItemSpec:
    """Specification for a single seeded lost or found item."""

    key: str
    item_type: str
    title: str
    description: str
    category: str
    location_name: str
    offset_hours: float
    reporter_name: str
    reporter_contact: str
    image_filename: str


def _seed_specs() -> list[SeedItemSpec]:
    """Return the 12 campus seed items: 5 true pairs + 2 decoys.

    Found items are reported 1-3 days after the loss. Descriptions only cover
    what a passer-by could see; the details used for ownership questions live
    in ``HIDDEN_DETAILS`` and never appear in any public field.
    """
    return [
        # Pair 1: teal steel bottle
        SeedItemSpec(
            key="bottle_lost",
            item_type="lost",
            title="Teal Steel Water Bottle",
            description=(
                "Teal blue insulated stainless steel water bottle with a silver "
                "screw cap. White letters labeled vertically down the side. "
                "Left it on a reading table in the Library."
            ),
            category="bottle",
            location_name="Library",
            offset_hours=-96.0,
            reporter_name="Aarav Sharma",
            reporter_contact="aarav.sharma@svyasa.edu.in",
            image_filename="bottle_lost.jpg",
        ),
        SeedItemSpec(
            key="bottle_found",
            item_type="found",
            title="Teal Insulated Steel Bottle",
            description=(
                "Found a teal blue stainless steel water bottle with a silver cap "
                "on a Library reading table. White letters labeled vertically "
                "down the side."
            ),
            category="bottle",
            location_name="Library",
            offset_hours=-72.0,
            reporter_name="Priya Nair",
            reporter_contact="priya.nair@svyasa.edu.in",
            image_filename="bottle_found.jpg",
        ),
        # Pair 2: ID card in a grey holder
        SeedItemSpec(
            key="id_lost",
            item_type="lost",
            title="Student ID Card in Grey Holder",
            description=(
                "NIAT student ID card in a grey plastic badge holder on a thin light "
                "grey lanyard. The card has a barcode sticker at the bottom."
            ),
            category="id_card",
            location_name="Computer Lab 2",
            offset_hours=-84.0,
            reporter_name="Diya Patel",
            reporter_contact="diya.patel@svyasa.edu.in",
            image_filename="id_lost.jpg",
        ),
        SeedItemSpec(
            key="id_found",
            item_type="found",
            title="ID Card Holder on Grey Lanyard",
            description=(
                "Picked up a student ID card in a grey plastic badge holder on a light "
                "grey lanyard outside Computer Lab 2. Barcode sticker on the card."
            ),
            category="id_card",
            location_name="Computer Lab 2",
            offset_hours=-48.0,
            reporter_name="Karthik Rao",
            reporter_contact="karthik.rao@svyasa.edu.in",
            image_filename="id_found.jpg",
        ),
        # Pair 3: black earbuds
        SeedItemSpec(
            key="earbuds_lost",
            item_type="lost",
            title="Black Wireless Earbuds and Case",
            description=(
                "Black true wireless earbuds in a black charging case with an "
                "orange band inside the lid. Lost at the Central Canteen at lunch."
            ),
            category="earphones",
            location_name="Central Canteen",
            offset_hours=-60.0,
            reporter_name="Rohan Verma",
            reporter_contact="rohan.verma@svyasa.edu.in",
            image_filename="earbuds_lost.jpg",
        ),
        SeedItemSpec(
            key="earbuds_found",
            item_type="found",
            title="Black Earbuds Charging Case",
            description=(
                "Found black wireless earbuds and their black charging case on a "
                "table in the Cafeteria Annex. Orange band inside the lid."
            ),
            category="earphones",
            location_name="Cafeteria Annex",
            offset_hours=-12.0,
            reporter_name="Meera Iyer",
            reporter_contact="meera.iyer@svyasa.edu.in",
            image_filename="earbuds_found.jpg",
        ),
        # Pair 4: white Casio calculator
        SeedItemSpec(
            key="calc_lost",
            item_type="lost",
            title="White Casio Scientific Calculator",
            description=(
                "White Casio scientific calculator with grey keys. My roll number "
                "is written in marker on the back. Left it in the Auditorium "
                "after the maths exam."
            ),
            category="calculator",
            location_name="Auditorium",
            offset_hours=-50.0,
            reporter_name="Siddharth Menon",
            reporter_contact="siddharth.m@svyasa.edu.in",
            image_filename="calc_lost.jpg",
        ),
        SeedItemSpec(
            key="calc_found",
            item_type="found",
            title="Casio Calculator, White",
            description=(
                "Found a white Casio scientific calculator with grey keys under a "
                "seat in the Auditorium after the exam."
            ),
            category="calculator",
            location_name="Auditorium",
            offset_hours=-26.0,
            reporter_name="Prof. Kulkarni",
            reporter_contact="kulkarni@svyasa.edu.in",
            image_filename="calc_found.jpg",
        ),
        # Pair 5: off-white drawstring backpack
        SeedItemSpec(
            key="bag_lost",
            item_type="lost",
            title="Off-White Drawstring Backpack",
            description=(
                "Off-white canvas drawstring backpack with white straps, black "
                "buckles and metal eyelets. Dark red lining inside. Left near the "
                "Sports Ground benches."
            ),
            category="bag",
            location_name="Sports Ground",
            offset_hours=-70.0,
            reporter_name="Sneha Reddy",
            reporter_contact="sneha.reddy@svyasa.edu.in",
            image_filename="bag_lost.jpg",
        ),
        SeedItemSpec(
            key="bag_found",
            item_type="found",
            title="White Canvas Drawstring Backpack",
            description=(
                "Found an off-white canvas drawstring backpack with black buckles "
                "on white straps by the Sports Ground benches. Dark red lining inside."
            ),
            category="bag",
            location_name="Sports Ground",
            offset_hours=-22.0,
            reporter_name="Arjun Deshmukh",
            reporter_contact="arjun.d@svyasa.edu.in",
            image_filename="bag_found.jpg",
        ),
        # Decoy 1: same blue colour family as the bottle, different category
        SeedItemSpec(
            key="decoy1",
            item_type="found",
            title="Blue Umbrella",
            description=(
                "Royal blue umbrella with a black handle, left open to dry at the Library entrance."
            ),
            category="umbrella",
            location_name="Library",
            offset_hours=-70.0,
            reporter_name="Security Desk",
            reporter_contact="security@svyasa.edu.in",
            image_filename="decoy1.jpg",
        ),
        # Decoy 2: same category as the bottle but clearly different, and handed in
        # 14h before the bottle was lost, so the time gate must score it 0 even
        # though dense embeddings rate any two bottles as similar.
        SeedItemSpec(
            key="decoy2",
            item_type="found",
            title="Sage Green Matte Flask",
            description=(
                "Matte sage green flask with a matching green lid and no markings. "
                "Found on the bench at the Bus Stop shelter."
            ),
            category="bottle",
            location_name="Bus Stop",
            offset_hours=-110.0,
            reporter_name="Library Staff",
            reporter_contact="library@svyasa.edu.in",
            image_filename="decoy2.jpg",
        ),
    ]


# Details a finder tells the security desk privately. They replace the
# private_attrs IntakeAgent extracts from the (public) description, so the
# three ownership questions ask about things only the real owner knows.
HIDDEN_DETAILS: dict[str, dict[str, str]] = {
    "bottle_found": {
        "stickers": "small round wave sticker on the base",
        "scratches_or_damage": "light scratch on the silver cap",
        "engravings_or_names": "initials A.S. written inside the cap",
    },
    "id_found": {
        "engravings_or_names": "Diya Patel, roll number 23CS041",
        "stickers": "yellow star sticker on the holder",
        "contents": "metro card tucked behind the ID",
    },
    "earbuds_found": {
        "scratches_or_damage": "scuff mark on top of the lid",
        "ear_tip_color": "grey medium ear tips",
        "engravings_or_names": "initials R.V. scratched on the base",
    },
    "calc_found": {
        "engravings_or_names": "roll number 23ME112 written in marker on the back",
        "stickers": "IEEE student branch sticker on the back",
        "scratches_or_damage": "crack in the corner of the slide cover",
    },
    "bag_found": {
        "case_or_cover": "small brass bell keychain on the drawstring",
        "contents": "blue physics lab record notebook inside",
        "scratches_or_damage": "ink stain at the bottom of the front",
    },
}

# (lost key, found key, expected outcome): "pair" must reach PAIR_THRESHOLD,
# "decoy" must stay below DECOY_CEILING. Scores come from MatcherAgent's
# score_pair, so decoys show their real score even when no Match row is saved.
EXPECTED_SCORES: list[tuple[str, str, str]] = [
    ("bottle_lost", "bottle_found", "pair"),
    ("id_lost", "id_found", "pair"),
    ("earbuds_lost", "earbuds_found", "pair"),
    ("calc_lost", "calc_found", "pair"),
    ("bag_lost", "bag_found", "pair"),
    ("bottle_lost", "decoy1", "decoy"),
    ("bottle_lost", "decoy2", "decoy"),
]


def _reset_database() -> None:
    """Drop and recreate all database tables so seeding starts from a clean state."""
    import app.models  # noqa: F401
    from app.db import Base, engine

    Path("data").mkdir(parents=True, exist_ok=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def _create_item_via_orchestrator(
    db: Any,
    spec: SeedItemSpec,
    base_time: datetime,
    image_path: Path,
) -> Any:
    """Persist an Item with its photo and run it through the real Orchestrator."""
    from app import orchestrator
    from app.models import Item
    from app.services import images
    from app.services.geo import lookup_location

    coords = lookup_location(spec.location_name)
    if coords is None:
        raise ValueError(f"Unknown campus location in seed data: {spec.location_name!r}")

    raw_bytes = image_path.read_bytes()
    stored_raw, stored_public = images.save_item_images(raw_bytes, item_type=spec.item_type)

    item = Item(
        type=spec.item_type,
        title=spec.title,
        description=spec.description,
        category=spec.category,
        public_attrs={},
        private_attrs={},
        visual_caption="",
        image_path=stored_raw,
        public_image_path=stored_public,
        image_emb=[],
        text_emb=[],
        location_name=spec.location_name,
        lat=coords[0],
        lng=coords[1],
        occurred_at=base_time + timedelta(hours=spec.offset_hours),
        reporter_name=spec.reporter_name,
        reporter_contact=spec.reporter_contact,
        status="open",
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    orchestrator.on_item_reported(db, item, image_bytes=raw_bytes)

    hidden = HIDDEN_DETAILS.get(spec.key)
    if hidden:
        item.private_attrs = dict(hidden)
        db.commit()
    return item


def seed_all() -> bool:
    """Reset the DB, seed 12 items, print the match table, and check expected scores.

    Returns True when every true pair scores >= 0.65 and every decoy < 0.50.
    """
    if not os.getenv("GEMINI_API_KEY"):
        os.environ.setdefault("MOCK_MODE", "1")

    specs = _seed_specs()
    missing = [
        s.image_filename for s in specs if not (SEED_IMAGES_DIR / s.image_filename).is_file()
    ]
    if missing:
        raise FileNotFoundError(f"Missing seed photos in {SEED_IMAGES_DIR}: {', '.join(missing)}")

    _reset_database()

    from app.agents.matcher import score_pair
    from app.db import SessionLocal
    from app.models import Match

    base_time = datetime.now(UTC)
    db = SessionLocal()
    try:
        items_by_key = {
            spec.key: _create_item_via_orchestrator(
                db, spec, base_time, SEED_IMAGES_DIR / spec.image_filename
            )
            for spec in specs
        }
        titles_by_id = {item.id: item.title for item in items_by_key.values()}
        matches = db.query(Match).order_by(Match.total_score.desc()).all()

        print(f"=== SEEDED ITEMS ({len(items_by_key)}) ===")
        for item in items_by_key.values():
            print(f"[{item.id:2d}] ({item.type:5s}) {item.category:10s} | {item.title}")

        print(f"\n=== MATCHES FOUND ({len(matches)}) ===")
        header = (
            f"{'Lost':32s} | {'Found':32s} | {'Total':5s} | "
            f"{'Img':4s} | {'Txt':4s} | {'Loc':4s} | {'Time':4s}"
        )
        print(header)
        print("-" * len(header))
        for m in matches:
            print(
                f"{titles_by_id[m.lost_item_id][:32]:32s} | "
                f"{titles_by_id[m.found_item_id][:32]:32s} | {m.total_score:5.3f} | "
                f"{m.image_score:4.2f} | {m.text_score:4.2f} | "
                f"{m.location_score:4.2f} | {m.time_score:4.2f}"
            )

        all_ok = True
        print("\n=== EXPECTED SCORES ===")
        for lost_key, found_key, kind in EXPECTED_SCORES:
            score = score_pair(items_by_key[lost_key], items_by_key[found_key]).total_score
            ok = score >= PAIR_THRESHOLD if kind == "pair" else score < DECOY_CEILING
            all_ok = all_ok and ok
            rule = f">= {PAIR_THRESHOLD}" if kind == "pair" else f"< {DECOY_CEILING}"
            print(
                f"{'PASS' if ok else 'FAIL'}  {lost_key:13s} -> {found_key:14s} "
                f"{score:5.3f}  ({rule})"
            )
        return all_ok
    finally:
        db.close()


def database_is_empty() -> bool:
    """Return True when the configured database has no items (fresh container boot)."""
    from app.db import SessionLocal, init_db
    from app.models import Item

    init_db()
    db = SessionLocal()
    try:
        return db.query(Item).count() == 0
    finally:
        db.close()


if __name__ == "__main__":
    if "--if-empty" in sys.argv[1:] and not database_is_empty():
        print("Database already has items; skipping seed.")
        raise SystemExit(0)
    raise SystemExit(0 if seed_all() else 1)
