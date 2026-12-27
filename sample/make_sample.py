"""Builds the sample input for a fictional business: workbook + images.

Run: python sample/make_sample.py sample
Every name, number and address here is made up for the demo.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from catalogueai.excel_io import write_template  # noqa: E402

BUSINESS = {
    "name": "Maruvam Home Goods",
    "tagline": "Handmade home goods from small workshops, sold to shops and homes.",
    "phone": "+91 55500 01234",
    "whatsapp": "915550001234",
    "email": "orders@maruvam.example",
    "address": "Plot 12, Craft Lane, Sample Nagar, Hyderabad 500001",
    "catalogue_url": "https://maruvam.example/catalogue",
    "currency": "INR",
    "brand_colour": "#9c4524",
    "logo_file": "logo.png",
}

P = [
    dict(sku="KD-101", name="Stoneware mug pair", category="Kitchen and dining", price=899, mrp=1099,
         pack="set of 2", unit="per set", material="Glazed stoneware", colour="Monsoon blue and turmeric clay",
         dimensions="9 cm tall, holds 300 ml each", weight="0.7 kg", stock="In stock", moq="6 sets",
         care="Dishwasher and microwave safe",
         features=["Each mug is thrown and glazed by hand, so no two match exactly",
                   "Holds a full 300 ml cup of tea or coffee",
                   "Safe in the dishwasher and microwave",
                   "Packed in a recycled card gift box"],
         image_file="mug-set.png"),
    dict(sku="KD-102", name="Teak serving tray", category="Kitchen and dining", price=1650, mrp=1990,
         unit="per piece", material="Solid teak with a food-safe oil finish", colour="Honey teak",
         dimensions="45 x 30 x 5 cm", weight="1.4 kg", stock="In stock", moq="4 pieces",
         care="Wipe clean, re-oil every few months",
         features=["Cut from one piece of solid teak", "Carved handles on both ends for a firm grip",
                   "Food-safe oil finish"],
         image_file="teak-tray.png"),
    dict(sku="KD-103", name="Hammered copper bottle", category="Kitchen and dining", price=1190,
         unit="per piece", material="Pure copper, hand hammered", colour="Burnished copper",
         dimensions="1 litre, 27 cm tall", weight="0.45 kg", stock="In stock", moq="10 pieces",
         care="Hand wash; clean with lemon and salt",
         features=["Hand-hammered finish catches the light", "Leak-proof screw cap",
                   "Holds 1 litre of water"],
         image_file="copper-bottle.png"),
    dict(sku="KD-104", name="Indigo-rim dinner plates", category="Kitchen and dining", price=2400, mrp=2800,
         pack="set of 4", unit="per set", material="Stoneware", colour="Chalk white with an indigo rim",
         dimensions="27 cm across", weight="2.6 kg", stock="Made to order", moq="3 sets",
         care="Dishwasher safe",
         features=["Hand-painted indigo rim on every plate", "Wide 27 cm plates for a full meal",
                   "Made to order in batches of 12 sets"],
         image_file="plate-set.png"),
    dict(sku="LT-201", name="Brass table lamp", category="Lighting", price=3490, mrp=3990,
         unit="per piece", material="Cast brass base, linen shade", colour="Antique brass",
         dimensions="48 cm tall, shade 30 cm across", weight="2.1 kg", stock="In stock", moq="2 pieces",
         care="Dust with a dry cloth",
         features=["Solid cast brass base that stays steady", "Linen shade gives a soft, warm light",
                   "Takes a standard E27 bulb (not included)", "1.5 m braided cable"],
         image_file="brass-lamp.png"),
    dict(sku="LT-202", name="Rattan cone pendant", category="Lighting", price=2250,
         unit="per piece", material="Hand-woven rattan", colour="Natural cane",
         dimensions="40 cm across, 35 cm tall", weight="0.8 kg", stock="Made to order", moq="2 pieces",
         care="Dust with a soft brush",
         features=["Woven by hand from natural rattan", "Casts a patterned glow on walls and ceiling",
                   "Ceiling fitting and 1 m cord included"],
         image_file="rattan-pendant.png"),
    dict(sku="TX-301", name="Handloom cotton throw", category="Textiles", price=1850, mrp=2200,
         unit="per piece", material="100% handloom cotton", colour="Peacock teal and unbleached cream",
         dimensions="130 x 180 cm", weight="0.9 kg", stock="In stock", moq="5 pieces",
         care="Machine wash cold, dry in shade",
         features=["Woven on a hand loom in 100% cotton", "Soft and light enough for warm evenings",
                   "Knotted tassels on both ends"],
         image_file="cotton-throw.png"),
    dict(sku="TX-302", name="Block-print cushion covers", category="Textiles", price=990,
         pack="set of 2", unit="per set", material="Cotton canvas", colour="Kumkum red and mustard",
         dimensions="40 x 40 cm", weight="0.4 kg", stock="In stock", moq="10 sets",
         care="Machine wash cold, inside out",
         features=["Printed by hand with wooden blocks", "Hidden zip so the cushion slips in easily",
                   "Covers only; inserts sold separately"],
         image_file="cushion-set.png"),
    dict(sku="GD-401", name="Terracotta planter", category="Garden and decor", price=650,
         unit="per piece", material="Kiln-fired terracotta", colour="Sunbaked terracotta",
         dimensions="22 cm across, 20 cm tall", weight="1.8 kg", stock="In stock", moq="12 pieces",
         care="Keep a saucer under it indoors",
         features=["Kiln-fired clay lets roots breathe", "Drainage hole at the base",
                   "Fits a 20 cm nursery pot"],
         image_file="terracotta-planter.png"),
    dict(sku="GD-402", name="Jute storage basket", category="Garden and decor", price=780, mrp=950,
         unit="per piece", material="Braided jute with cotton handles", colour="Natural jute",
         dimensions="35 cm across, 30 cm tall", weight="0.6 kg", stock="Out of stock", moq="6 pieces",
         care="Spot clean only",
         features=["Braided jute keeps its shape when empty", "Two cotton handles for carrying",
                   "Folds flat for storage"],
         image_file="jute-basket.png"),
    dict(sku="GD-403", name="Brass wind chime", category="Garden and decor", price=1350,
         unit="per piece", material="Brass tubes, sheesham wood top", colour="Polished brass",
         dimensions="70 cm long", weight="0.5 kg", stock="In stock", moq="4 pieces",
         care="Wipe with a soft cloth",
         features=["Six tuned brass tubes", "Sheesham wood top and striker",
                   "Weatherproof cord for a porch or balcony"],
         image_file="wind-chime.png"),
    dict(sku="GD-404", name="Macrame plant hanger", category="Garden and decor", price=560,
         unit="per piece", material="Cotton cord", colour="Undyed cotton",
         dimensions="90 cm long, holds pots up to 18 cm", weight="0.2 kg", stock="In stock", moq="10 pieces",
         care="Hand wash",
         features=["Knotted by hand from soft cotton cord", "Holds pots up to 18 cm across",
                   "Wooden ring for hanging from a hook"],
         image_file="macrame-hanger.png"),
]

DEALERS = [("Sample Decor Mart", s, round(pr * 0.78)) for s, pr in
           [(p["sku"], p["price"]) for p in P]] + \
          [("Lakeside Home Store (sample)", s, round(pr * 0.82)) for s, pr in
           [(p["sku"], p["price"]) for p in P if p["category"] != "Lighting"]]


def main(out: str):
    out_dir = Path(out)
    subprocess.run([sys.executable, str(Path(__file__).with_name("draw_products.py")), str(out_dir / "images")],
                   check=True)
    write_template(out_dir / "sample-products.xlsx", BUSINESS, P, DEALERS)
    write_template(out_dir / "blank-template.xlsx")
    print(f"wrote {out_dir / 'sample-products.xlsx'} with {len(P)} products")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sample")
