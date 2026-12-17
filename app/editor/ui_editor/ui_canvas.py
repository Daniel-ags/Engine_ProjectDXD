from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from PyQt5.QtCore import QPoint, QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QResizeEvent,
    QTransform,
    QWheelEvent,
)
from PyQt5.QtWidgets import QGraphicsScene, QGraphicsView, QWidget

from app import constants
from app.data.database.database import DB, Database
from app.data.database.ui_screens import ELEMENT_LABELS, UIElementPrefab, UIScreenPrefab
from app.data.resources.resources import RESOURCES, Resources
from app.editor import utilities as editor_utils
from app.editor.ui_editor import ui_assets, ui_slot_previews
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
_HANDLE_CURSORS = {
    'tl': Qt.SizeFDiagCursor,
    'br': Qt.SizeFDiagCursor,
    'tr': Qt.SizeBDiagCursor,
    'bl': Qt.SizeBDiagCursor,
    'l': Qt.SizeHorCursor,
    'r': Qt.SizeHorCursor,
    't': Qt.SizeVerCursor,
    'b': Qt.SizeVerCursor,
}
_HANDLE_RADIUS_VIEW_PX = 4.0
_SMART_SNAP_TOL_PX = 3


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
    element_double_clicked = pyqtSignal(str)
    geometry_changed = pyqtSignal()
    edit_committed = pyqtSignal(str)
    delete_requested = pyqtSignal()
    duplicate_requested = pyqtSignal()
    copy_requested = pyqtSignal()
    paste_requested = pyqtSignal()
    toggle_visible_requested = pyqtSignal()
    fit_requested = pyqtSignal()
    cursor_moved = pyqtSignal(int, int)
    zoom_changed = pyqtSignal(int)
    context_menu_requested = pyqtSignal(object, QPoint)  # (QPointF scene_pos, QPoint global_pos)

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
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)

        self._checker = _make_checker_brush()
        self.zoom: int = 2
        self._auto_fit: bool = True
        self.grid_step: int = 0
        self.snap_to_grid: bool = False
        self.smart_guides: bool = True
        self.show_guides: bool = True
        self.show_placeholders: bool = True
        self.show_help_overlay: bool = False
        self.bg_mode: str = 'checker'  # 'checker', 'dark', 'panorama'
        self.bg_panorama_nid: str = ''
        self._bg_panorama_pix: Optional[Tuple[str, QPixmap]] = None

        self.preview_width: int = constants.WINWIDTH
        self.preview_height: int = constants.WINHEIGHT
        self.use_engine_resolution: bool = True
        self.simulate_small_map: bool = False
        self.small_map_tiles: Tuple[int, int] = (15, 10)

        self.screen: Optional[UIScreenPrefab] = None
        self.preview_shell: Optional[UIScreenPrefab] = None
        self.preview_page: Optional[UIScreenPrefab] = None
        self._shell_pixmap: QPixmap = QPixmap()
        self._shell_origin: Tuple[int, int] = (0, 0)
        self._page_offset: Tuple[int, int] = (0, 0)
        self._page_bounds_override: Optional[Rect] = None

        self.selected_nid: Optional[str] = None
        self.hovered_nid: Optional[str] = None
        self.context: UIContext = UIContext()
        self.last_result: Optional[RenderResult] = None
        self._slot_help_regions: List[Any] = []
        self._rendered_pixmap: QPixmap = QPixmap()

        # Smart guide lines shown actively during drag: ('v'|'h', coord, start, end)
        self._active_guides: List[Tuple[str, float, float, float]] = []

        # Pan state (Space + Drag or Middle Mouse)
        self._space_held: bool = False
        self._panning: bool = False
        self._pan_start_view: Optional[QPoint] = None

        # Drag / resize transient state (only committed on mouseReleaseEvent).
        self._drag_mode: Optional[str] = None  # 'move' or handle key
        self._drag_is_screen: bool = False
        self._drag_start_scene: Optional[QPointF] = None
        self._drag_orig: Optional[Tuple[int, int, int, int, int, int]] = None
        self._drag_orig_vp_rect: Optional[Rect] = None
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
        pad = 36
        self._scene.setSceneRect(-pad, -pad, w + pad * 2, h + pad * 2)

    def fit_to_view(self) -> None:
        """Pick the largest clean integer zoom that fits the preview resolution inside the viewport."""
        self._auto_fit = True
        vw = max(1, self.viewport().width() - 32)
        vh = max(1, self.viewport().height() - 32)
        sw, sh = self.current_viewport().size
        fit_z = max(1, min(6, min(vw // max(1, sw), vh // max(1, sh))))
        self.zoom = int(fit_z)
        self._apply_zoom()
        self.centerOn(sw / 2.0, sh / 2.0)

    def set_zoom(self, zoom: int) -> None:
        self._auto_fit = False
        new_z = max(1, min(8, int(zoom)))
        if new_z != self.zoom:
            self.zoom = new_z
            self._apply_zoom()
            self.zoom_changed.emit(self.zoom)
        else:
            self._apply_zoom()

    def _apply_zoom(self) -> None:
        self.setTransform(QTransform.fromScale(self.zoom, self.zoom))
        self.viewport().update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._auto_fit:
            self.fit_to_view()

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
        if self._auto_fit:
            self.fit_to_view()

    def set_preview_shell(self, shell: Optional[UIScreenPrefab]) -> None:
        if self.preview_shell is not shell:
            self.preview_shell = shell

    def set_preview_page(self, page: Optional[UIScreenPrefab]) -> None:
        if self.preview_page is not page:
            self.preview_page = page

    def set_screen(self, screen: Optional[UIScreenPrefab], selected_nid: Optional[str] = None) -> None:
        self.screen = screen
        self.selected_nid = selected_nid
        self.hovered_nid = None
        self._drag_mode = None
        self._active_guides.clear()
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
        self._shell_pixmap = QPixmap()
        self._shell_origin = (0, 0)
        self._page_offset = (0, 0)
        self._page_bounds_override = None

        if self.screen is None:
            self.last_result = None
            self._rendered_pixmap = QPixmap()
            self.viewport().update()
            return None

        ui_assets.ensure_preview_assets(self._res)
        vp = self.current_viewport()
        render_vp = vp

        # If editing an info_menu_page with an active preview shell, render the shell underneath
        # with live real slot previews (portrait, HP, header, arrows) and mount the page inside `page_content`.
        if (
            self.preview_shell is not None
            and self.screen.target == 'info_menu_page'
            and self.preview_shell is not self.screen
        ):
            try:
                shell_slots = ui_slot_previews.build_preview_slot_renderers(
                    self._db,
                    self._res,
                    self.context,
                    active_page_screen=self.screen,
                    renderer=self._renderer,
                )
                # Suppress page_content inside the backdrop shell so the editable page renders cleanly on top
                shell_slots['page_content'] = lambda _d, _r, _e, _c: None
                shell_res = self._renderer.render_screen(
                    self.preview_shell,
                    self.context,
                    viewport=vp,
                    db=self._db,
                    resources=self._res,
                    use_cache=False,
                    show_placeholders=False,
                    slot_renderers=shell_slots,
                )
                self._shell_pixmap = editor_utils.surface_to_pixmap(shell_res.surface)
                sh_sx, sh_sy, _, _ = shell_res.layout.screen_rect
                self._shell_origin = (sh_sx, sh_sy)
                slot_rect = shell_res.slot_rects.get('page_content')
                if slot_rect is None:
                    # Even if page_content is currently hidden in the shell, resolve its
                    # layout bounds so info_menu_page still previews inside the slot rect.
                    from app.engine.ui.layout import resolve_layout
                    full_layout = resolve_layout(self.preview_shell, vp, visible_fn=lambda _e: True)
                    for node_el in self.preview_shell.iter_elements():
                        if node_el.element_type == 'slot' and getattr(node_el, 'slot_name', '') == 'page_content':
                            p_node = full_layout.by_nid.get(node_el.nid)
                            if p_node is not None:
                                slot_rect = p_node.rect
                                break
                if slot_rect is not None:
                    rx, ry, rw, rh = slot_rect
                    self._page_offset = (sh_sx + rx, sh_sy + ry)
                    render_vp = make_viewport(max(16, rw), max(16, rh))
            except Exception:
                self._shell_pixmap = QPixmap()
                self._page_offset = (0, 0)

        active_page_for_shell = (
            self.preview_page
            if self.screen.target in ('info_menu', 'info_menu_shell')
            else (self.screen if self.screen.target == 'info_menu_page' else None)
        )
        self._slot_help_regions = []
        screen_slots = ui_slot_previews.build_preview_slot_renderers(
            self._db,
            self._res,
            self.context,
            active_page_screen=active_page_for_shell,
            renderer=self._renderer,
            out_help_regions=self._slot_help_regions,
        )
        self.last_result = self._renderer.render_screen(
            self.screen,
            self.context,
            viewport=render_vp,
            db=self._db,
            resources=self._res,
            use_cache=False,
            show_placeholders=self.show_placeholders,
            slot_renderers=screen_slots,
        )
        self._rendered_pixmap = editor_utils.surface_to_pixmap(self.last_result.surface)
        self.viewport().update()
        return self.last_result

    def _to_canvas_rect(self, r: Rect) -> Rect:
        ox, oy = self._page_offset
        return (r[0] + ox, r[1] + oy, r[2], r[3])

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

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------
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

        # Optional parent shell context (for info_menu_page editing)
        if not self._shell_pixmap.isNull():
            painter.drawPixmap(self._shell_origin[0], self._shell_origin[1], self._shell_pixmap)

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
            sx, sy, _, _ = self._to_canvas_rect(self.last_result.layout.screen_rect)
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

        # Viewport frame
        border_pen = QPen(QColor(145, 154, 172))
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
                sf_pen = QPen(QColor(255, 196, 80, 140))
                sf_pen.setStyle(Qt.DotLine)
                sf_pen.setCosmetic(True)
                painter.setPen(sf_pen)
                painter.drawRect(QRectF(rx, ry, rw, rh))

        if self.screen is None:
            painter.save()
            painter.resetTransform()
            painter.setPen(QColor(185, 190, 200))
            painter.drawText(
                self.viewport().rect(),
                Qt.AlignCenter,
                "No UI screen selected.\nCreate a new screen or click 'Templates...' on the left to begin.",
            )
            painter.restore()
            return

        if self.last_result is None:
            return
        layout = self.last_result.layout

        # Subtle optional dashed outline for built-in slots (real visuals stay 100% visible)
        if self.show_placeholders and self.last_result.slot_rects:
            slot_pen = QPen(QColor(80, 225, 220, 145))
            slot_pen.setCosmetic(True)
            slot_pen.setStyle(Qt.DashLine)
            painter.setPen(slot_pen)
            painter.setBrush(Qt.NoBrush)
            sx, sy, _, _ = layout.screen_rect
            for s_rect in self.last_result.slot_rects.values():
                cr = self._to_canvas_rect((sx + s_rect[0], sy + s_rect[1], s_rect[2], s_rect[3]))
                painter.drawRect(QRectF(*cr))

        # Optional Help Regions (R-button tooltip) overlay
        if self.show_help_overlay:
            all_help = list(self.last_result.help_regions_in_viewport())
            if self._slot_help_regions:
                sx, sy, _, _ = layout.screen_rect
                for hr in self._slot_help_regions:
                    hx, hy, hw, hh = hr.rect
                    all_help.append(type(hr)(nid=hr.nid, rect=(sx + hx, sy + hy, hw, hh), text=hr.text))
            if all_help:
                help_pen = QPen(QColor(110, 240, 140, 220))
                help_pen.setCosmetic(True)
                painter.setPen(help_pen)
                painter.setBrush(QBrush(QColor(80, 220, 120, 48)))
                for hr_obj in all_help:
                    cr = self._to_canvas_rect(hr_obj.rect)
                    painter.drawRect(QRectF(*cr))
                # If hovering an element that has a help region, display its evaluated tooltip text
                if self.hovered_nid:
                    for hr_obj in all_help:
                        orig_nid = self.last_result.template_nid_map.get(hr_obj.nid, hr_obj.nid)
                        if hr_obj.nid == self.hovered_nid or orig_nid == self.hovered_nid:
                            preview_txt = hr_obj.text.replace('\n', ' ')
                            if len(preview_txt) > 54:
                                preview_txt = preview_txt[:51] + '...'
                            self._draw_floating_tag(
                                painter, self._to_canvas_rect(hr_obj.rect), f'R: {preview_txt}', QColor(34, 110, 62, 235)
                            )
                            break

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
                    painter.drawRect(QRectF(*self._to_canvas_rect(er)))

        # Screen box outline
        sr = self._to_canvas_rect(layout.screen_rect)
        scr_pen = QPen(QColor(255, 220, 90) if self.selected_nid is None else QColor(220, 220, 220, 110))
        scr_pen.setCosmetic(True)
        scr_pen.setStyle(Qt.SolidLine if self.selected_nid is None else Qt.DashLine)
        painter.setPen(scr_pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(QRectF(*sr))

        # Subtle hover highlight + floating name badge
        if self.hovered_nid and self.hovered_nid != self.selected_nid and self._drag_mode is None:
            h_rect = self._element_canvas_rect(self.hovered_nid, layout)
            if h_rect is not None:
                hov_pen = QPen(QColor(100, 200, 255, 210))
                hov_pen.setCosmetic(True)
                painter.setPen(hov_pen)
                painter.setBrush(Qt.NoBrush)
                painter.drawRect(QRectF(*h_rect))
                h_elem = self.screen.find_element(self.hovered_nid)
                tag_type = ELEMENT_LABELS.get(h_elem.element_type, h_elem.element_type) if h_elem else ''
                self._draw_floating_tag(painter, h_rect, f'{self.hovered_nid} · {tag_type}', QColor(36, 98, 150, 225))

        # Active Smart Alignment Guides (during drag)
        if self._active_guides:
            g_pen = QPen(QColor(255, 70, 185, 220))
            g_pen.setCosmetic(True)
            g_pen.setStyle(Qt.DashLine)
            painter.setPen(g_pen)
            for axis, coord, start, end in self._active_guides:
                if axis == 'v':
                    painter.drawLine(QPointF(coord, start), QPointF(coord, end))
                else:
                    painter.drawLine(QPointF(start, coord), QPointF(end, coord))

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
                c_sel = self._to_canvas_rect(sel_rect)
                if self.show_guides and not is_repeater_clone:
                    parent_rect = self._to_canvas_rect(self._parent_viewport_rect(self.selected_nid, layout))
                    p_anchor = _anchor_point(parent_rect, elem.h_align, elem.v_align)
                    e_anchor = _anchor_point(c_sel, elem.h_align, elem.v_align)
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
                painter.drawRect(QRectF(*c_sel))
                if not is_repeater_clone:
                    self._draw_handles(painter, c_sel)

    def _draw_floating_tag(self, painter: QPainter, canvas_rect: Rect, text: str, bg_color: QColor) -> None:
        view_pt = self.mapFromScene(QPointF(canvas_rect[0], canvas_rect[1]))
        painter.save()
        painter.resetTransform()
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)
        fm = QFontMetrics(font)
        tw = fm.horizontalAdvance(text) + 10
        th = fm.height() + 4
        tx = max(4, min(self.viewport().width() - tw - 4, view_pt.x()))
        ty = view_pt.y() - th - 4
        if ty < 4:
            ty = view_pt.y() + 6
        pill = QRectF(tx, ty, tw, th)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(bg_color))
        painter.drawRoundedRect(pill, 3, 3)
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(pill, Qt.AlignCenter, text)
        painter.restore()

    def _element_canvas_rect(self, nid: str, layout: ResolvedLayout) -> Optional[Rect]:
        r = layout.rect_in_viewport(nid)
        if r is None and self.last_result is not None:
            first_clone = next(
                (k for k, v in self.last_result.template_nid_map.items() if v == nid),
                None,
            )
            if first_clone is not None:
                r = layout.rect_in_viewport(first_clone)
        return self._to_canvas_rect(r) if r is not None else None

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

    def elements_at(self, pos: QPointF) -> List[str]:
        """Return all element NIDs stacked under scene point `pos` (frontmost first)."""
        if self.last_result is None:
            return []
        layout = self.last_result.layout
        sx, sy, _, _ = self._to_canvas_rect(layout.screen_rect)
        lx = pos.x() - sx
        ly = pos.y() - sy
        hits: List[str] = []
        seen = set()

        def _visit(nodes: List[ResolvedNode]) -> None:
            for node in reversed(nodes):
                _visit(node.children)
                if node.element.element_type == 'group':
                    continue
                nx, ny, nw, nh = node.rect
                if nx <= lx <= nx + nw and ny <= ly <= ny + nh:
                    resolved_nid = self.last_result.template_nid_map.get(node.element.nid, node.element.nid)
                    if resolved_nid not in seen:
                        seen.add(resolved_nid)
                        hits.append(resolved_nid)

        _visit(layout.nodes)
        return hits

    def _hit_test_element(self, pos: QPointF) -> Optional[str]:
        hits = self.elements_at(pos)
        return hits[0] if hits else None

    def _snap(self, val: int) -> int:
        if self.snap_to_grid and self.grid_step > 0:
            return int(round(val / self.grid_step) * self.grid_step)
        return int(val)

    def _compute_smart_snap(
        self,
        cand_x: int,
        cand_y: int,
        w: int,
        h: int,
    ) -> Tuple[int, int, List[Tuple[str, float, float, float]]]:
        """Snap a moving rect (in canvas coords) against parent center/edges and sibling elements."""
        if not self.smart_guides or self.last_result is None or self.screen is None:
            return 0, 0, []

        layout = self.last_result.layout
        ox, oy = self._page_offset
        pr = self._to_canvas_rect(self._drag_parent_rect)
        px, py, pw, ph = pr

        x_targets: List[Tuple[float, float, float]] = [
            (px, py, py + ph),
            (px + pw / 2.0, py, py + ph),
            (px + pw, py, py + ph),
        ]
        y_targets: List[Tuple[float, float, float]] = [
            (py, px, px + pw),
            (py + ph / 2.0, px, px + pw),
            (py + ph, px, px + pw),
        ]

        # Add sibling rects as snap targets
        if not self._drag_is_screen and self.selected_nid:
            info = self.screen.find_parent_and_index(self.selected_nid)
            siblings = info[1] if info is not None else []
            for sib in siblings:
                if sib.nid == self.selected_nid or not sib.visible:
                    continue
                sr = layout.rect_in_viewport(sib.nid)
                if sr is None:
                    continue
                sx, sy, sw, sh = sr[0] + ox, sr[1] + oy, sr[2], sr[3]
                x_targets.extend([
                    (sx, min(sy, cand_y), max(sy + sh, cand_y + h)),
                    (sx + sw / 2.0, min(sy, cand_y), max(sy + sh, cand_y + h)),
                    (sx + sw, min(sy, cand_y), max(sy + sh, cand_y + h)),
                ])
                y_targets.extend([
                    (sy, min(sx, cand_x), max(sx + sw, cand_x + w)),
                    (sy + sh / 2.0, min(sx, cand_x), max(sx + sw, cand_x + w)),
                    (sy + sh, min(sx, cand_x), max(sx + sw, cand_x + w)),
                ])

        best_dx = 0
        best_x_dist = _SMART_SNAP_TOL_PX + 1
        x_guide: Optional[Tuple[str, float, float, float]] = None
        for edge_val in (cand_x, cand_x + w / 2.0, cand_x + w):
            for tx, g0, g1 in x_targets:
                dist = abs(tx - edge_val)
                if dist < best_x_dist:
                    best_x_dist = dist
                    best_dx = int(round(tx - edge_val))
                    x_guide = ('v', tx, min(g0, cand_y), max(g1, cand_y + h))

        best_dy = 0
        best_y_dist = _SMART_SNAP_TOL_PX + 1
        y_guide: Optional[Tuple[str, float, float, float]] = None
        for edge_val in (cand_y, cand_y + h / 2.0, cand_y + h):
            for ty, g0, g1 in y_targets:
                dist = abs(ty - edge_val)
                if dist < best_y_dist:
                    best_y_dist = dist
                    best_dy = int(round(ty - edge_val))
                    y_guide = ('h', ty, min(g0, cand_x), max(g1, cand_x + w))

        guides: List[Tuple[str, float, float, float]] = []
        if x_guide is not None and best_x_dist <= _SMART_SNAP_TOL_PX:
            guides.append(x_guide)
        else:
            best_dx = 0
        if y_guide is not None and best_y_dist <= _SMART_SNAP_TOL_PX:
            guides.append(y_guide)
        else:
            best_dy = 0
        return best_dx, best_dy, guides

    # ------------------------------------------------------------------
    # Mouse & Keyboard interaction
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent) -> None:
        # Middle-mouse or Space+Left initiates smooth panning
        if event.button() == Qt.MiddleButton or (event.button() == Qt.LeftButton and self._space_held):
            self._panning = True
            self._pan_start_view = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.RightButton and self.screen is not None and self.last_result is not None:
            scene_pos = self.mapToScene(event.pos())
            hit_nid = self._hit_test_element(scene_pos)
            if hit_nid is not None and hit_nid != self.selected_nid:
                self.selected_nid = hit_nid
                self.element_selected.emit(hit_nid)
                self.viewport().update()
            self.context_menu_requested.emit(scene_pos, event.globalPos())
            event.accept()
            return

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
                handle = self._hit_handle(scene_pos, self._to_canvas_rect(sel_rect))
                if handle is not None:
                    self._start_drag(
                        handle, elem, is_screen=False, pos=scene_pos,
                        parent_rect=self._parent_viewport_rect(elem.nid, layout),
                        orig_vp_rect=sel_rect,
                    )
                    return

        hit_nid = self._hit_test_element(scene_pos)
        if hit_nid != self.selected_nid:
            self.selected_nid = hit_nid
            self.element_selected.emit(hit_nid)
            self.viewport().update()

        if hit_nid is not None:
            elem = self.screen.find_element(hit_nid)
            if elem is not None:
                er = layout.rect_in_viewport(hit_nid)
                self._start_drag(
                    'move', elem, is_screen=False, pos=scene_pos,
                    parent_rect=self._parent_viewport_rect(elem.nid, layout),
                    orig_vp_rect=er,
                )
        else:
            sr = self._to_canvas_rect(layout.screen_rect)
            if sr[0] <= scene_pos.x() <= sr[0] + sr[2] and sr[1] <= scene_pos.y() <= sr[1] + sr[3]:
                self._start_drag(
                    'move', self.screen, is_screen=True, pos=scene_pos,
                    parent_rect=layout.bounds_rect,
                    orig_vp_rect=layout.screen_rect,
                )

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.screen is not None and self.last_result is not None:
            scene_pos = self.mapToScene(event.pos())
            hit_nid = self._hit_test_element(scene_pos)
            if hit_nid is not None:
                self.element_double_clicked.emit(hit_nid)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _start_drag(
        self,
        mode: str,
        obj,
        is_screen: bool,
        pos: QPointF,
        parent_rect: Rect,
        orig_vp_rect: Optional[Rect] = None,
    ) -> None:
        self._drag_mode = mode
        self._drag_is_screen = is_screen
        self._drag_start_scene = pos
        self._drag_orig = (obj.x, obj.y, obj.width, obj.height, obj.margin_right, obj.margin_bottom)
        self._drag_orig_vp_rect = orig_vp_rect
        self._drag_modified = False
        self._drag_parent_rect = parent_rect
        self._active_guides.clear()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._panning and self._pan_start_view is not None:
            delta = event.pos() - self._pan_start_view
            self._pan_start_view = event.pos()
            hbar = self.horizontalScrollBar()
            vbar = self.verticalScrollBar()
            hbar.setValue(hbar.value() - delta.x())
            vbar.setValue(vbar.value() - delta.y())
            event.accept()
            return

        scene_pos = self.mapToScene(event.pos())
        self.cursor_moved.emit(int(scene_pos.x()), int(scene_pos.y()))

        if self._drag_mode is None or self.screen is None or self._drag_start_scene is None or self._drag_orig is None:
            # Update hover highlight & handle cursor feedback
            if not self._space_held and self.screen is not None and self.last_result is not None:
                layout = self.last_result.layout
                cursor_set = False
                if self.selected_nid is not None:
                    sel_rect = layout.rect_in_viewport(self.selected_nid)
                    if sel_rect is not None:
                        h = self._hit_handle(scene_pos, self._to_canvas_rect(sel_rect))
                        if h in _HANDLE_CURSORS:
                            self.setCursor(_HANDLE_CURSORS[h])
                            cursor_set = True
                if not cursor_set:
                    self.unsetCursor()
                new_hover = self._hit_test_element(scene_pos)
                if new_hover != self.hovered_nid:
                    self.hovered_nid = new_hover
                    self.viewport().update()
            super().mouseMoveEvent(event)
            return

        obj = self.screen if self._drag_is_screen else (
            self.screen.find_element(self.selected_nid) if self.selected_nid else None
        )
        if obj is None:
            return

        bypass_snap = bool(event.modifiers() & Qt.AltModifier)
        raw_dx = int(round(scene_pos.x() - self._drag_start_scene.x()))
        raw_dy = int(round(scene_pos.y() - self._drag_start_scene.y()))
        pos_unit = 'px' if self._drag_is_screen else getattr(obj, 'pos_unit', 'px')
        pw = max(1, self._drag_parent_rect[2])
        ph = max(1, self._drag_parent_rect[3])

        # Smart guide snap during move (only in px mode and when Alt is not held)
        self._active_guides.clear()
        if self._drag_mode == 'move' and pos_unit == 'px' and not bypass_snap and self._drag_orig_vp_rect is not None:
            orig_c = self._to_canvas_rect(self._drag_orig_vp_rect)
            sdx, sdy, guides = self._compute_smart_snap(
                orig_c[0] + raw_dx, orig_c[1] + raw_dy, orig_c[2], orig_c[3]
            )
            raw_dx += sdx
            raw_dy += sdy
            self._active_guides = guides

        dx = int(round(raw_dx * 100.0 / pw)) if pos_unit == 'percent' else raw_dx
        dy = int(round(raw_dy * 100.0 / ph)) if pos_unit == 'percent' else raw_dy

        ox, oy, ow, oh, omr, omb = self._drag_orig
        before = (obj.x, obj.y, obj.width, obj.height, obj.margin_right, obj.margin_bottom)
        if self._drag_mode == 'move':
            nx = (ox + dx) if (bypass_snap or pos_unit != 'px' or self._active_guides) else self._snap(ox + dx)
            ny = (oy + dy) if (bypass_snap or pos_unit != 'px' or self._active_guides) else self._snap(oy + dy)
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
                    obj.x = self._snap(ox + dx) if (pos_unit == 'px' and not bypass_snap) else ox + dx
                elif obj.width_mode == 'px':
                    new_w = max(1, (ow - raw_dx) if bypass_snap else self._snap(ow - raw_dx))
                    delta = ow - new_w
                    obj.width = new_w
                    if obj.h_align == 'left' and pos_unit == 'px':
                        obj.x = ox + delta
            if 'r' in mode:
                if obj.h_align == 'stretch':
                    obj.margin_right = self._snap(omr - dx) if (pos_unit == 'px' and not bypass_snap) else omr - dx
                elif obj.width_mode == 'px':
                    obj.width = max(1, (ow + raw_dx) if bypass_snap else self._snap(ow + raw_dx))
                    if obj.h_align == 'right' and pos_unit == 'px':
                        obj.x = ox + (obj.width - ow)
            if 't' in mode:
                if obj.v_align == 'stretch':
                    obj.y = self._snap(oy + dy) if (pos_unit == 'px' and not bypass_snap) else oy + dy
                elif obj.height_mode == 'px':
                    new_h = max(1, (oh - raw_dy) if bypass_snap else self._snap(oh - raw_dy))
                    delta = oh - new_h
                    obj.height = new_h
                    if obj.v_align == 'top' and pos_unit == 'px':
                        obj.y = oy + delta
            if 'b' in mode:
                if obj.v_align == 'stretch':
                    obj.margin_bottom = self._snap(omb - dy) if (pos_unit == 'px' and not bypass_snap) else omb - dy
                elif obj.height_mode == 'px':
                    obj.height = max(1, (oh + raw_dy) if bypass_snap else self._snap(oh + raw_dy))
                    if obj.v_align == 'bottom' and pos_unit == 'px':
                        obj.y = oy + (obj.height - oh)

        after = (obj.x, obj.y, obj.width, obj.height, obj.margin_right, obj.margin_bottom)
        if after != before:
            self._drag_modified = True
            self.refresh_preview()
            self.geometry_changed.emit()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._panning and (event.button() == Qt.MiddleButton or event.button() == Qt.LeftButton):
            self._panning = False
            self._pan_start_view = None
            self.setCursor(Qt.OpenHandCursor if self._space_held else Qt.ArrowCursor)
            if not self._space_held:
                self.unsetCursor()
            event.accept()
            return

        super().mouseReleaseEvent(event)
        if self._drag_mode is not None:
            mode = self._drag_mode
            modified = self._drag_modified
            label_target = self.screen.nid if (self._drag_is_screen and self.screen) else (self.selected_nid or 'element')
            self._drag_mode = None
            self._drag_start_scene = None
            self._drag_orig = None
            self._drag_orig_vp_rect = None
            self._drag_modified = False
            self._active_guides.clear()
            self.viewport().update()
            if modified:
                verb = 'Move' if mode == 'move' else 'Resize'
                self.edit_committed.emit(f'{verb} {label_target}')

    def leaveEvent(self, event) -> None:
        if self.hovered_nid is not None:
            self.hovered_nid = None
            self.viewport().update()
        super().leaveEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if event.modifiers() & Qt.ControlModifier:
            delta = 1 if event.angleDelta().y() > 0 else -1
            self.set_zoom(self.zoom + delta)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()

        if key == Qt.Key_Space and not event.isAutoRepeat():
            self._space_held = True
            if not self._panning:
                self.setCursor(Qt.OpenHandCursor)
            event.accept()
            return

        if self.screen is None:
            super().keyPressEvent(event)
            return

        if (mods & Qt.ControlModifier) and key == Qt.Key_C:
            self.copy_requested.emit()
            event.accept()
            return
        if (mods & Qt.ControlModifier) and key == Qt.Key_V:
            self.paste_requested.emit()
            event.accept()
            return
        if (mods & Qt.ControlModifier) and key == Qt.Key_D:
            self.duplicate_requested.emit()
            event.accept()
            return
        if (mods & Qt.ControlModifier) and key == Qt.Key_0:
            self.fit_requested.emit()
            event.accept()
            return
        if not (mods & Qt.ControlModifier) and key == Qt.Key_H and self.selected_nid is not None:
            self.toggle_visible_requested.emit()
            event.accept()
            return
        if not (mods & Qt.ControlModifier) and key == Qt.Key_G:
            self.grid_step = 8 if self.grid_step == 0 else 0
            self.viewport().update()
            event.accept()
            return

        if key in (Qt.Key_Delete, Qt.Key_Backspace) and self.selected_nid is not None:
            self.delete_requested.emit()
            event.accept()
            return

        step = (self.grid_step if self.grid_step > 0 else 8) if (mods & Qt.ShiftModifier) else 1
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

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Space and not event.isAutoRepeat():
            self._space_held = False
            if not self._panning:
                self.unsetCursor()
            event.accept()
            return
        super().keyReleaseEvent(event)
