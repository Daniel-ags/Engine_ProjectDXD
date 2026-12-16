from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

from app.data.database.ui_screens import PanelElement, UIElementPrefab, UIScreenPrefab
from app.engine.ui.viewport import Rect, UIViewport

MeasureFn = Callable[[UIElementPrefab, Optional[int]], Tuple[int, int]]
VisibleFn = Callable[[UIElementPrefab], bool]
ChildrenFn = Callable[[UIElementPrefab], Sequence[UIElementPrefab]]
ContainerLike = Union[UIElementPrefab, UIScreenPrefab]

SLICE_9_STEP = 8


@dataclass
class ResolvedNode:
    """Resolved screen-local geometry for a single visible UIElementPrefab."""
    element: UIElementPrefab
    rect: Rect
    content_rect: Rect
    children: List[ResolvedNode] = field(default_factory=list)


@dataclass
class ResolvedLayout:
    """Complete resolved layout for a UIScreenPrefab inside a UIViewport."""
    screen: UIScreenPrefab
    screen_rect: Rect
    bounds_rect: Rect
    nodes: List[ResolvedNode]
    by_nid: Dict[str, ResolvedNode] = field(default_factory=dict)

    def rect_in_viewport(self, nid: str) -> Optional[Rect]:
        node = self.by_nid.get(nid)
        if node is None:
            return None
        sx, sy, _, _ = self.screen_rect
        nx, ny, nw, nh = node.rect
        return (sx + nx, sy + ny, nw, nh)


def _round_up_slice9(value: int) -> int:
    value = max(SLICE_9_STEP * 2, int(value))
    rem = value % SLICE_9_STEP
    return value if rem == 0 else value + (SLICE_9_STEP - rem)


def _resolve_offset(value: int, unit: str, parent_span: int) -> int:
    if unit == 'percent':
        return int(round(parent_span * value / 100.0))
    return int(value)


def _resolve_axis(
    align: str,
    pos: int,
    margin_end: int,
    size_val: int,
    size_mode: str,
    pos_unit: str,
    parent_start: int,
    parent_span: int,
    intrinsic: int,
) -> Tuple[int, int]:
    if align == 'stretch':
        start_off = _resolve_offset(pos, pos_unit, parent_span)
        end_off = _resolve_offset(margin_end, pos_unit, parent_span)
        return parent_start + start_off, max(0, parent_span - start_off - end_off)

    if size_mode == 'fill':
        span = max(0, parent_span)
    elif size_mode == 'percent':
        span = max(0, int(round(parent_span * size_val / 100.0)))
    elif size_mode == 'auto':
        span = max(0, int(intrinsic))
    else:
        span = max(0, int(size_val))

    off = _resolve_offset(pos, pos_unit, parent_span)
    if align == 'center':
        return parent_start + (parent_span - span) // 2 + off, span
    if align in ('right', 'bottom'):
        return parent_start + parent_span - span + off, span
    return parent_start + off, span


def _contribution(align: str, pos: int, margin_end: int, span: int) -> int:
    if align == 'stretch':
        return max(0, pos) + span + max(0, margin_end)
    if align == 'center':
        return span
    if align in ('right', 'bottom'):
        return span + max(0, -pos)
    return max(0, pos) + span


def _default_measure(elem: UIElementPrefab, max_width: Optional[int]) -> Tuple[int, int]:
    return (max(0, int(elem.width)), max(0, int(elem.height)))


def _default_children(elem: UIElementPrefab) -> Sequence[UIElementPrefab]:
    return elem.children


def _grid_column_count(container: ContainerLike, avail_w: Optional[int], cell_w_hint: int) -> int:
    if container.grid_columns > 0:
        return int(container.grid_columns)
    sx = max(0, int(container.spacing_x))
    step = max(1, cell_w_hint + sx)
    if avail_w is not None and avail_w > 0:
        return max(1, (avail_w + sx) // step)
    return 1


def resolve_layout(
    screen: UIScreenPrefab,
    viewport: UIViewport,
    measure_fn: Optional[MeasureFn] = None,
    visible_fn: Optional[VisibleFn] = None,
    children_fn: Optional[ChildrenFn] = None,
) -> ResolvedLayout:
    """Resolve screen and element rectangles supporting ``none``, ``list_v``, ``list_h``, and ``grid``."""
    measure = measure_fn or _default_measure
    get_children = children_fn or _default_children
    visibility: Dict[int, bool] = {}

    def is_visible(elem: UIElementPrefab) -> bool:
        key = id(elem)
        if key not in visibility:
            visibility[key] = bool(elem.visible) if visible_fn is None else bool(visible_fn(elem))
        return visibility[key]

    intrinsic_cache: Dict[Tuple[int, Optional[int]], Tuple[int, int]] = {}

    def child_measured_span(
        child: UIElementPrefab, avail_w: Optional[int], avail_h: Optional[int]
    ) -> Tuple[int, int]:
        cw_hint: Optional[int] = (
            max(0, int(child.width)) if child.width_mode == 'px' and child.h_align != 'stretch' else avail_w
        )
        ch_hint: Optional[int] = (
            max(0, int(child.height)) if child.height_mode == 'px' and child.v_align != 'stretch' else avail_h
        )
        cw, ch = measure_element(child, cw_hint, ch_hint)
        if child.width_mode == 'px' and child.h_align != 'stretch':
            cw = max(0, int(child.width))
        if child.height_mode == 'px' and child.v_align != 'stretch':
            ch = max(0, int(child.height))
        return (cw, ch)

    def measure_container_children(
        container: ContainerLike,
        children: Sequence[UIElementPrefab],
        avail_w: Optional[int],
        avail_h: Optional[int],
    ) -> Tuple[int, int]:
        vis = [c for c in children if is_visible(c)]
        if not vis:
            return (2 * container.pad_x, 2 * container.pad_y)
        inner_w = max(0, avail_w - 2 * container.pad_x) if avail_w is not None else None
        inner_h = max(0, avail_h - 2 * container.pad_y) if avail_h is not None else None
        mode = container.layout_mode
        sx = int(container.spacing_x)
        sy = int(container.spacing_y)

        if mode == 'list_v':
            max_w = 0
            total_h = 0
            for idx, child in enumerate(vis):
                cw, ch = child_measured_span(child, inner_w, inner_h)
                px = child.x if child.pos_unit == 'px' else 0
                mr = child.margin_right if child.pos_unit == 'px' else 0
                max_w = max(max_w, _contribution(child.h_align, px, mr, cw))
                total_h += ch + (sy if idx > 0 else 0)
            return (max_w + 2 * container.pad_x, max(0, total_h) + 2 * container.pad_y)

        if mode == 'list_h':
            total_w = 0
            max_h = 0
            for idx, child in enumerate(vis):
                cw, ch = child_measured_span(child, inner_w, inner_h)
                py = child.y if child.pos_unit == 'px' else 0
                mb = child.margin_bottom if child.pos_unit == 'px' else 0
                total_w += cw + (sx if idx > 0 else 0)
                max_h = max(max_h, _contribution(child.v_align, py, mb, ch))
            return (max(0, total_w) + 2 * container.pad_x, max_h + 2 * container.pad_y)

        if mode == 'grid':
            cell_w_cfg = int(container.grid_cell_w)
            cell_h_cfg = int(container.grid_cell_h)
            probed_hint = cell_w_cfg if cell_w_cfg > 0 else max(1, max((c.width for c in vis), default=1))
            cols = _grid_column_count(container, inner_w, probed_hint)
            if cell_w_cfg > 0:
                cell_w = cell_w_cfg
            elif inner_w is not None and inner_w > 0:
                cell_w = max(1, (inner_w - max(0, cols - 1) * sx) // cols)
            else:
                cell_w = max((child_measured_span(c, None, None)[0] for c in vis), default=0)

            row_heights: List[int] = []
            max_measured_w = 0
            for idx, child in enumerate(vis):
                row = idx // cols
                cw, ch = child_measured_span(child, cell_w if cell_w > 0 else inner_w, cell_h_cfg or inner_h)
                max_measured_w = max(max_measured_w, cw)
                eff_h = cell_h_cfg if cell_h_cfg > 0 else ch
                if row >= len(row_heights):
                    row_heights.append(eff_h)
                else:
                    row_heights[row] = max(row_heights[row], eff_h)

            if cell_w_cfg <= 0 and (inner_w is None or inner_w <= 0):
                cell_w = max_measured_w
            used_cols = cols if cell_w_cfg > 0 else min(cols, len(vis))
            total_w = used_cols * cell_w + max(0, used_cols - 1) * sx
            total_h = sum(row_heights) + max(0, len(row_heights) - 1) * sy
            return (max(0, total_w) + 2 * container.pad_x, max(0, total_h) + 2 * container.pad_y)

        # 'none' (free anchored layout)
        max_cw = 0
        max_ch = 0
        for child in vis:
            cw, ch = child_measured_span(child, inner_w, inner_h)
            pos_x = child.x if child.pos_unit == 'px' else 0
            pos_y = child.y if child.pos_unit == 'px' else 0
            mr = child.margin_right if child.pos_unit == 'px' else 0
            mb = child.margin_bottom if child.pos_unit == 'px' else 0
            max_cw = max(max_cw, _contribution(child.h_align, pos_x, mr, cw))
            max_ch = max(max_ch, _contribution(child.v_align, pos_y, mb, ch))
        return (max_cw + 2 * container.pad_x, max_ch + 2 * container.pad_y)

    def measure_element(elem: UIElementPrefab, avail_w: Optional[int], avail_h: Optional[int]) -> Tuple[int, int]:
        cache_key = (id(elem), avail_w)
        if cache_key in intrinsic_cache:
            return intrinsic_cache[cache_key]

        children = get_children(elem)
        if children:
            w, h = measure_container_children(elem, children, avail_w, avail_h)
        else:
            w, h = measure(elem, avail_w)

        if isinstance(elem, PanelElement) and elem.scale_mode == 'slice9' and elem.sprite:
            if elem.width_mode == 'auto':
                w = _round_up_slice9(w)
            if elem.height_mode == 'auto':
                h = _round_up_slice9(h)

        result = (max(0, int(w)), max(0, int(h)))
        intrinsic_cache[cache_key] = result
        return result

    bounds = viewport.bounds_for(screen.bounds_mode)
    bx, by, bw, bh = bounds

    screen_intr_w = screen.width
    screen_intr_h = screen.height
    if screen.width_mode == 'auto' or screen.height_mode == 'auto':
        iw, ih = measure_container_children(screen, screen.elements, bw, bh)
        screen_intr_w = max(1, iw)
        screen_intr_h = max(1, ih)

    sx, sw = _resolve_axis(
        screen.h_align, screen.x, screen.margin_right, screen.width, screen.width_mode,
        'px', bx, bw, screen_intr_w,
    )
    sy, sh = _resolve_axis(
        screen.v_align, screen.y, screen.margin_bottom, screen.height, screen.height_mode,
        'px', by, bh, screen_intr_h,
    )
    sw = max(1, sw)
    sh = max(1, sh)
    screen_rect: Rect = (sx, sy, sw, sh)
    root_content: Rect = (screen.pad_x, screen.pad_y, max(0, sw - 2 * screen.pad_x), max(0, sh - 2 * screen.pad_y))

    by_nid: Dict[str, ResolvedNode] = {}

    def resolve_flow_size(
        elem: UIElementPrefab,
        size_val: int,
        size_mode: str,
        align: str,
        parent_span: int,
        intrinsic: int,
    ) -> int:
        if align == 'stretch':
            return max(0, parent_span)
        if size_mode == 'percent':
            return max(0, int(round(parent_span * size_val / 100.0)))
        if size_mode == 'auto':
            return max(0, int(intrinsic))
        return max(0, int(size_val))

    def layout_children(
        container: ContainerLike, children: Sequence[UIElementPrefab], content_rect: Rect
    ) -> List[ResolvedNode]:
        vis = [c for c in children if is_visible(c)]
        if not vis:
            return []
        cx, cy, cw, ch = content_rect
        mode = container.layout_mode
        sp_x = int(container.spacing_x)
        sp_y = int(container.spacing_y)

        if mode == 'list_v':
            nodes: List[ResolvedNode] = []
            cursor_y = cy
            for child in vis:
                intr_w, intr_h = measure_element(child, cw if cw > 0 else None, None)
                item_h = intr_h if child.v_align == 'stretch' else resolve_flow_size(
                    child, child.height, child.height_mode, child.v_align, ch, intr_h
                )
                slot: Rect = (cx, cursor_y, cw, item_h)
                node = build_node(child, slot, force_v_fill=True)
                nodes.append(node)
                cursor_y += node.rect[3] + sp_y
            return nodes

        if mode == 'list_h':
            nodes = []
            cursor_x = cx
            for child in vis:
                intr_w, intr_h = measure_element(child, None, ch if ch > 0 else None)
                item_w = intr_w if child.h_align == 'stretch' else resolve_flow_size(
                    child, child.width, child.width_mode, child.h_align, cw, intr_w
                )
                slot = (cursor_x, cy, item_w, ch)
                node = build_node(child, slot, force_h_fill=True)
                nodes.append(node)
                cursor_x += node.rect[2] + sp_x
            return nodes

        if mode == 'grid':
            cell_w_cfg = int(container.grid_cell_w)
            cell_h_cfg = int(container.grid_cell_h)
            probed_hint = cell_w_cfg if cell_w_cfg > 0 else max(1, max((c.width for c in vis), default=1))
            cols = _grid_column_count(container, cw, probed_hint)
            if cell_w_cfg > 0:
                cell_w = cell_w_cfg
            elif cw > 0:
                cell_w = max(1, (cw - max(0, cols - 1) * sp_x) // cols)
            else:
                cell_w = max((child_measured_span(c, None, None)[0] for c in vis), default=0)

            row_heights: List[int] = []
            for idx, child in enumerate(vis):
                row = idx // cols
                if cell_h_cfg > 0:
                    eff_h = cell_h_cfg
                else:
                    _, m_h = child_measured_span(child, cell_w if cell_w > 0 else None, None)
                    eff_h = m_h
                if row >= len(row_heights):
                    row_heights.append(eff_h)
                else:
                    row_heights[row] = max(row_heights[row], eff_h)

            row_ys: List[int] = []
            ry = cy
            for rh in row_heights:
                row_ys.append(ry)
                ry += rh + sp_y

            nodes = []
            for idx, child in enumerate(vis):
                col = idx % cols
                row = idx // cols
                cell_rect: Rect = (cx + col * (cell_w + sp_x), row_ys[row], cell_w, row_heights[row])
                nodes.append(build_node(child, cell_rect))
            return nodes

        return [build_node(child, content_rect) for child in vis]

    def build_node(
        elem: UIElementPrefab,
        parent_content: Rect,
        *,
        force_h_fill: bool = False,
        force_v_fill: bool = False,
    ) -> ResolvedNode:
        px, py, pw, ph = parent_content
        intr_w, intr_h = (elem.width, elem.height)
        if elem.width_mode == 'auto' or elem.height_mode == 'auto':
            w_hint: Optional[int]
            if elem.h_align == 'stretch' or force_h_fill:
                w_hint = max(
                    0,
                    pw - (0 if force_h_fill else _resolve_offset(elem.x, elem.pos_unit, pw))
                    - (0 if force_h_fill else _resolve_offset(elem.margin_right, elem.pos_unit, pw)),
                )
            elif elem.width_mode == 'px':
                w_hint = max(0, int(elem.width))
            elif elem.width_mode == 'percent':
                w_hint = max(0, int(round(pw * elem.width / 100.0)))
            else:
                w_hint = pw if pw > 0 else None
            intr_w, intr_h = measure_element(elem, w_hint, ph if ph > 0 else None)

        if force_h_fill:
            nx, nw = px, max(0, pw)
        else:
            nx, nw = _resolve_axis(
                elem.h_align, elem.x, elem.margin_right, elem.width, elem.width_mode,
                elem.pos_unit, px, pw, intr_w,
            )
        if force_v_fill:
            ny, nh = py, max(0, ph)
        else:
            ny, nh = _resolve_axis(
                elem.v_align, elem.y, elem.margin_bottom, elem.height, elem.height_mode,
                elem.pos_unit, py, ph, intr_h,
            )

        rect: Rect = (nx, ny, nw, nh)
        content: Rect = (nx + elem.pad_x, ny + elem.pad_y, max(0, nw - 2 * elem.pad_x), max(0, nh - 2 * elem.pad_y))
        children = layout_children(elem, get_children(elem), content)
        node = ResolvedNode(element=elem, rect=rect, content_rect=content, children=children)
        if elem.nid:
            by_nid[elem.nid] = node
        return node

    nodes = layout_children(screen, screen.elements, root_content)
    return ResolvedLayout(screen=screen, screen_rect=screen_rect, bounds_rect=bounds, nodes=nodes, by_nid=by_nid)
