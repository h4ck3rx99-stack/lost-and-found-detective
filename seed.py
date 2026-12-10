"""Database seeder for Lost & Found Detective.

Generates 12 illustrative item images (< 60 KB each) in ``seed_images/``,
resets the SQLite database, and inserts 12 realistic campus items (5 true
lost/found pairs + 2 decoys) through the real agentic orchestrator.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

SEED_IMAGES_DIR = Path(__file__).resolve().parent / "seed_images"


@dataclass(frozen=True)
class SeedItemSpec:
    """Specification for a single seeded lost or found item."""

    key: str
    item_type: str
    title: str
    description: str
    category: str
    location_name: str
    lat: float
    lng: float
    offset_hours: float
    reporter_name: str
    reporter_contact: str
    image_filename: str
    bg_color: tuple[int, int, int]
    shape_color: tuple[int, int, int]
    shape_kind: str
    label: str


def _seed_specs() -> list[SeedItemSpec]:
    """Return the 12 campus seed items: 5 true pairs + 2 decoys."""
    return [
        # Pair 1: Blue Milton bottle with a Pokémon sticker
        SeedItemSpec(
            key="pair1_lost",
            item_type="lost",
            title="Blue Milton Thermosteel Bottle",
            description=(
                "1L blue Milton stainless steel water bottle with a yellow Pikachu "
                "Pokemon sticker on the side. Left near Main Library 2nd floor."
            ),
            category="bottle",
            location_name="Main Library",
            lat=12.8910,
            lng=77.5010,
            offset_hours=-48.0,
            reporter_name="Aarav Sharma",
            reporter_contact="aarav.sharma@svyasa.edu.in",
            image_filename="bottle_blue_lost.jpg",
            bg_color=(230, 240, 255),
            shape_color=(30, 100, 210),
            shape_kind="bottle",
            label="MILTON BLUE\n+ STICKER",
        ),
        SeedItemSpec(
            key="pair1_found",
            item_type="found",
            title="Blue Steel Water Bottle",
            description=(
                "Found a blue insulated steel bottle with a cartoon Pokemon sticker "
                "and a small dent near the base on a desk in Main Library."
            ),
            category="bottle",
            location_name="Main Library",
            lat=12.8911,
            lng=77.5011,
            offset_hours=-46.5,
            reporter_name="Priya Nair",
            reporter_contact="priya.nair@svyasa.edu.in",
            image_filename="bottle_blue_found.jpg",
            bg_color=(225, 238, 252),
            shape_color=(35, 105, 215),
            shape_kind="bottle",
            label="FOUND BOTTLE\nBLUE STEEL",
        ),
        # Pair 2: ID card lanyard
        SeedItemSpec(
            key="pair2_lost",
            item_type="lost",
            title="NIAT Student ID Card on Navy Lanyard",
            description=(
                "College ID card inside a clear plastic sleeve attached to a navy "
                "blue NIAT lanyard with a silver metal clip."
            ),
            category="id_card",
            location_name="Academic Block A",
            lat=12.8922,
            lng=77.5020,
            offset_hours=-36.0,
            reporter_name="Diya Patel",
            reporter_contact="diya.patel@svyasa.edu.in",
            image_filename="id_lanyard_lost.jpg",
            bg_color=(235, 238, 248),
            shape_color=(25, 45, 110),
            shape_kind="card",
            label="ID CARD\nNAVY LANYARD",
        ),
        SeedItemSpec(
            key="pair2_found",
            item_type="found",
            title="Student ID Card with Blue Lanyard",
            description=(
                "Picked up a student ID card holder on a navy blue lanyard near "
                "Academic Block A staircase."
            ),
            category="id_card",
            location_name="Academic Block A",
            lat=12.8923,
            lng=77.5021,
            offset_hours=-35.0,
            reporter_name="Karthik Rao",
            reporter_contact="karthik.rao@svyasa.edu.in",
            image_filename="id_lanyard_found.jpg",
            bg_color=(232, 236, 246),
            shape_color=(28, 50, 115),
            shape_kind="card",
            label="FOUND ID\nLANYARD",
        ),
        # Pair 3: Black boAt earbuds case with a scratch
        SeedItemSpec(
            key="pair3_lost",
            item_type="lost",
            title="Black boAt Airdopes Charging Case",
            description=(
                "Matte black boAt wireless earbuds charging case with a diagonal "
                "scratch on the top lid and neon green ear tips inside."
            ),
            category="earphones",
            location_name="Cafeteria",
            lat=12.8930,
            lng=77.5005,
            offset_hours=-24.0,
            reporter_name="Rohan Verma",
            reporter_contact="rohan.verma@svyasa.edu.in",
            image_filename="earbuds_black_lost.jpg",
            bg_color=(240, 240, 242),
            shape_color=(35, 35, 40),
            shape_kind="case",
            label="boAt CASE\nBLACK",
        ),
        SeedItemSpec(
            key="pair3_found",
            item_type="found",
            title="Black Wireless Earbuds Case",
            description=(
                "Found a matte black boAt earbuds case on a cafeteria table. "
                "Visible scratch across the lid."
            ),
            category="earphones",
            location_name="Cafeteria",
            lat=12.8931,
            lng=77.5006,
            offset_hours=-23.0,
            reporter_name="Meera Iyer",
            reporter_contact="meera.iyer@svyasa.edu.in",
            image_filename="earbuds_black_found.jpg",
            bg_color=(238, 238, 240),
            shape_color=(40, 40, 45),
            shape_kind="case",
            label="FOUND EARBUDS\nBLACK CASE",
        ),
        # Pair 4: Casio fx-991 calculator with a name engraved
        SeedItemSpec(
            key="pair4_lost",
            item_type="lost",
            title="Casio fx-991ES Plus Scientific Calculator",
            description=(
                "Silver and black Casio fx-991ES Plus calculator with my name "
                "engraved on the back cover and a small IEEE sticker."
            ),
            category="calculator",
            location_name="Exam Hall",
            lat=12.8918,
            lng=77.5030,
            offset_hours=-18.0,
            reporter_name="Siddharth Menon",
            reporter_contact="siddharth.m@svyasa.edu.in",
            image_filename="calc_casio_lost.jpg",
            bg_color=(242, 244, 245),
            shape_color=(60, 70, 80),
            shape_kind="calc",
            label="CASIO fx-991\nENGRAVED",
        ),
        SeedItemSpec(
            key="pair4_found",
            item_type="found",
            title="Casio Scientific Calculator",
            description=(
                "Found a Casio fx-991ES calculator left on desk 14 in Exam Hall "
                "after the afternoon session."
            ),
            category="calculator",
            location_name="Exam Hall",
            lat=12.8919,
            lng=77.5031,
            offset_hours=-17.0,
            reporter_name="Prof. Kulkarni",
            reporter_contact="kulkarni@svyasa.edu.in",
            image_filename="calc_casio_found.jpg",
            bg_color=(240, 242, 244),
            shape_color=(65, 75, 85),
            shape_kind="calc",
            label="FOUND CASIO\nCALCULATOR",
        ),
        # Pair 5: Grey Wildcraft backpack with a keychain
        SeedItemSpec(
            key="pair5_lost",
            item_type="lost",
            title="Grey Wildcraft 30L Laptop Backpack",
            description=(
                "Charcoal grey Wildcraft backpack with a red climbing carabiner "
                "keychain clipped to the front zipper."
            ),
            category="bag",
            location_name="Sports Complex",
            lat=12.8945,
            lng=77.5040,
            offset_hours=-12.0,
            reporter_name="Sneha Reddy",
            reporter_contact="sneha.reddy@svyasa.edu.in",
            image_filename="bag_grey_lost.jpg",
            bg_color=(244, 244, 246),
            shape_color=(110, 115, 125),
            shape_kind="bag",
            label="WILDCRAFT\nGREY BAG",
        ),
        SeedItemSpec(
            key="pair5_found",
            item_type="found",
            title="Grey Backpack with Red Keychain",
            description=(
                "Found a grey Wildcraft backpack near the Sports Complex bleachers "
                "with a red carabiner keychain on the front."
            ),
            category="bag",
            location_name="Sports Complex",
            lat=12.8946,
            lng=77.5041,
            offset_hours=-11.0,
            reporter_name="Arjun Deshmukh",
            reporter_contact="arjun.d@svyasa.edu.in",
            image_filename="bag_grey_found.jpg",
            bg_color=(242, 242, 244),
            shape_color=(115, 120, 130),
            shape_kind="bag",
            label="FOUND BAG\nGREY + KEYCHAIN",
        ),
        # Decoy 1: Similar colour (blue) as Pair 1, but different category (umbrella)
        SeedItemSpec(
            key="decoy_color_diff_cat",
            item_type="found",
            title="Blue Folding Umbrella",
            description=(
                "Compact royal blue folding umbrella left at the Main Library "
                "entrance umbrella stand."
            ),
            category="umbrella",
            location_name="Main Library",
            lat=12.8910,
            lng=77.5010,
            offset_hours=-46.0,
            reporter_name="Security Desk",
            reporter_contact="security@svyasa.edu.in",
            image_filename="decoy_blue_umbrella.jpg",
            bg_color=(230, 240, 255),
            shape_color=(30, 100, 210),
            shape_kind="umbrella",
            label="DECOY: BLUE\nUMBRELLA",
        ),
        # Decoy 2: Same category (bottle) as Pair 1, but found 5 days BEFORE lost (wrong time)
        SeedItemSpec(
            key="decoy_same_cat_wrong_time",
            item_type="found",
            title="Blue Steel Bottle (Last Week)",
            description=(
                "Blue stainless steel water bottle found in Main Library five days "
                "before the recent report."
            ),
            category="bottle",
            location_name="Main Library",
            lat=12.8910,
            lng=77.5010,
            offset_hours=-170.0,
            reporter_name="Library Staff",
            reporter_contact="library@svyasa.edu.in",
            image_filename="decoy_bottle_old.jpg",
            bg_color=(228, 236, 250),
            shape_color=(45, 110, 200),
            shape_kind="bottle",
            label="DECOY: OLD\nBOTTLE (-5D)",
        ),
    ]


def _draw_shape(draw: ImageDraw.ImageDraw, spec: SeedItemSpec) -> None:
    """Draw a simple recognizable geometric silhouette for the item."""
    c = spec.shape_color
    if spec.shape_kind == "bottle":
        draw.rounded_rectangle([140, 70, 260, 250], radius=24, fill=c)
        draw.rectangle([175, 42, 225, 72], fill=(40, 40, 45))
        draw.ellipse([180, 130, 220, 170], fill=(250, 210, 40))
    elif spec.shape_kind == "card":
        draw.line([(200, 20), (140, 110)], fill=c, width=10)
        draw.line([(200, 20), (260, 110)], fill=c, width=10)
        draw.rounded_rectangle([120, 110, 280, 230], radius=12, fill=(255, 255, 255), outline=c, width=6)
        draw.rectangle([140, 130, 190, 180], fill=(180, 200, 230))
    elif spec.shape_kind == "case":
        draw.rounded_rectangle([110, 90, 290, 220], radius=45, fill=c)
        draw.line([(115, 145), (285, 145)], fill=(120, 120, 130), width=4)
        draw.line([(160, 105), (235, 135)], fill=(210, 210, 210), width=3)
    elif spec.shape_kind == "calc":
        draw.rounded_rectangle([125, 50, 275, 245], radius=14, fill=c)
        draw.rectangle([145, 70, 255, 115], fill=(175, 205, 185))
        for row in range(3):
            for col in range(4):
                x0 = 145 + col * 28
                y0 = 132 + row * 28
                draw.rectangle([x0, y0, x0 + 20, y0 + 18], fill=(220, 225, 230))
    elif spec.shape_kind == "bag":
        draw.arc([160, 40, 240, 100], start=180, end=360, fill=c, width=10)
        draw.rounded_rectangle([115, 75, 285, 245], radius=28, fill=c)
        draw.rounded_rectangle([145, 145, 255, 225], radius=14, fill=(85, 90, 100))
        draw.ellipse([238, 135, 264, 161], fill=(215, 45, 45))
    elif spec.shape_kind == "umbrella":
        draw.pieslice([95, 55, 305, 215], start=180, end=360, fill=c)
        draw.line([(200, 135), (200, 245)], fill=(60, 60, 65), width=8)
        draw.arc([200, 225, 230, 255], start=0, end=180, fill=(60, 60, 65), width=8)


def generate_seed_images(output_dir: Path = SEED_IMAGES_DIR) -> list[Path]:
    """Generate 12 lightweight JPEG images (< 60 KB each) in ``seed_images/``."""
    output_dir.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default()
    created: list[Path] = []

    for spec in _seed_specs():
        img = Image.new("RGB", (400, 320), color=spec.bg_color)
        draw = ImageDraw.Draw(img)
        _draw_shape(draw, spec)
        draw.rectangle([0, 260, 400, 320], fill=(25, 30, 40))
        draw.multiline_text((18, 268), spec.label, fill=(255, 255, 255), font=font)

        out_path = output_dir / spec.image_filename
        img.save(out_path, format="JPEG", quality=78, optimize=True)
        created.append(out_path)

    return created


def _reset_database() -> None:
    """Drop and recreate all database tables so seeding starts from a clean state."""
    from app.db import Base, engine
    import app.models  # noqa: F401

    Path("data").mkdir(parents=True, exist_ok=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def _create_item_via_orchestrator(
    db: Any,
    spec: SeedItemSpec,
    base_time: datetime,
    image_path: Path,
) -> tuple[Any, list[Any]]:
    """Persist an Item and run it through the real Orchestrator pipeline."""
    from app import orchestrator as orch_mod
    from app.models import Item
    from app.services import images as images_svc

    stored_raw = str(image_path)
    stored_public = str(image_path)

    # Use the app's image service if available so found items get blurred public copies.
    if hasattr(images_svc, "save_upload_bytes"):
        raw_bytes = image_path.read_bytes()
        result = images_svc.save_upload_bytes(
            raw_bytes,
            filename=spec.image_filename,
            blur_public=(spec.item_type == "found"),
        )
        if isinstance(result, tuple):
            stored_raw, stored_public = result[0], result[1]
        elif isinstance(result, dict):
            stored_raw = result.get("image_path", stored_raw)
            stored_public = result.get("public_image_path", stored_public)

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
        lat=spec.lat,
        lng=spec.lng,
        occurred_at=base_time + timedelta(hours=spec.offset_hours),
        reporter_name=spec.reporter_name,
        reporter_contact=spec.reporter_contact,
        status="open",
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    if hasattr(orch_mod, "on_item_reported"):
        matches = orch_mod.on_item_reported(db, item)
    else:
        matches = orch_mod.Orchestrator.on_item_reported(db, item)

    return item, list(matches or [])


def seed_all() -> None:
    """Generate seed images, reset the DB, seed 12 items, and print a match summary."""
    if not os.getenv("GEMINI_API_KEY"):
        os.environ.setdefault("MOCK_MODE", "1")

    image_paths = generate_seed_images()
    print(f"Generated {len(image_paths)} seed images in {SEED_IMAGES_DIR}")

    _reset_database()

    from app.db import SessionLocal
    from app.models import Item, Match

    base_time = datetime.now(timezone.utc)
    specs = _seed_specs()

    db = SessionLocal()
    try:
        for spec in specs:
            img_path = SEED_IMAGES_DIR / spec.image_filename
            _create_item_via_orchestrator(db, spec, base_time, img_path)

        items_by_id = {it.id: it for it in db.query(Item).all()}
        matches = db.query(Match).order_by(Match.total_score.desc()).all()

        print("\n=== SEEDED ITEMS (12) ===")
        for it in items_by_id.values():
            print(f"[{it.id:2d}] ({it.type:5s}) {it.category:10s} | {it.title}")

        print(f"\n=== MATCHES FOUND ({len(matches)}) ===")
        header = (
            f"{'Lost':32s} | {'Found':32s} | {'Total':5s} | "
            f"{'Img':4s} | {'Txt':4s} | {'Loc':4s} | {'Time':4s}"
        )
        print(header)
        print("-" * len(header))
        for m in matches:
            lost_t = items_by_id[m.lost_item_id].title[:32]
            found_t = items_by_id[m.found_item_id].title[:32]
            print(
                f"{lost_t:32s} | {found_t:32s} | {m.total_score:5.3f} | "
                f"{m.image_score:4.2f} | {m.text_score:4.2f} | "
                f"{m.location_score:4.2f} | {m.time_score:4.2f}"
            )
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()
