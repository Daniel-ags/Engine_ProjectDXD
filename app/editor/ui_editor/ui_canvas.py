from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QTransform, QWheelEvent
from PyQt5.QtWidgets import QGraphicsScene, QGraphicsView, QWidget

from app import constants
from app.data.database.database import DB, Database
from app.data.database.ui_screens import UIElementPrefab, UIScreenPrefab
from app.data.resources.resources import RESOURCES, Resources
from app.editor import utilities as editor_utils
from app.editor.ui_editor import ui_assets
from app.engine.ui.context import UIContext
from app.engine.ui.layout import ResolvedLayout, ResolvedNode
from app.engine.ui.renderer import RenderResult, UIRenderer
from app.engine.ui.viewport import Rect, UIViewport, make_centered_map_viewport, make_viewport

RESOLUTION_PRESETS: List[Tuple[str, Optional[Tuple[int, int]]]] = [
    ('Engine Current', None),
    ('240 × 160 (GBA 3:2)', (240, 160)),
    ('384 × 240 (DXD 16:10)', (384, 240)),
    ('426 × 240 (16:9)', (426, 240)),
    ('480 × 270 (16:9)', (480, 270)),
    ('640 × 360 (16:9)', (640, 360)),
]

_HANDLES = ('tl', 't', 'tr', 'r', 'br', 'b', 'bl', 'l')
_HANDLE_RADIUS_VIEW_PX = 4.0


def _make_checker_brush() -> QBrush:
    pix = QPixmap(16, 16)
    pix.fill(QColor(48, 50, 56))
    painter = QPainter(pix)
    painter.fillRect(0, 0, 8, 8, QColor(62, 65, 72))
    painter.fillRect(8, 8, 8, 8, QColor(62, 65, 72))
    painter.end()
    return QBrush(pix)


def _handle_points(rect: Rect) -> Dict[str, Tuple[float, float]]:
    x, y, w, h = rect
    mx = x + w / 2.0
    my = y + h / 2.0
    return {
        'tl': (x, y),
        't': (mx, y),
        'tr': (x + w, y),
        'r': (x + w, my),
        'br': (x + w, y + h),
        'b': (mx, y + h),
        'bl': (x, y + h),
        'l': (x, my),
    }


def _anchor_point(rect: Rect, h_align: str, v_align: str) -> Tuple[float, float]:
    x, y, w, h = rect
    if h_align == 'right':
        ax = x + w
    elif h_align in ('center', 'stretch'):
        ax = x + w / 2.0
    else:
        ax = float(x)
    if v_align == 'bottom':
        ay = y + h
    elif v_align in ('center', 'stretch'):
        ay = y + h / 2.0
    else:
        ay = float(y)
    return (ax, ay)


class UICanvasView(QGraphicsView):
    """Pixel-perfect PyQt5 preview and direct-manipulation canvas backed by UIRenderer."""

    element_selected = pyqtSignal(object)  # Optional[str]
    geometry_changed = pyqtSignal()
    edit_committed = pyqtSignal(str)
    delete_requested = pyqtSignal()
    cursor_moved = pyqtSignal(int, int)

    def __init__(self, db: Database = DB, resources: Resources = RESOURCES, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._db = db
        self._res = resources
        self._renderer = UIRenderer()
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setBackgroundBrush(QBrush(QColor(26, 28, 32)))
        self.setRenderHint(QPainter.Antialiasing, False)
        self.setRenderHint(QPainter.SmoothPixmapTransform, False)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAlignment(Qt.AlignCenter)

        self._checker = _make_checker_brush()
        self.zoom: int = 3
        self.grid_step: int = 0
        self.snap_to_grid: bool = False
        self.show_guides: bool = True
        self.bg_mode: str = 'checker'  # 'checker', 'dark', 'panorama'
        self.bg_panorama_nid: str = ''
        self._bg_panorama_pix: Optional[Tuple[str, QPixmap]] = None

        self.preview_width: int = constants.WINWIDTH
        self.preview_height: int = constants.WINHEIGHT
        self.use_engine_resolution: bool = True
        self.simulate_small_map: bool = False
        self.small_map_tiles: Tuple[int, int] = (15, 10)

        self.screen: Optional[UIScreenPrefab] = None
        self.selected_nid: Optional[str] = None
        self.context: UIContext = UIContext()
        self.last_result: Optional[RenderResult] = None
        self._rendered_pixmap: QPixmap = QPixmap()

        # Drag / resize transient state (only committed on mouseReleaseEvent).
        self._drag_mode: Optional[str] = None  # 'move' or handle key
        self._drag_is_screen: bool = False
        self._drag_start_scene: Optional[QPointF] = None
        self._drag_orig: Optional[Tuple[int, int, int, int, int, int]] = None
        self._drag_modified: bool = False
        self._drag_parent_rect: Rect = (0, 0, constants.WINWIDTH, constants.WINHEIGHT)

        self._apply_zoom()
        self._update_scene_rect()

    def current_viewport(self) -> UIViewport:
        w = constants.WINWIDTH if self.use_engine_resolution else self.preview_width
        h = constants.WINHEIGHT if self.use_engine_resolution else self.preview_height
        if self.simulate_small_map:
            return make_centered_map_viewport(w, h, self.small_map_tiles[0], self.small_map_tiles[1])
        return make_viewport(w, h)

    def _update_scene_rect(self) -> None:
        w, h = self.current_viewport().size
        pad = 24
        self._scene.setSceneRect(-pad, -pad, w + pad * 2, h + pad * 2)

    def set_zoom(self, zoom: int) -> None:
        self.zoom = max(1, min(8, int(zoom)))
        self._apply_zoom()

    def _apply_zoom(self) -> None:
        self.setTransform(QTransform.fromScale(self.zoom, self.zoom))
        self.viewport().update()

    def set_preview_resolution(self, size: Optional[Tuple[int, int]]) -> None:
        if size is None:
            self.use_engine_resolution = True
            self.preview_width = constants.WINWIDTH
            self.preview_height = constants.WINHEIGHT
        else:
            self.use_engine_resolution = False
            self.preview_width = max(32, int(size[0]))
            self.preview_height = max(32, int(size[1]))
        self._update_scene_rect()
        self.refresh_preview()

    def set_screen(self, screen: Optional[UIScreenPrefab], selected_nid: Optional[str] = None) -> None:
        self.screen = screen
        self.selected_nid = selected_nid
        self._drag_mode = None
        self.refresh_preview()

    def set_selected_nid(self, nid: Optional[str]) -> None:
        if self.selected_nid != nid:
            self.selected_nid = nid
            self.viewport().update()

    def set_context(self, ctx: UIContext) -> None:
        self.context = ctx
        self.refresh_preview()

    def set_bg_panorama(self, nid: str) -> None:
        self.bg_panorama_nid = nid
        self._bg_panorama_pix = None
        self.viewport().update()

    def clear_renderer_cache(self) -> None:
        self._renderer.clear_cache()

    def refresh_preview(self) -> Optional[RenderResult]:
        self._update_scene_rect()
        if self.screen is None:
            self.last_result = None
            self._rendered_pixmap = QPixmap()
            self.viewport().update()
            return None
        ui_assets.ensure_preview_assets(self._res)
        vp = self.current_viewport()
        self.last_result = self._renderer.render_screen(
            self.screen,
            self.context,
            viewport=vp,
            db=self._db,
            resources=self._res,
            use_cache=False,
            show_placeholders=True,
        )
        self._rendered_pixmap = editor_utils.surface_to_pixmap(self.last_result.surface)
        self.viewport().update()
        return self.last_result

    def _get_bg_panorama_pixmap(self) -> Optional[QPixmap]:
        if self.bg_mode != 'panorama' or not self.bg_panorama_nid:
            return None
        if self._bg_panorama_pix and self._bg_panorama_pix[0] == self.bg_panorama_nid:
            return self._bg_panorama_pix[1]
        pano = self._res.panoramas.get(self.bg_panorama_nid)
        if not pano:
            return None
        path = getattr(pano, 'full_path', None)
        if (not path or not os.path.isfile(path)) and hasattr(pano, 'get_all_paths'):
            paths = pano.get_all_paths()
            path = paths[0] if paths else None
        if path and os.path.isfile(path):
            pix = QPixmap(path)
            if not pix.isNull():
                self._bg_panorama_pix = (self.bg_panorama_nid, pix)
                return pix
        return None

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        super().drawBackground(painter, rect)
        vp = self.current_viewport()
        sw, sh = vp.size
        screen_qrect = QRectF(0, 0, sw, sh)

        # Canvas backdrop
        if self.bg_mode == 'dark':
            painter.fillRect(screen_qrect, QColor(18, 20, 24))
        elif self.bg_mode == 'panorama':
            painter.fillRect(screen_qrect, QColor(18, 20, 24))
            pano_pix = self._get_bg_panorama_pixmap()
            if pano_pix is not None:
                painter.drawPixmap(0, 0, sw, sh, pano_pix)
        else:
            painter.fillRect(screen_qrect, self._checker)

        # Simulated small-map letterbox/pillarbox overlay
        if self.simulate_small_map and vp.map_rect != vp.screen_rect:
            mx, my, mw, mh = vp.map_rect
            shade = QColor(0, 0, 0, 145)
            if mx > 0:
                painter.fillRect(QRectF(0, 0, mx, sh), shade)
            if mx + mw < sw:
                painter.fillRect(QRectF(mx + mw, 0, sw - (mx + mw), sh), shade)
            if my > 0:
                painter.fillRect(QRectF(mx, 0, mw, my), shade)
            if my + mh < sh:
                painter.fillRect(QRectF(mx, my + mh, mw, sh - (my + mh)), shade)

        # Rendered UI screen surface
        if self.last_result is not None and not self._rendered_pixmap.isNull():
            sx, sy, _, _ = self.last_result.layout.screen_rect
            painter.drawPixmap(sx, sy, self._rendered_pixmap)

        # Optional pixel grid
        if self.grid_step > 0:
            grid_pen = QPen(QColor(255, 255, 255, 34 if self.grid_step >= 8 else 20))
            grid_pen.setCosmetic(True)
            painter.setPen(grid_pen)
            for gx in range(self.grid_step, sw, self.grid_step):
                painter.drawLine(gx, 0, gx, sh)
            for gy in range(self.grid_step, sh, self.grid_step):
                painter.drawLine(0, gy, sw, gy)

        # Viewport guides & outer screen frame
        border_pen = QPen(QColor(150, 158, 175))
        border_pen.setCosmetic(True)
        painter.setPen(border_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(screen_qrect)

        if self.show_guides:
            if vp.map_rect != vp.screen_rect:
                mx, my, mw, mh = vp.map_rect
                mp_pen = QPen(QColor(80, 220, 255, 190))
                mp_pen.setStyle(Qt.DashLine)
                mp_pen.setCosmetic(True)
                painter.setPen(mp_pen)
                painter.drawRect(QRectF(mx, my, mw, mh))
            if vp.safe_rect != vp.screen_rect:
                rx, ry, rw, rh = vp.safe_rect
                sf_pen = QPen(QColor(255, 196, 80, 170))
                sf_pen.setStyle(Qt.DotLine)
                sf_pen.setCosmetic(True)
                painter.setPen(sf_pen)
                painter.drawRect(QRectF(rx, ry, rw, rh))

        if self.screen is None:
            painter.save()
            painter.resetTransform()
            painter.setPen(QColor(180, 185, 195))
            painter.drawText(
                self.viewport().rect(),
                Qt.AlignCenter,
                "Create a UI screen or click 'Customize Built-in' to begin.",
            )
            painter.restore()
            return

        if self.last_result is None:
            return
        layout = self.last_result.layout

        # Error outlines
        if self.last_result.errors:
            err_pen = QPen(QColor(255, 70, 70))
            err_pen.setCosmetic(True)
            err_pen.setWidth(2)
            painter.setPen(err_pen)
            painter.setBrush(Qt.NoBrush)
            for err_nid in self.last_result.errors:
                er = layout.rect_in_viewport(err_nid)
                if er is not None:
                    painter.drawRect(QRectF(*er))

        # Screen box outline
        sr = layout.screen_rect
        scr_pen = QPen(QColor(255, 220, 90) if self.selected_nid is None else QColor(220, 220, 220, 140))
        scr_pen.setCosmetic(True)
        scr_pen.setStyle(Qt.SolidLine if self.selected_nid is None else Qt.DashLine)
        painter.setPen(scr_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(QRectF(*sr))

        # Selected element outline, anchor guide, and resize handles
        if self.selected_nid is not None:
            sel_rect = layout.rect_in_viewport(self.selected_nid)
            elem = self.screen.find_element(self.selected_nid)
            is_repeater_clone = False
            if sel_rect is None and elem is not None:
                first_clone = next(
                    (k for k, v in self.last_result.template_nid_map.items() if v == self.selected_nid),
                    None,
                )
                if first_clone is not None:
                    sel_rect = layout.rect_in_viewport(first_clone)
                    is_repeater_clone = True
            if sel_rect is not None and elem is not None:
                if self.show_guides and not is_repeater_clone:
                    parent_rect = self._parent_viewport_rect(self.selected_nid, layout)
                    p_anchor = _anchor_point(parent_rect, elem.h_align, elem.v_align)
                    e_anchor = _anchor_point(sel_rect, elem.h_align, elem.v_align)
                    a_pen = QPen(QColor(110, 235, 140, 200))
                    a_pen.setStyle(Qt.DotLine)
                    a_pen.setCosmetic(True)
                    painter.setPen(a_pen)
                    painter.drawLine(QPointF(*p_anchor), QPointF(*e_anchor))
                    hr = 2.5 / self.zoom
                    painter.setBrush(QBrush(QColor(110, 235, 140)))
                    painter.drawEllipse(QPointF(*p_anchor), hr, hr)

                if elem.element_type == 'repeater':
                    sel_pen = QPen(QColor(135, 165, 255))
                    sel_pen.setStyle(Qt.DashLine)
                else:
                    sel_pen = QPen(QColor(255, 220, 80))
                sel_pen.setCosmetic(True)
                painter.setPen(sel_pen)
                painter.setBrush(Qt.NoBrush)
                painter.drawRect(QRectF(*sel_rect))
                if not is_repeater_clone:
                    self._draw_handles(painter, sel_rect)

    def _draw_handles(self, painter: QPainter, rect: Rect) -> None:
        r = _HANDLE_RADIUS_VIEW_PX / self.zoom
        pen = QPen(QColor(30, 30, 30))
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(QBrush(QColor(255, 230, 100)))
        for hx, hy in _handle_points(rect).values():
            painter.drawRect(QRectF(hx - r, hy - r, r * 2, r * 2))

    def _parent_viewport_rect(self, nid: str, layout: ResolvedLayout) -> Rect:
        if self.screen is None:
            return layout.screen_rect
        info = self.screen.find_parent_and_index(nid)
        if info is not None and info[0] is not None:
            p_node = layout.by_nid.get(info[0].nid)
            if p_node is not None:
                sx, sy, _, _ = layout.screen_rect
                cx, cy, cw, ch = p_node.content_rect
                return (sx + cx, sy + cy, cw, ch)
        sx, sy, sw, sh = layout.screen_rect
        return (sx + self.screen.pad_x, sy + self.screen.pad_y, max(0, sw - 2 * self.screen.pad_x), max(0, sh - 2 * self.screen.pad_y))

    def _hit_handle(self, pos: QPointF, rect: Rect) -> Optional[str]:
        tol = (_HANDLE_RADIUS_VIEW_PX + 2.0) / self.zoom
        for key, (hx, hy) in _handle_points(rect).items():
            if abs(pos.x() - hx) <= tol and abs(pos.y() - hy) <= tol:
                return key
        return None

    def _hit_test_element(self, pos: QPointF) -> Optional[str]:
        if self.last_result is None:
            return None
        layout = self.last_result.layout
        sx, sy, _, _ = layout.screen_rect
        lx = pos.x() - sx
        ly = pos.y() - sy

        def _visit(nodes: List[ResolvedNode]) -> Optional[str]:
            for node in reversed(nodes):
                child_hit = _visit(node.children)
                if child_hit is not None:
                    return child_hit
                nx, ny, nw, nh = node.rect
                if node.element.element_type == 'group':
                    continue
                if nx <= lx <= nx + nw and ny <= ly <= ny + nh:
                    return node.element.nid
            return None

        hit = _visit(layout.nodes)
        if hit is not None:
            return self.last_result.template_nid_map.get(hit, hit)
        return None

    def _snap(self, val: int) -> int:
        if self.snap_to_grid and self.grid_step > 0:
            return int(round(val / self.grid_step) * self.grid_step)
        return int(val)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        super().mousePressEvent(event)
        if event.button() != Qt.LeftButton or self.screen is None or self.last_result is None:
            return
        scene_pos = self.mapToScene(event.pos())
        layout = self.last_result.layout

        # Check resize handles of the currently selected element first.
        if self.selected_nid is not None:
            sel_rect = layout.rect_in_viewport(self.selected_nid)
            elem = self.screen.find_element(self.selected_nid)
            if sel_rect is not None and elem is not None:
                handle = self._hit_handle(scene_pos, sel_rect)
                if handle is not None:
                    self._start_drag(handle, elem, is_screen=False, pos=scene_pos,
                                     parent_rect=self._parent_viewport_rect(elem.nid, layout))
                    return

        hit_nid = self._hit_test_element(scene_pos)
        if hit_nid != self.selected_nid:
            self.selected_nid = hit_nid
            self.element_selected.emit(hit_nid)
            self.viewport().update()

        if hit_nid is not None:
            elem = self.screen.find_element(hit_nid)
            if elem is not None:
                self._start_drag('move', elem, is_screen=False, pos=scene_pos,
                                 parent_rect=self._parent_viewport_rect(elem.nid, layout))
        else:
            sx, sy, sw, sh = layout.screen_rect
            if sx <= scene_pos.x() <= sx + sw and sy <= scene_pos.y() <= sy + sh:
                self._start_drag('move', self.screen, is_screen=True, pos=scene_pos, parent_rect=layout.bounds_rect)

    def _start_drag(self, mode: str, obj, is_screen: bool, pos: QPointF, parent_rect: Rect) -> None:
        self._drag_mode = mode
        self._drag_is_screen = is_screen
        self._drag_start_scene = pos
        self._drag_orig = (obj.x, obj.y, obj.width, obj.height, obj.margin_right, obj.margin_bottom)
        self._drag_modified = False
        self._drag_parent_rect = parent_rect

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        scene_pos = self.mapToScene(event.pos())
        self.cursor_moved.emit(int(scene_pos.x()), int(scene_pos.y()))
        if self._drag_mode is None or self.screen is None or self._drag_start_scene is None or self._drag_orig is None:
            super().mouseMoveEvent(event)
            return

        obj = self.screen if self._drag_is_screen else (
            self.screen.find_element(self.selected_nid) if self.selected_nid else None
        )
        if obj is None:
            return

        raw_dx = int(round(scene_pos.x() - self._drag_start_scene.x()))
        raw_dy = int(round(scene_pos.y() - self._drag_start_scene.y()))
        pos_unit = 'px' if self._drag_is_screen else getattr(obj, 'pos_unit', 'px')
        pw = max(1, self._drag_parent_rect[2])
        ph = max(1, self._drag_parent_rect[3])
        dx = int(round(raw_dx * 100.0 / pw)) if pos_unit == 'percent' else raw_dx
        dy = int(round(raw_dy * 100.0 / ph)) if pos_unit == 'percent' else raw_dy

        ox, oy, ow, oh, omr, omb = self._drag_orig
        before = (obj.x, obj.y, obj.width, obj.height, obj.margin_right, obj.margin_bottom)
        if self._drag_mode == 'move':
            nx = self._snap(ox + dx) if pos_unit == 'px' else ox + dx
            ny = self._snap(oy + dy) if pos_unit == 'px' else oy + dy
            step_x = nx - ox
            step_y = ny - oy
            obj.x = nx
            obj.y = ny
            if obj.h_align == 'stretch':
                obj.margin_right = omr - step_x
            if obj.v_align == 'stretch':
                obj.margin_bottom = omb - step_y
        else:
            mode = self._drag_mode
            if 'l' in mode:
                if obj.h_align == 'stretch':
                    obj.x = self._snap(ox + dx) if pos_unit == 'px' else ox + dx
                elif obj.width_mode == 'px':
                    new_w = max(1, self._snap(ow - raw_dx))
                    delta = ow - new_w
                    obj.width = new_w
                    if obj.h_align == 'left' and pos_unit == 'px':
                        obj.x = ox + delta
            if 'r' in mode:
                if obj.h_align == 'stretch':
                    obj.margin_right = self._snap(omr - dx) if pos_unit == 'px' else omr - dx
                elif obj.width_mode == 'px':
                    obj.width = max(1, self._snap(ow + raw_dx))
                    if obj.h_align == 'right' and pos_unit == 'px':
                        obj.x = ox + (obj.width - ow)
            if 't' in mode:
                if obj.v_align == 'stretch':
                    obj.y = self._snap(oy + dy) if pos_unit == 'px' else oy + dy
                elif obj.height_mode == 'px':
                    new_h = max(1, self._snap(oh - raw_dy))
                    delta = oh - new_h
                    obj.height = new_h
                    if obj.v_align == 'top' and pos_unit == 'px':
                        obj.y = oy + delta
            if 'b' in mode:
                if obj.v_align == 'stretch':
                    obj.margin_bottom = self._snap(omb - dy) if pos_unit == 'px' else omb - dy
                elif obj.height_mode == 'px':
                    obj.height = max(1, self._snap(oh + raw_dy))
                    if obj.v_align == 'bottom' and pos_unit == 'px':
                        obj.y = oy + (obj.height - oh)

        after = (obj.x, obj.y, obj.width, obj.height, obj.margin_right, obj.margin_bottom)
        if after != before:
            self._drag_modified = True
            self.refresh_preview()
            self.geometry_changed.emit()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        if self._drag_mode is not None:
            mode = self._drag_mode
            modified = self._drag_modified
            label_target = self.screen.nid if (self._drag_is_screen and self.screen) else (self.selected_nid or 'element')
            self._drag_mode = None
            self._drag_start_scene = None
            self._drag_orig = None
            self._drag_modified = False
            if modified:
                verb = 'Move' if mode == 'move' else 'Resize'
                self.edit_committed.emit(f'{verb} {label_target}')

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.ControlModifier:
            delta = 1 if event.angleDelta().y() > 0 else -1
            self.set_zoom(self.zoom + delta)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.screen is None:
            super().keyPressEvent(event)
            return
        key = event.key()
        if key in (Qt.Key_Delete, Qt.Key_Backspace) and self.selected_nid is not None:
            self.delete_requested.emit()
            event.accept()
            return
        step = (self.grid_step if self.grid_step > 0 else 8) if (event.modifiers() & Qt.ShiftModifier) else 1
        dx, dy = 0, 0
        if key == Qt.Key_Left:
            dx = -step
        elif key == Qt.Key_Right:
            dx = step
        elif key == Qt.Key_Up:
            dy = -step
        elif key == Qt.Key_Down:
            dy = step
        else:
            super().keyPressEvent(event)
            return

        obj = self.screen.find_element(self.selected_nid) if self.selected_nid else self.screen
        if obj is None:
            return
        obj.x += dx
        obj.y += dy
        if obj.h_align == 'stretch':
            obj.margin_right -= dx
        if obj.v_align == 'stretch':
            obj.margin_bottom -= dy
        self.refresh_preview()
        self.geometry_changed.emit()
        self.edit_committed.emit(f'Nudge {obj.nid}')
        event.accept()
