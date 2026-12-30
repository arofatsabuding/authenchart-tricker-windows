# make_icon.py: สร้าง app.png / app.ico ของ AuthenTricker (รันครั้งเดียวตอนเปลี่ยนไอคอน)
# สไตล์เดียวกับ Authen API: พื้นกรมท่า + กล่องครีมมุมโค้ง + โล่เส้นกรมท่า + ป้ายวงกลม
# ของ Tricker: ในโล่เป็นแคปซูลยา และป้ายสีส้มแดงมีเครื่องหมาย "!" (แจ้งเตือนการจ่ายยา)
import math

from PIL import Image, ImageDraw

NAVY = (0, 49, 76, 255)
CREAM = (247, 243, 237, 255)
ALERT = (226, 92, 52, 255)
WHITE = (255, 255, 255, 255)

K = 4            # วาดใหญ่ 4 เท่าแล้วย่อ ให้ขอบเนียน
S = 512 * K


def p(x, y):
    return (x * K, y * K)


def bezier(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def shield_points(cx=250, top=92, w=150, shoulder=135, bottom=425):
    # ครึ่งขวา: ยอด → ไหล่ → ข้าง → ปลายล่าง แล้วสะท้อนเป็นครึ่งซ้าย
    right = bezier((cx, top), (cx + 50, top + 32), (cx + w - 30, shoulder - 8), (cx + w, shoulder))
    right += bezier((cx + w, shoulder), (cx + w + 4, 260), (cx + w - 40, 360), (cx, bottom))[1:]
    left = [(2 * cx - x, y) for x, y in reversed(right)][1:-1]
    return [p(x, y) for x, y in right + left]


def capsule(d, cx, cy, length, width, angle):
    """แคปซูลยาเอียง angle องศา: ครึ่งหนึ่งทึบกรมท่า อีกครึ่งเส้นขอบ"""
    r = width / 2
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)       # ตามแนวยาว
    vx, vy = -uy, ux                         # ตั้งฉาก

    def half(sign, n=30):
        # ครึ่งแคปซูล: จากกึ่งกลาง ไปปลายมน
        pts = [(cx + vx * r, cy + vy * r)]
        ex, ey = cx + ux * sign * (length / 2 - r), cy + uy * sign * (length / 2 - r)
        pts.append((ex + vx * r, ey + vy * r))
        base = math.atan2(vy, vx)
        for i in range(n + 1):
            t = base - sign * math.pi * i / n
            pts.append((ex + math.cos(t) * r, ey + math.sin(t) * r))
        pts.append((cx - vx * r, cy - vy * r))
        return [p(x, y) for x, y in pts]
    line = 14
    d.polygon(half(+1), fill=CREAM)
    d.line(half(+1) + [half(+1)[0]], fill=NAVY, width=line * K, joint="curve")
    d.polygon(half(-1), fill=NAVY)
    d.line(half(-1) + [half(-1)[0]], fill=NAVY, width=line * K, joint="curve")
    # เงาสะท้อนบนครึ่งทึบ
    hx, hy = cx - ux * (length / 4) + vx * r * 0.45, cy - uy * (length / 4) + vy * r * 0.45
    d.line([p(hx - ux * 22, hy - uy * 22), p(hx + ux * 22, hy + uy * 22)], fill=(255, 255, 255, 70), width=9 * K)


def draw(full_bleed=True):
    img = Image.new("RGBA", (S, S), NAVY if full_bleed else (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([p(20, 20), p(492, 492)], radius=92 * K, fill=CREAM)
    pts = []
    for q in shield_points():  # ตัดจุดซ้ำ (รอยต่อ bezier) ไม่งั้นมุมเส้นเป็นรอยหยัก
        if not pts or math.dist(q, pts[-1]) > 1:
            pts.append(q)
    w = 17 * K
    d.line(pts + [pts[0]], fill=NAVY, width=w, joint="curve")
    for x, y in pts:  # ปิดรอยต่อให้มน
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=NAVY)
    capsule(d, 236, 252, 210, 82, -45)
    # ป้ายแจ้งเตือน (ขอบครีม → วงกรมท่า → วงส้มแดง)
    bx, by, br = 352, 345, 74
    d.ellipse([p(bx - br - 12, by - br - 12), p(bx + br + 12, by + br + 12)], fill=CREAM)
    d.ellipse([p(bx - br, by - br), p(bx + br, by + br)], fill=NAVY)
    d.ellipse([p(bx - br + 13, by - br + 13), p(bx + br - 13, by + br - 13)], fill=ALERT)
    d.rounded_rectangle([p(bx - 10, by - 40), p(bx + 10, by + 12)], radius=10 * K, fill=WHITE)
    d.ellipse([p(bx - 11, by + 24), p(bx + 11, by + 46)], fill=WHITE)
    return img.resize((512, 512), Image.LANCZOS)


if __name__ == "__main__":
    img = draw()
    img.save("app.png")
    img.save("app.ico", sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64),
                               (128, 128), (256, 256)])
    draw(full_bleed=False).save("logo.png")  # มุมโปร่งใส ใช้ในหน้าตั้งค่า
    print("ok")
