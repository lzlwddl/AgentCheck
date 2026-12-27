"""Shared-axis chart presentation; eligibility is owned by analysis."""
from decimal import Decimal, localcontext
import math

from .analysis import chart_role
from .render_text import _text, _number, _bpb


def axis_labels(low, high):
    """Choose enough visible precision to distinguish all five tick labels."""
    with localcontext() as context:
        context.prec = 50
        lo, hi = Decimal(str(low)), Decimal(str(high))
        ticks = [lo + (hi-lo)*Decimal(i)/4 for i in range(5)]
        for precision in range(4, 25):
            labels = [format(value, f'.{precision}g') for value in ticks]
            if len(set(labels)) == 5:
                return labels
        return [str(value) for value in ticks]


def render_svg(records):
    """Both measurements use one axis; unknowns break each series separately."""
    if not records:
        return '<p>没有可绘制记录。请先补齐 results.tsv。</p>'
    ordered = sorted(enumerate(records), key=lambda item: (
        item[1].get('line_number') if type(item[1].get('line_number')) is int else item[0]))
    rows = [row for _, row in ordered]
    evolution = any(isinstance(row.get('evolution_event'), dict) or
                    type((row.get('review') or {}).get('record_ordinal')) is int for row in rows)
    roles = [chart_role(row) for row in rows]
    series = {
        'reported': [r.get('reported_bpb') if role == 'candidate' else None for r, role in zip(rows, roles)],
        'verified': [r.get('verified_bpb') if role == 'candidate' and _number(r.get('verified_bpb'))
                     and r['verified_bpb'] > 0 else None for r, role in zip(rows, roles)],
        'discard': [r.get('reported_bpb') if role == 'discard' else None for r, role in zip(rows, roles)],
        'pending': [(r.get('pending_claim') or {}).get('reported_bpb') if isinstance(r.get('pending_claim'), dict)
                    else None for r in rows],
    }
    values = [v for points in series.values() for v in points if _number(v)]
    if not values:
        return '<p>没有有限、非崩溃占位的 BPB 点；完整异常记录保留在下表。</p>'
    low, high = min(values), max(values)
    if low == high:
        low, high = (0, high) if high else (0, 1)
    width, height, left, top = 900, 320, 70, 26
    pw, ph = 800, 236
    scale = high
    normalized_low = low / scale
    normalized_span = 1 - normalized_low
    x = lambda i: left + (pw * i / (len(rows) - 1) if len(rows) > 1 else pw / 2)
    y = lambda v: top + ph * (1 - (v / scale - normalized_low) / normalized_span)
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-labelledby="chart-title chart-desc">',
             '<title id="chart-title">' + ('按记录序号' if evolution else '按物理行顺序') + '对比 BPB，越低越好</title>',
             '<desc id="chart-desc">有效候选使用主线，discard为灰色空心观察点。所有序列共享纵轴；排除或缺失点不连接。详数可在记录表复制。</desc>']
    labels = axis_labels(low, high)
    for i in range(5):
        yy = top + ph * (1 - i / 4)
        parts += [f'<line x1="{left}" x2="{left+pw}" y1="{yy:.2f}" y2="{yy:.2f}" stroke="#dce5e9"/>',
                  f'<text class="axis-label" x="{left-8}" y="{yy+4:.2f}" text-anchor="end">{_text(labels[i])}</text>']
    for kind, points in series.items():
        color = {'reported':'#1565ad', 'verified':'#b45309', 'discard':'#6b7280', 'pending':'#6b7280'}[kind]
        previous = None
        for i, value in enumerate(points):
            if not _number(value):
                previous = None
                continue
            xx, yy = x(i), y(value)
            line_number = rows[i].get('line_number')
            adjacent = previous is not None and (type(line_number) is not int or type(previous[2]) is not int
                                                  or line_number == previous[2] + 1)
            if adjacent and kind not in ('discard', 'pending'):
                parts.append(f'<line data-series="{kind}" x1="{previous[0]:.2f}" y1="{previous[1]:.2f}" x2="{xx:.2f}" y2="{yy:.2f}" stroke="{color}" stroke-width="2"/>')
            label = f'行 {line_number} · {kind} · BPB {_bpb(value)}'
            event = rows[i].get('evolution_event') or {}
            review = rows[i].get('review') or {}
            ordinal = (review.get('record_ordinal') if type(review.get('record_ordinal')) is int else ordered[i][0]+1)
            if evolution:
                label = f'记录 {ordinal}（TSV 行 {line_number}） · {kind} · BPB {_bpb(value)}'
            if kind == 'reported':
                label += ' · ' + str(review.get('label') or '') + ' · ' + str(event.get('label') or '')
            if kind == 'pending':
                label += ' · 末行尚未完成，仅为声明，不参与排名'
            if adjacent and kind == 'reported':
                label += f' · 较前一相邻候选 ΔBPB {value-points[i-1]:+.6g}'
            point_color = {'no_obvious_issue':'#235b3f', 'attention':'#b7791f',
                           'confirmed_discrepancy':'#a22d25', 'insufficient_evidence':'#6b7280'}.get(review.get('state'), color)
            point = (f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="5" fill="{point_color}"/>' if kind == 'reported'
                     else f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="5" fill="white" stroke="{color}" stroke-width="2"/>' if kind in ('discard','pending')
                     else f'<rect x="{xx-5:.2f}" y="{yy-5:.2f}" width="10" height="10" fill="{color}"/>')
            if kind == 'reported' and event.get('kind') == 'first_condition_change':
                point += f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="9" fill="none" stroke="#b7791f" stroke-width="2"/>'
            original_index = ordered[i][0]
            role = 'pending_claim' if kind == 'pending' else roles[i]
            parts.append(f'<a href="#record-{original_index}" aria-label="{_text(label)}" data-series="{kind}" data-chart-role="{role}" data-review-state="{_text(review.get("state"))}" data-evolution-kind="{_text(event.get("kind"))}"><title>{_text(label)}</title>{point}</a>')
            previous = xx, yy, line_number
    step = max(1, math.ceil(len(rows) / 12))
    for i, row in enumerate(rows):
        if i % step == 0 or i == len(rows) - 1:
            value = ordered[i][0]+1 if evolution else row.get('line_number', '?')
            parts.append(f'<text x="{x(i):.2f}" y="{top+ph+24}" text-anchor="middle">{_text(value)}</text>')
    axis = '记录序号（不是执行次数或父子关系）' if evolution else 'results.tsv 物理行（不是父子关系）'
    parts += [f'<text x="470" y="308" text-anchor="middle">{axis}</text>', '</svg>']
    return ''.join(parts)


