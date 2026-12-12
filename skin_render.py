# -*- coding: utf-8 -*-
"""Minecraft 皮肤 3D 预览。

不依赖外部渲染器：把 64x64 皮肤按身体部位拆成贴图立方体，
用正交投影 + Y 轴旋转画到 Qt 画布上。支持经典 4px 手臂和 slim 3px 手臂。
"""
import base64
import math
from functools import lru_cache

from PySide6.QtCore import Qt, QPointF, QRectF, QSize, Signal
from PySide6.QtGui import (QColor, QImage, QPainter, QPixmap,
                           QPolygonF, QTransform)
from PySide6.QtWidgets import QWidget

from skin_catalog import SKINS, CAPES


@lru_cache(maxsize=64)
def skin_image(skin_id):
    """按内置皮肤 id 取 QImage（缓存，避免每次重绘都解码 PNG）。"""
    for s in SKINS:
        if s["id"] == skin_id:
            img = QImage()
            img.loadFromData(base64.b64decode(s["png"]), "PNG")
            return img.convertToFormat(QImage.Format_ARGB32)
    return QImage()


@lru_cache(maxsize=64)
def cape_image(cape_id):
    """按披风 id 取 QImage（64x32 经典披风纹理）。"""
    if not cape_id:
        return QImage()
    for c in CAPES:
        if c["id"] == cape_id:
            img = QImage()
            img.loadFromData(base64.b64decode(c["png"]), "PNG")
            return img.convertToFormat(QImage.Format_ARGB32)
    return QImage()


def cape_info(cape_id):
    for c in CAPES:
        if c.get("id") == cape_id:
            return c
    return None


def cape_png_b64(cape_id):
    """给后端存盘用：返回披风 PNG 的 base64（内置素材）。"""
    info = cape_info(cape_id)
    return (info or {}).get("png", "")


def skin_info(skin_id):
    for s in SKINS:
        if s.get("id") == skin_id:
            return s
    return None


def _uv_rects(su, sv, w, h, d, tu, tv):
    """由侧面/顶面起点生成六个面的 UV 区域。"""
    return {
        "right": (su, sv, d, h),
        "front": (su + d, sv, w, h),
        "left": (su + d + w, sv, d, h),
        "back": (su + d + w + d, sv, w, h),
        "top": (tu, tv, w, d),
    }


def _part(x0, y0, z0, w, h, d, uv, expand=0.0):
    return ((x0 - expand, y0 - expand, z0 - expand,
             x0 + w + expand, y0 + h + expand, z0 + d + expand), uv)


def _body_parts(slim=False):
    """返回 [(box, uv, outer_uv_or_None), ...]，坐标单位为像素/4。"""
    aw = 3 if slim else 4
    parts = []

    # 头
    head = _uv_rects(0, 8, 8, 8, 8, 8, 0)
    head_out = _uv_rects(32, 8, 8, 8, 8, 32, 0)
    parts.append(_part(-4, -24, -4, 8, 8, 8, head))
    parts.append(_part(-4, -24, -4, 8, 8, 8, head_out, 0.13))

    # 身体
    body = _uv_rects(16, 20, 8, 12, 4, 20, 16)
    body_out = _uv_rects(16, 36, 8, 12, 4, 20, 32)
    parts.append(_part(-4, -16, -2, 8, 12, 4, body))
    parts.append(_part(-4, -16, -2, 8, 12, 4, body_out, 0.13))

    # 右臂 / 左臂
    ra = _uv_rects(40, 20, aw, 12, 4, 44, 16)
    la = _uv_rects(32, 20, aw, 12, 4, 36, 16)
    ra_out = _uv_rects(40, 36, aw, 12, 4, 44, 32)
    la_out = _uv_rects(32, 36, aw, 12, 4, 36, 32)
    parts.append(_part(4, -16, -2, aw, 12, 4, ra))
    parts.append(_part(-4 - aw, -16, -2, aw, 12, 4, la))
    parts.append(_part(4, -16, -2, aw, 12, 4, ra_out, 0.13))
    parts.append(_part(-4 - aw, -16, -2, aw, 12, 4, la_out, 0.13))

    # 右腿 / 左腿
    rl = _uv_rects(0, 20, 4, 12, 4, 4, 16)
    ll = _uv_rects(16, 52, 4, 12, 4, 20, 52)
    rl_out = _uv_rects(0, 36, 4, 12, 4, 4, 32)
    ll_out = _uv_rects(0, 52, 4, 12, 4, 4, 52)
    parts.append(_part(0, -4, -2, 4, 12, 4, rl))
    parts.append(_part(-4, -4, -2, 4, 12, 4, ll))
    parts.append(_part(0, -4, -2, 4, 12, 4, rl_out, 0.13))
    parts.append(_part(-4, -4, -2, 4, 12, 4, ll_out, 0.13))
    return parts


def _face_geometry(box, face, uv):
    x0, y0, z0, x1, y1, z1 = box
    u0, v0, uw, uh = uv
    if face == "front":
        pts = [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        normal = (0, 0, 1)
        shade = None
    elif face == "back":
        pts = [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)]
        normal = (0, 0, -1)
        shade = QColor(0, 0, 0, 26)
    elif face == "right":
        pts = [(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)]
        normal = (1, 0, 0)
        shade = QColor(0, 0, 0, 34)
    elif face == "left":
        pts = [(x0, y0, z1), (x0, y0, z0), (x0, y1, z0), (x0, y1, z1)]
        normal = (-1, 0, 0)
        shade = QColor(0, 0, 0, 20)
    else:  # top
        pts = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)]
        normal = (0, -1, 0)
        shade = QColor(255, 255, 255, 22)
    return pts, normal, shade


def _rot(pt, ang):
    x, y, z = pt
    c, s = math.cos(ang), math.sin(ang)
    return x * c + z * s, y, -x * s + z * c


def render_skin(img, angle_deg=35.0, size=(120, 180), slim=False, cape_img=None):
    """把皮肤渲染成透明背景的 QPixmap。cape_img 为 64x32 披风纹理（可选）。"""
    if isinstance(size, QSize):
        w, h = size.width(), size.height()
    else:
        w, h = size
    pm = QPixmap(max(8, w), max(8, h))
    pm.fill(Qt.transparent)
    if img is None or img.isNull():
        return pm

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setRenderHint(QPainter.SmoothPixmapTransform, False)
    p.setPen(Qt.NoPen)

    ang = math.radians(angle_deg)
    scale = min(w / 25.0, h / 44.0)
    cx = w / 2.0
    cy = h * 0.12 + 24.0 * scale

    # 地面阴影
    foot = _rot((0, 8, 0), ang)
    fx = cx + foot[0] * scale
    fy = cy + foot[1] * scale - foot[2] * scale * 0.32
    shadow = QColor(38, 46, 52, 38)
    p.setBrush(shadow)
    p.drawEllipse(QRectF(fx - 8 * scale, fy - 1.7 * scale,
                         16 * scale, 3.4 * scale))

    faces = []
    for box, uvset in _body_parts(slim):
        for face in ("back", "left", "right", "front", "top"):
            pts3, normal, shade = _face_geometry(box, face, uvset[face])
            nr = _rot(normal, ang)
            if face != "top" and nr[2] <= 0.0001:
                continue
            pts2 = []
            depth = 0.0
            for pt in pts3:
                xr, yr, zr = _rot(pt, ang)
                pts2.append(QPointF(cx + xr * scale,
                                    cy + yr * scale - zr * scale * 0.32))
                depth += zr
            faces.append((depth / 4.0, uvset[face], pts2, shade, img))

    # 披风：挂在身体背后的一块布。64x32 纹理里 u=16..31 是背面主图，
    # u=0..15 是正面；这里用背面图，左右两侧补窄边，形成有厚度的披风。
    if cape_img is not None and not cape_img.isNull():
        # 布片顶点（单位像素/4）：肩部窄、下摆略宽，z 在身体背后
        cape_quads = [
            # (四个 3D 点, uv) —— 肩部窄、下摆外扩，转动时有点飘动感
            ([(-5, -16, -3.2), (5, -16, -3.2), (6, 10, -4.6), (-6, 10, -4.6)],
             (16, 0, 16, 16)),          # 背面主图
            ([(-5, -16, -3.0), (-5, -16, -3.2), (-6, 10, -4.6), (-6, 10, -4.4)],
             (16, 0, 1, 16)),           # 左侧窄边
            ([(5, -16, -3.2), (5, -16, -3.0), (6, 10, -4.4), (6, 10, -4.6)],
             (31, 0, 1, 16)),           # 右侧窄边
        ]
        for pts3, uv in cape_quads:
            nr = _rot((0, 0, -1), ang)
            if nr[2] <= 0.0001:   # 转到正面时披风被身体挡住，不画
                continue
            pts2 = []
            depth = 0.0
            for pt in pts3:
                xr, yr, zr = _rot(pt, ang)
                pts2.append(QPointF(cx + xr * scale,
                                    cy + yr * scale - zr * scale * 0.32))
                depth += zr
            faces.append((depth / 4.0 - 0.3, uv, pts2,
                          QColor(0, 0, 0, 18), cape_img))

    # 远的先画，近的后画
    faces.sort(key=lambda x: x[0])
    for _depth, uv, pts, shade, face_img in faces:
        u0, v0, uw, uh = uv
        p0, p1, p3 = pts[0], pts[1], pts[3]
        a = (p1.x() - p0.x()) / uw
        b = (p1.y() - p0.y()) / uw
        c = (p3.x() - p0.x()) / uh
        d = (p3.y() - p0.y()) / uh
        e = p0.x() - a * u0 - c * v0
        f = p0.y() - b * u0 - d * v0
        poly = QPolygonF(pts)
        p.save()
        p.setTransform(QTransform(a, b, c, d, e, f), True)
        p.setClipRect(QRectF(u0 + 0.05, v0 + 0.05, uw - 0.1, uh - 0.1))
        p.drawImage(QRectF(0, 0, face_img.width(), face_img.height()), face_img)
        p.restore()
        if shade is not None:
            p.setBrush(shade)
            p.drawPolygon(poly)

    p.end()
    return pm


@lru_cache(maxsize=128)
def skin_thumbnail(skin_id, w=116, h=138):
    """皮肤卡片用的固定角度缩略图（带该皮肤自带的披风）。"""
    info = skin_info(skin_id) or {}
    return render_skin(skin_image(skin_id), -35.0, (w, h),
                       info.get("model") == "slim", cape_image(info.get("cape")))


class SkinPreviewWidget(QWidget):
    """左侧大预览：按住拖动旋转。"""

    angleChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._angle = 35.0
        self._image = QImage()
        self._cape = QImage()
        self._slim = False
        self._last_x = None
        self.setCursor(Qt.OpenHandCursor)
        self.setMinimumSize(150, 220)

    def set_skin(self, image, slim=False, cape=None):
        self._image = image if image is not None else QImage()
        self._slim = bool(slim)
        self._cape = cape if cape is not None else QImage()
        self.update()

    def set_angle(self, value):
        self._angle = float(value) % 360.0
        self.update()
        self.angleChanged.emit(self._angle)

    def mousePressEvent(self, e):
        self._last_x = e.position().x()
        self.setCursor(Qt.ClosedHandCursor)
        e.accept()

    def mouseMoveEvent(self, e):
        if self._last_x is None:
            return
        dx = e.position().x() - self._last_x
        self._last_x = e.position().x()
        self.set_angle(self._angle + dx * 0.8)
        e.accept()

    def mouseReleaseEvent(self, e):
        self._last_x = None
        self.setCursor(Qt.OpenHandCursor)
        e.accept()

    def paintEvent(self, _e):
        p = QPainter(self)
        pm = render_skin(self._image, self._angle, self.size(), self._slim, self._cape)
        p.drawPixmap(0, 0, pm)
        p.end()
