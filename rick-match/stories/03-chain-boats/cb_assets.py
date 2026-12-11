"""Generate painted 2D world signs, mechanical boards, hull stencils, and rig parts for 03-chain-boats.
Runs outside Blender before baking:
    python -I cb_assets.py
"""
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "tex")
os.makedirs(TEX, exist_ok=True)


def _font(size, bold=True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
        "/system/fonts/Roboto-Bold.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _centered(draw, box, text, font, fill="#1a1410"):
    x0, y0, x1, y1 = box
    bb = draw.multiline_textbbox((0, 0), text, font=font, align="center", spacing=10)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    draw.multiline_text(((x0 + x1 - w) / 2, (y0 + y1 - h) / 2), text, font=font, fill=fill, align="center", spacing=10)


def make_quay_sign():
    im = Image.new("RGBA", (1024, 340), (228, 212, 178, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([14, 14, 1010, 326], outline="#1b1510", width=12)
    d.rectangle([30, 30, 994, 310], outline="#705438", width=4)
    _centered(d, (40, 36, 984, 210), "MAGDEBURG QUAY", _font(72), "#1b1510")
    _centered(d, (40, 200, 984, 305), "RIVER ELBE  ·  1866", _font(46), "#7a221c")
    im.save(os.path.join(TEX, "quay_sign.png"))


def make_map_415():
    """High-contrast <=5 element parchment chart: Magdeburg -> 415 MILES -> Bohemia."""
    im = Image.new("RGBA", (1024, 768), (238, 224, 188, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([22, 22, 1002, 746], outline="#201812", width=12)
    _centered(d, (60, 42, 964, 148), "THE ELBE CHAIN LINE", _font(60), "#1b1510")
    d.line([(90, 160), (934, 160)], fill="#2a2018", width=6)

    # Winding blue river ribbon
    pts = [(130, 560), (280, 480), (430, 510), (590, 380), (740, 410), (890, 290)]
    d.line(pts, fill="#3876a8", width=64, joint="curve")
    d.line(pts, fill="#16344c", width=72, joint="curve")
    d.line(pts, fill="#4b8ec4", width=54, joint="curve")

    # Iron chain dashed along center of river
    for k in range(len(pts) - 1):
        x0, y0 = pts[k]
        x1, y1 = pts[k + 1]
        for s in range(0, 8):
            t0 = s / 8.0
            t1 = (s + 0.55) / 8.0
            d.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0),
                    (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)], fill="#1c1c22", width=14)

    for cx, cy, lbl in [(130, 560, "MAGDEBURG"), (890, 290, "BOHEMIA")]:
        d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill="#b82424", outline="#1a1410", width=6)
        _centered(d, (cx - 120, cy + 32, cx + 120, cy + 92), lbl, _font(32), "#1b1510")

    d.rectangle([270, 595, 754, 705], fill="#f4e8ca", outline="#8c1e24", width=8)
    _centered(d, (270, 595, 754, 705), "415 MILES", _font(64), "#8c1e24")
    im.save(os.path.join(TEX, "map_415.png"))


def make_mech_board():
    """High-contrast 2-panel comparison board (<=5 elements, text >= 5% height)."""
    im = Image.new("RGBA", (1024, 768), (242, 232, 200, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 1004, 748], outline="#1e1812", width=12)
    d.line([512, 40, 512, 728], fill="#1e1812", width=8)

    # Left panel: Paddle slips
    _centered(d, (40, 55, 492, 165), "PADDLEWHEEL", _font(50), "#9e1c24")
    d.rectangle([90, 380, 442, 545], fill="#4b8ec4", outline="#1b1510", width=6)
    d.ellipse([180, 240, 352, 412], fill="#b85a32", outline="#1b1510", width=10)
    for ang_pt in [(155, 326, 377, 326), (266, 215, 266, 437)]:
        d.line(ang_pt, fill="#1b1510", width=10)
    _centered(d, (40, 580, 492, 710), "SLIPS IN WATER", _font(44), "#9e1c24")

    # Right panel: Chain winch grips
    _centered(d, (532, 55, 984, 165), "CHAIN WINCH", _font(50), "#1c6e34")
    d.rectangle([582, 465, 934, 545], fill="#6a5a44", outline="#1b1510", width=6)
    d.ellipse([682, 245, 834, 397], fill="#5a606a", outline="#1b1510", width=10)
    for lx in range(595, 920, 44):
        d.ellipse([lx, 440, lx + 34, 466], outline="#18181c", width=8)
    d.line([(610, 452), (695, 320), (822, 320), (910, 452)], fill="#18181c", width=12)
    _centered(d, (532, 580, 984, 710), "GRIPS RIVERBED", _font(44), "#1c6e34")
    im.save(os.path.join(TEX, "mech_board.png"))


def make_barge_tag():
    im = Image.new("RGBA", (720, 260), (96, 64, 38, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 10, 710, 250], outline="#1b1410", width=10)
    _centered(d, (20, 20, 700, 240), "250 TONS", _font(96), "#f6ebd0")
    im.save(os.path.join(TEX, "barge_tag.png"))


def make_specs_plate():
    im = Image.new("RGBA", (800, 280), (48, 52, 60, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([14, 14, 786, 266], outline="#c89a2c", width=10)
    _centered(d, (24, 24, 776, 256), "ELBE CHAIN TUG\n1866 - 1945", _font(56), "#f4e6be")
    im.save(os.path.join(TEX, "specs_plate.png"))


def build_parts():
    toonparts = os.path.join(HERE, "rig", "toonparts.py")
    roles = ["eng", "capt1", "capt2", "smith", "crew1"]
    subprocess.run([sys.executable, "-I", toonparts, "parts"] + roles, check=True)


if __name__ == "__main__":
    make_quay_sign()
    make_map_415()
    make_mech_board()
    make_barge_tag()
    make_specs_plate()
    build_parts()
    print("cb_assets DONE ->", TEX, flush=True)
