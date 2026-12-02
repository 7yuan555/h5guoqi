# -*- coding: utf-8 -*-
"""
生成四款国庆头像框（透明 PNG）。
设计尺寸 720x720，内部以 3 倍超采样绘制后缩放，保证边缘平滑。

用法：
    python tools/generate_frames.py
输出：
    assets/frames/frame-1.png  ~  frame-4.png
"""

from __future__ import annotations

import base64
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

# ----------------------------------------------------------------------------
# 基础配置
# ----------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "frames"
FLAG_SOURCE = ROOT / "guoqi" / "国旗1024.png"
CROPPED_FLAG_SOURCE = ROOT / "guoqi" / "caijian国旗1024.png"
WIN_FONTS = Path("C:/Windows/Fonts")
FONT_CALLIGRAPHY = WIN_FONTS / "STXINGKA.TTF"   # 华文行楷
FONT_SERIF_BOLD = WIN_FONTS / "STZHONGS.TTF"    # 华文中宋
FONT_LATIN_BOLD = WIN_FONTS / "timesbd.ttf"     # Times New Roman Bold
FONT_LATIN = WIN_FONTS / "times.ttf"

SIZE = 720          # 成图尺寸
SCALE = 3           # 超采样倍率
C = SIZE * SCALE    # 画布尺寸

# 调色板
GOLD_LIGHT = (255, 239, 190, 255)
GOLD = (245, 206, 118, 255)
GOLD_DEEP = (196, 139, 47, 255)
GOLD_DARK = (139, 89, 18, 255)
RED_LIGHT = (201, 37, 45, 255)
RED = (160, 19, 26, 255)
RED_DEEP = (113, 8, 15, 255)
RED_DARK = (84, 4, 9, 255)
IVORY = (255, 247, 224, 255)

GOLD_STOPS = [
    (0.00, (255, 244, 205, 255)),
    (0.18, (250, 219, 143, 255)),
    (0.38, (214, 164, 78, 255)),
    (0.52, (255, 232, 166, 255)),
    (0.68, (206, 151, 57, 255)),
    (0.84, (247, 212, 128, 255)),
    (1.00, (174, 112, 28, 255)),
]

RED_STOPS = [
    (0.00, (208, 43, 49, 255)),
    (0.28, (170, 22, 29, 255)),
    (0.62, (143, 12, 19, 255)),
    (1.00, (104, 6, 12, 255)),
]


def px(value: float) -> int:
    return int(round(value * SCALE))


def box(values: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    return tuple(px(v) for v in values)  # type: ignore[return-value]


# ----------------------------------------------------------------------------
# 渐变 / 蒙版工具
# ----------------------------------------------------------------------------


def _lerp(a: tuple[int, ...], b: tuple[int, ...], t: float) -> tuple[int, ...]:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(len(a)))


def gradient(size: tuple[int, int], stops: list[tuple[float, tuple[int, ...]]],
             horizontal: bool = False) -> Image.Image:
    """生成线性渐变图。"""
    w, h = size
    length = w if horizontal else h
    strip = Image.new("RGBA", (length, 1) if horizontal else (1, length))
    pixels = strip.load()
    for i in range(length):
        t = i / max(length - 1, 1)
        # 找到区间
        for idx in range(len(stops) - 1):
            p0, c0 = stops[idx]
            p1, c1 = stops[idx + 1]
            if p0 <= t <= p1:
                local = (t - p0) / max(p1 - p0, 1e-6)
                color = _lerp(c0, c1, local)
                break
        else:
            color = stops[-1][1]
        if horizontal:
            pixels[i, 0] = color
        else:
            pixels[0, i] = color
    return strip.resize((w, h), Image.Resampling.BICUBIC)


def rounded_mask(box_: tuple[int, int, int, int], radius: int) -> Image.Image:
    mask = Image.new("L", (C, C), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box_, radius=radius, fill=255)
    return mask


def fill_rounded(img: Image.Image, box_: tuple[int, int, int, int], radius: int,
                 fill: Image.Image) -> None:
    img.paste(fill, (0, 0), rounded_mask(box_, radius))


def cut_rounded(img: Image.Image, box_: tuple[int, int, int, int], radius: int) -> None:
    """从图像 alpha 中挖去一个圆角矩形（中心透明）。"""
    keep = Image.new("L", img.size, 255)
    ImageDraw.Draw(keep).rounded_rectangle(box_, radius=radius, fill=0)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), keep))


def ring_shadow(size: tuple[int, int], box_: tuple[int, int, int, int],
                inner_box: tuple[int, int, int, int], radius: int,
                inner_radius: int, blur: int, offset: tuple[int, int],
                color: tuple[int, int, int, int]) -> Image.Image:
    """只保留边框区域的投影，避免把头像中间压暗。"""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    dx, dy = offset
    d.rounded_rectangle(
        (box_[0] + dx, box_[1] + dy, box_[2] + dx, box_[3] + dy),
        radius=radius, fill=color,
    )
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    cut = Image.new("L", size, 255)
    ImageDraw.Draw(cut).rounded_rectangle(inner_box, radius=inner_radius, fill=0)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), cut))
    return layer


def inner_shadow(size: tuple[int, int], inner_box: tuple[int, int, int, int],
                 radius: int, strength: int = 40) -> Image.Image:
    """在透明内框边缘做一圈很淡的内阴影，增加立体感。"""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(
        (inner_box[0], inner_box[1] + px(2), inner_box[2], inner_box[3] + px(2)),
        radius=radius, outline=(46, 0, 4, strength), width=px(11),
    )
    layer = layer.filter(ImageFilter.GaussianBlur(px(8)))
    mask = rounded_mask(inner_box, radius)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    return layer


# ----------------------------------------------------------------------------
# 图形工具
# ----------------------------------------------------------------------------


def star_points(cx: float, cy: float, outer: float, inner: float | None = None,
                rotation: float = -90) -> list[tuple[int, int]]:
    inner = inner if inner is not None else outer * 0.382
    points = []
    for i in range(10):
        radius = outer if i % 2 == 0 else inner
        angle = math.radians(rotation + i * 36)
        points.append((px(cx + math.cos(angle) * radius), px(cy + math.sin(angle) * radius)))
    return points


def draw_star(layer: Image.Image, cx: float, cy: float, outer: float,
              fill: tuple[int, ...] | Image.Image, inner: float | None = None,
              rotation: float = -90) -> None:
    if isinstance(fill, Image.Image):
        mask = Image.new("L", layer.size, 0)
        ImageDraw.Draw(mask).polygon(star_points(cx, cy, outer, inner, rotation), fill=255)
        layer.paste(fill, (0, 0), mask)
    else:
        ImageDraw.Draw(layer).polygon(star_points(cx, cy, outer, inner, rotation), fill=fill)


def draw_diamond(layer: Image.Image, cx: float, cy: float, r: float,
                 fill: tuple[int, ...] | Image.Image) -> None:
    pts = [(px(cx), px(cy - r)), (px(cx + r), px(cy)),
           (px(cx), px(cy + r)), (px(cx - r), px(cy))]
    if isinstance(fill, Image.Image):
        mask = Image.new("L", layer.size, 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        layer.paste(fill, (0, 0), mask)
    else:
        ImageDraw.Draw(layer).polygon(pts, fill=fill)


def fill_shape(layer: Image.Image, fill: tuple[int, ...] | Image.Image,
               method: str, *args, **kwargs) -> None:
    """用纯色或渐变填充任意 Pillow 图形。"""
    if isinstance(fill, Image.Image):
        mask = Image.new("L", layer.size, 0)
        getattr(ImageDraw.Draw(mask), method)(*args, fill=255, **kwargs)
        layer.paste(fill, (0, 0), mask)
    else:
        getattr(ImageDraw.Draw(layer), method)(*args, fill=fill, **kwargs)


def stroke_shape(layer: Image.Image, fill: tuple[int, ...] | Image.Image,
                 method: str, *args, width: float, **kwargs) -> None:
    """用纯色或渐变描边任意 Pillow 图形。"""
    if isinstance(fill, Image.Image):
        mask = Image.new("L", layer.size, 0)
        getattr(ImageDraw.Draw(mask), method)(*args, outline=255, width=px(width), **kwargs)
        layer.paste(fill, (0, 0), mask)
    else:
        getattr(ImageDraw.Draw(layer), method)(*args, outline=fill, width=px(width), **kwargs)


def text_mask(size: tuple[int, int], xy: tuple[float, float], text: str,
              font: ImageFont.FreeTypeFont, anchor: str = "mm",
              stroke: int = 0) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).text(
        (px(xy[0]), px(xy[1])), text, font=font, fill=255,
        anchor=anchor, stroke_width=px(stroke) if stroke else 0,
    )
    return mask


def fill_text(layer: Image.Image, xy: tuple[float, float], text: str,
              font: ImageFont.FreeTypeFont, fill: tuple[int, ...] | Image.Image,
              anchor: str = "mm", stroke: int = 0) -> None:
    mask = text_mask(layer.size, xy, text, font, anchor, stroke)
    if isinstance(fill, Image.Image):
        layer.paste(fill, (0, 0), mask)
    else:
        ImageDraw.Draw(layer).bitmap((0, 0), mask, fill)


def font(path: Path, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), px(size))


def waving_flag(size: tuple[int, int], amplitude: float,
                phase: float = -0.35) -> Image.Image:
    """把真实国旗裁成轻微飘动的旗面，左端保持固定。"""
    width, height = size
    source = Image.open(FLAG_SOURCE).convert("RGBA")
    flag = ImageOps.fit(
        source, (width, height),
        method=Image.Resampling.LANCZOS, centering=(0.5, 0.5),
    )

    # 逐行错位模拟旗面起伏；用边缘颜色补齐，避免出现透明缝
    waved = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    painter = ImageDraw.Draw(waved)
    for y in range(height):
        t = y / max(height - 1, 1)
        shift = int(round(amplitude * math.sin(math.tau * t * 1.15 + phase)))
        row = flag.crop((0, y, width, y + 1))
        waved.paste(row, (shift, y))
        if shift > 0:
            painter.rectangle((0, y, shift - 1, y), fill=row.getpixel((0, 0)))
        elif shift < 0:
            painter.rectangle((width + shift, y, width - 1, y),
                              fill=row.getpixel((width - 1, 0)))

    # 上下边缘做轻微波浪，越靠近旗尾起伏越明显
    mask = Image.new("L", (width, height), 0)
    top: list[tuple[int, int]] = []
    bottom: list[tuple[int, int]] = []
    edge = max(2.0, amplitude * 0.9)
    for x in range(width):
        t = x / max(width - 1, 1)
        grow = t ** 0.7
        top_y = int(round(edge * grow * (
            0.5 + 0.5 * math.sin(math.tau * t * 0.95 + phase + 0.4))))
        bottom_y = height - 1 - int(round(edge * grow * (
            0.5 + 0.5 * math.sin(math.tau * t * 0.95 + phase + 0.95))))
        top.append((x, top_y))
        bottom.append((x, bottom_y))
    ImageDraw.Draw(mask).polygon(top + bottom[::-1], fill=255)
    waved.putalpha(mask)
    return waved


# ----------------------------------------------------------------------------
# 四款框体
# ----------------------------------------------------------------------------


def base_frame(radius: float = 124, inner_radius: float = 88,
               border_color: str = "classic") -> tuple[Image.Image, Image.Image,
                                                      tuple[int, int, int, int]]:
    """绘制通用红金边框，返回 (图层, 金色渐变, 内框坐标)。"""
    img = Image.new("RGBA", (C, C), (0, 0, 0, 0))
    gold = gradient((C, C), GOLD_STOPS)
    red = gradient((C, C), RED_STOPS)
    ivory = gradient((C, C), [
        (0.0, (255, 250, 230, 255)),
        (0.5, (244, 214, 150, 255)),
        (1.0, (255, 246, 216, 255)),
    ])

    outer = box((24, 24, 696, 696))
    r = px(radius)
    inner = box((68, 68, 652, 652))
    ir = px(inner_radius)

    # 投影
    img.alpha_composite(ring_shadow(
        (C, C), outer, inner, r, ir,
        blur=px(13), offset=(0, px(8)), color=(44, 0, 4, 120),
    ))

    # 外层金边 + 红色主带 + 内层金线
    fill_rounded(img, outer, r, gold)
    fill_rounded(img, box((37, 37, 683, 683)), px(radius - 10), red)
    cut_rounded(img, inner, ir)
    line_mask = Image.new("L", (C, C), 0)
    ImageDraw.Draw(line_mask).rounded_rectangle(
        box((62, 62, 658, 658)), radius=px(inner_radius + 6),
        outline=255, width=px(3),
    )
    img.paste(ivory, (0, 0), line_mask)
    ImageDraw.Draw(img).rounded_rectangle(
        box((69.5, 69.5, 650.5, 650.5)), radius=px(inner_radius - 1),
        outline=(255, 238, 186, 90), width=px(1),
    )

    # 内阴影
    img.alpha_composite(inner_shadow((C, C), inner, ir))

    # 四角金色小菱形装饰
    for cx, cy in ((44, 44), (676, 44), (44, 676), (676, 676)):
        draw_diamond(img, cx, cy, 8.5, gold)
        draw_diamond(img, cx, cy, 3.2, (255, 244, 205, 255))

    # 顶部中央小星
    draw_star(img, 360, 46, 10.5, gold, rotation=-90)
    draw_star(img, 360, 46, 4.0, (255, 246, 214, 255), rotation=-90)

    # 金色内线的一点点高光
    ImageDraw.Draw(img).rounded_rectangle(
        box((64.5, 62, 655.5, 63.2)), radius=px(1), fill=(255, 250, 226, 110),
    )

    return img, gold, inner


def add_glass_shadow(img: Image.Image, box_: tuple[float, float, float, float],
                     radius: float, blur: float = 7,
                     offset: tuple[float, float] = (0, 6),
                     color: tuple[int, int, int, int] = (47, 0, 4, 110)) -> None:
    layer = Image.new("RGBA", (C, C), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle(
        (px(box_[0] + offset[0]), px(box_[1] + offset[1]),
         px(box_[2] + offset[0]), px(box_[3] + offset[1])),
        radius=px(radius), fill=color,
    )
    layer = layer.filter(ImageFilter.GaussianBlur(px(blur)))
    img.alpha_composite(layer)


def frame_one() -> Image.Image:
    """圆形国旗徽章款。"""
    img, gold, _ = base_frame(radius=124, inner_radius=88)

    # 徽章投影
    add_glass_shadow(img, (492, 492, 664, 664), 86, blur=9, offset=(0, 7),
                     color=(40, 0, 3, 135))

    # 徽章外圈
    fill_shape(img, gold, "ellipse", box((488, 488, 668, 668)))
    fill_shape(img, IVORY, "ellipse", box((493, 493, 663, 663)))
    fill_shape(img, gradient((C, C), RED_STOPS), "ellipse", box((497, 497, 659, 659)))

    # 圆形国旗：使用裁剪后的国旗图，居中裁成圆形放到右下角
    badge_center = (578, 578)
    badge_radius = 81
    diameter = px(badge_radius * 2)
    flag_source = Image.open(CROPPED_FLAG_SOURCE).convert("RGBA")
    circle_flag = ImageOps.fit(
        flag_source, (diameter, diameter),
        method=Image.Resampling.LANCZOS, centering=(0.5, 0.5),
    )
    circle_mask = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(circle_mask).ellipse(
        (0, 0, diameter - 1, diameter - 1), fill=255,
    )
    circle_flag.putalpha(ImageChops.multiply(circle_flag.getchannel("A"), circle_mask))
    img.alpha_composite(
        circle_flag,
        (px(badge_center[0] - badge_radius), px(badge_center[1] - badge_radius)),
    )

    # 国旗外沿的一圈细金线，和金色外框呼应
    d = ImageDraw.Draw(img)
    d.ellipse(box((498.5, 498.5, 657.5, 657.5)),
              outline=(255, 238, 184, 170), width=px(1.2))

    return img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def frame_two() -> Image.Image:
    """国庆快乐横幅款。"""
    img, gold, _ = base_frame(radius=124, inner_radius=88)

    banner = (80, 522, 640, 650)
    # 横幅投影
    add_glass_shadow(img, banner, 28, blur=8, offset=(0, 6), color=(38, 0, 3, 145))

    # 横幅底
    fill_rounded(img, box(banner), px(28), gradient((C, C), RED_STOPS))
    d = ImageDraw.Draw(img)
    stroke_shape(img, gold, "rounded_rectangle", box(banner), radius=px(28), width=4)
    d.rounded_rectangle(
        box((banner[0] + 6, banner[1] + 6, banner[2] - 6, banner[3] - 6)),
        radius=px(23), outline=(255, 240, 194, 70), width=px(1.2),
    )

    # 两端小菱形
    for x in (104, 616):
        draw_diamond(img, x, 586, 8, gold)

    cn_font = font(FONT_CALLIGRAPHY, 64)
    fill_text(img, (360, 575), "国庆快乐!", cn_font, gold, anchor="mm", stroke=0.8)

    sub_font = font(FONT_LATIN, 15)
    fill_text(img, (360, 623), "NATIONAL  DAY", sub_font, IVORY, anchor="mm")

    # 上下两条小金线
    for y in (542, 632):
        d.line((box((128, y, 592, y))[0], px(y), box((128, y, 592, y))[2], px(y)),
               fill=(255, 231, 166, 80), width=px(1))

    return img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def frame_three() -> Image.Image:
    """方形国旗星章款。"""
    img, gold, _ = base_frame(radius=124, inner_radius=88)

    badge = (492, 492, 666, 666)
    add_glass_shadow(img, badge, 34, blur=9, offset=(0, 7), color=(40, 0, 3, 135))

    fill_rounded(img, box(badge), px(34), gradient((C, C), RED_STOPS))
    d = ImageDraw.Draw(img)
    stroke_shape(img, gold, "rounded_rectangle", box(badge), radius=px(34), width=5)
    d.rounded_rectangle(box((500, 500, 658, 658)), radius=px(27),
                        outline=(255, 240, 194, 75), width=px(1.3))

    # 真实国旗：轻微飘动的旗面 + 金色旗杆
    flag_box = (525, 520, 625, 587)
    flag_w, flag_h = px(flag_box[2] - flag_box[0]), px(flag_box[3] - flag_box[1])
    flag = waving_flag((flag_w, flag_h), amplitude=px(4.2))

    # 旗面投影
    shadow_mask = flag.getchannel("A").filter(ImageFilter.GaussianBlur(px(3)))
    shadow = Image.new("RGBA", (C, C), (0, 0, 0, 0))
    shadow.paste((38, 0, 3, 150),
                 (px(flag_box[0] + 2.4), px(flag_box[1] + 3.4)), shadow_mask)
    img.alpha_composite(shadow)

    # 旗杆与高光（在旗面后方，略向旗面靠拢以消除缝隙）
    fill_shape(img, gold, "line", (px(524.2), px(512), px(524.2), px(610)), width=px(4.5))
    fill_shape(img, (255, 244, 206, 150),
               "line", (px(523.4), px(514), px(523.4), px(608)), width=px(1.2))

    # 金色描边，让旗面从红色底上分离出来
    alpha = flag.getchannel("A")
    rim = ImageChops.subtract(alpha.filter(ImageFilter.MaxFilter(7)), alpha)
    rim_layer = Image.new("RGBA", (C, C), (0, 0, 0, 0))
    rim_layer.paste((255, 238, 184, 165),
                    (px(flag_box[0]), px(flag_box[1])), rim)
    img.alpha_composite(rim_layer)
    img.alpha_composite(flag, (px(flag_box[0]), px(flag_box[1])))

    # 旗杆顶端
    fill_shape(img, IVORY, "ellipse", box((517.7, 505, 530.7, 518)))

    # 星章下沿的“国庆”小字
    label_font = font(FONT_CALLIGRAPHY, 24)
    fill_text(img, (579, 632), "国庆", label_font, gold, anchor="mm", stroke=0.3)

    return img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def frame_four() -> Image.Image:
    """金色 70 华诞款。"""
    img = Image.new("RGBA", (C, C), (0, 0, 0, 0))
    gold = gradient((C, C), GOLD_STOPS)
    red = gradient((C, C), RED_STOPS)

    outer = box((24, 24, 696, 696))
    inner = box((70, 70, 650, 650))
    r, ir = px(112), px(84)

    img.alpha_composite(ring_shadow(
        (C, C), outer, inner, r, ir,
        blur=px(14), offset=(0, px(9)), color=(40, 0, 3, 130),
    ))

    # 更华丽的多层金边
    fill_rounded(img, outer, r, gold)
    fill_rounded(img, box((30, 30, 690, 690)), px(108),
                 gradient((C, C), RED_STOPS))
    fill_rounded(img, box((39, 39, 681, 681)), px(101), gold)
    fill_rounded(img, box((48, 48, 672, 672)), px(94), red)
    cut_rounded(img, inner, ir)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box((63, 63, 657, 657)), radius=px(90),
                        outline=IVORY, width=px(3.5))
    d.rounded_rectangle(box((70.5, 70.5, 649.5, 649.5)), radius=px(83),
                        outline=(255, 242, 199, 85), width=px(1.2))

    img.alpha_composite(inner_shadow((C, C), inner, ir, strength=46))

    # 边框上的金色铆钉 / 小菱形
    for p in ((360, 39), (360, 681), (39, 360), (681, 360)):
        draw_diamond(img, p[0], p[1], 7.5, IVORY)

    # 70 数字：阴影 + 金渐变
    num_font = font(FONT_LATIN_BOLD, 150)
    shadow = text_mask((C, C), (636 + 4, 634 + 6), "70", num_font,
                       anchor="rs", stroke=4)
    shadow = shadow.filter(ImageFilter.GaussianBlur(px(4)))
    dark = Image.new("RGBA", (C, C), (55, 0, 3, 175))
    img.alpha_composite(Image.composite(dark, Image.new("RGBA", (C, C), (0, 0, 0, 0)), shadow))

    fill_text(img, (636, 634), "70", num_font, gold, anchor="rs", stroke=3.2)

    # 数字周围的星点
    for x, y, rr, alpha in ((492, 548, 6, 190), (470, 596, 4, 150),
                            (618, 470, 4.5, 160), (648, 522, 3, 130)):
        star_layer = Image.new("RGBA", (C, C), (0, 0, 0, 0))
        draw_star(star_layer, x, y, rr, (255, 238, 183, alpha))
        img.alpha_composite(star_layer)

    return img.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


# ----------------------------------------------------------------------------
# 入口
# ----------------------------------------------------------------------------


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    frames = [frame_one, frame_two, frame_three, frame_four]
    outputs: list[Path] = []
    for i, func in enumerate(frames, start=1):
        out = OUT_DIR / f"frame-{i}.png"
        img = func()
        img.save(out, "PNG", optimize=True)
        img.resize((160, 160), Image.Resampling.LANCZOS).save(
            OUT_DIR / f"thumb-{i}.png", "PNG", optimize=True,
        )
        outputs.append(out)
        alpha = img.getchannel("A")
        print(f"[OK] {out.relative_to(ROOT)}  size={img.size}  alpha_bbox={alpha.getbbox()}")

    # 将四张成品内嵌为 data URI，保证 file:// 直接打开时 Canvas 也能导出
    entries = []
    for out in outputs:
        encoded = base64.b64encode(out.read_bytes()).decode("ascii")
        entries.append(f'  "data:image/png;base64,{encoded}"')
    bundle = (
        "/* 自动生成，请勿手动修改。源文件位于 assets/frames/。 */\n"
        "window.FRAME_DATA = [\n" + ",\n".join(entries) + "\n];\n"
    )
    bundle_path = ROOT / "assets" / "frames-data.js"
    bundle_path.write_text(bundle, encoding="utf-8")
    print(f"[OK] {bundle_path.relative_to(ROOT)}  {bundle_path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
