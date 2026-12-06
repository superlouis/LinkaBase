"""Topic schedules, cards, and navigation."""
from datetime import date
from html import escape
from math import ceil
from surface import action


TOPIC_PALETTE = ('#5797ee', '#43b895', '#ec9b4f', '#a27ae3', '#e5bd4f', '#49afc8', '#e77f73')
EPOCH_DAY = date(1970, 1, 1).toordinal()


def topic_colors(notes):
    ordered = sorted(notes, key=lambda note: (note.get('created') or '', note['id']))
    return {
        note['id']: TOPIC_PALETTE[index] if index < len(TOPIC_PALETTE)
        else f'hsl({index * 137.508 % 360:.3f}, 70%, 64%)'
        for index, note in enumerate(ordered)
    }


def month_start(index):
    """Convert a zero-based calendar month index to its first day."""
    year, month = divmod(index, 12)
    return date(year + 1, month + 1, 1).toordinal()


def calendar_scale(first, last):
    start = date.fromordinal(first)
    end = date.fromordinal(last)
    first_month = (start.year - 1) * 12 + start.month - 1
    last_month = (end.year - 1) * 12 + end.month - 1
    limit = date.max.toordinal() + 1
    if last - first <= 70:
        left = first - start.weekday()
        right = min(limit, max(left + 28, last + 7 - end.weekday()))
        left_day = date.fromordinal(left)
        left_month = (left_day.year - 1) * 12 + left_day.month - 1
        months = [month_start(i) for i in range(left_month, min(last_month + 3, 9999 * 12))]
        return left, right, list(range(left, right, 7)), months, False

    stride = max(1, ceil((last_month - first_month + 1) / 8))
    left = month_start(first_month)
    right_month = min(9999 * 12, last_month + 1)
    right = month_start(right_month) if right_month < 9999 * 12 else limit
    ticks = [month_start(i) for i in range(first_month, right_month, stride)]
    year_stride = 12 * max(1, ceil((last_month - first_month + 1) / 96))
    years = [month_start(i) for i in range(first_month // 12 * 12, right_month, year_stride)]
    return left, right, ticks, years, True


def timeline_markup(notes, *, detail=False, colors=None):
    if colors is None:
        colors = topic_colors(notes)
    title = 'Topic duration' if detail else 'Topic timeline'
    heading = f'<section class="panel topic-gantt"><header><h2>{title}</h2>'
    scheduled = []
    for note in notes:
        planned_start = note.get('start_date')
        target_date = note.get('target_date')
        if not (planned_start or target_date):
            continue
        target = date.fromisoformat(target_date) if target_date else None
        try:
            start = date.fromisoformat(planned_start or (note.get('created') or '')[:10])
        except ValueError:
            start = None
        scheduled.append((start, target, note))

    if not scheduled:
        message = ('No start or target completion date set.' if detail
                   else 'Set a start or target completion date to show a topic on the timeline.')
        return heading + f'</header><p class="muted">{message}</p></section>'

    endpoints = [day.toordinal() for start, target, _ in scheduled for day in (start, target) if day]
    left, right, ticks, bands, monthly = calendar_scale(min(endpoints), max(endpoints))

    def position(ordinal):
        return 100 * (ordinal - left) / (right - left)

    def scale_cells(boundaries, label):
        cells = []
        for start, end in zip(boundaries, boundaries[1:] + [right]):
            if start >= right or end <= left:
                continue
            text = label(date.fromordinal(start))
            width = position(min(end, right)) - position(max(start, left))
            compact = ' class="gantt-short-band"' if width < 7 else ''
            cells.append(f'<span{compact} style="flex-basis:{width:.6f}%" title="{text}">{text}</span>')
        return ''.join(cells)

    band_labels = scale_cells(bands, lambda day: str(day.year) if monthly else f'{day:%B %Y}')
    tick_labels = scale_cells(ticks, lambda day: f'{day:%b %Y}' if monthly else f'{day:%b} {day.day}')
    axis = f'<div class="gantt-bands">{band_labels}</div><div class="gantt-ticks">{tick_labels}</div>'
    grid = ''.join(f'<span class="gantt-gridline" style="left:{position(tick):.4f}%"></span>' for tick in ticks[1:])
    legend = ''
    if any(target for _, target, _ in scheduled):
        legend += '<span><i class="gantt-key-target"></i>Target date</span>'
    if any(target is None for _, target, _ in scheduled):
        legend += '<span><i class="gantt-key-start"></i>Start date</span>'
    legend += '<span class="gantt-today-key" hidden><i class="gantt-key-today"></i>Today · <time></time></span>'

    rows = []
    for start, target, note in sorted(scheduled, key=lambda item: (item[0] or item[1], item[1] or date.max, item[2]['title'].casefold())):
        color = colors[note['id']]
        marker_day = target or start
        marker = position(marker_day.toordinal())
        marker_class = 'gantt-target' if target else 'gantt-start'
        days = (target - start).days if start and target else None
        duration = '—'
        bar = ''
        if days is not None:
            duration = f'{days} {"day" if days == 1 else "days"}' if days >= 0 else 'Target before start'
            if days > 0:
                left_edge = position(start.toordinal())
                bar = f'<span class="gantt-bar" style="left:{left_edge:.4f}%;width:{marker - left_edge:.4f}%"></span>'

        name = escape(note['title']) if detail else action(note['title'], 'topic', note['id'])
        start_cell = f'<time datetime="{start}">{start}</time>' if start else '—'
        target_cell = f'<time datetime="{target}">{target}</time>' if target else '—'
        compact_dates = f'<span>Start {start_cell}</span>' if start else ''
        if target:
            compact_dates += f'<span>Target {target_cell}</span>'
        rows.append(
            f'<tr style="--bar-color:{color}"><th scope="row"><div class="gantt-topic-name">'
            f'<span class="gantt-dot"></span>{name}</div>'
            f'<div class="gantt-compact-dates">{compact_dates}<span>{duration}</span></div></th>'
            f'<td>{start_cell}</td><td>{target_cell}</td>'
            f'<td>{duration}</td><td class="gantt-track" aria-hidden="true">{grid}{bar}'
            f'<span class="{marker_class}" style="left:{marker:.4f}%"></span></td></tr>'
        )

    return (heading + f'<div class="gantt-legend">{legend}</div></header>'
            '<div class="gantt-scroll" role="region" aria-label="Topic schedule" tabindex="0">'
            f'<table class="gantt-table" aria-label="Topic schedule" data-start-day="{left - EPOCH_DAY}" '
            f'data-end-day="{right - EPOCH_DAY}"><thead><tr>'
            '<th scope="col">Topic</th><th scope="col">Start</th><th scope="col">Target</th>'
            f'<th scope="col">Duration</th><th scope="col" aria-label="Calendar">{axis}</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></section>')


def topic_markup(notes, content, *, colors=None):
    if not notes:
        return '<div class="panel empty"><strong>No topics yet.</strong>Create a topic to collect related documents and diagrams.</div>'
    if colors is None:
        colors = topic_colors(notes)
    cards = []
    symbols = {'doc':'▤','diagram':'◇'}
    for note in sorted(notes, key=lambda item: (not item.get('target_date'), item.get('target_date') or '', item['title'].casefold())):
        subset = sorted((c for c in content if c['note'] == note['id']),
                        key=lambda c: ({'doc':0,'diagram':1}[c['kind']], c['title'].casefold()))
        counts = [(label, sum(c['kind'] == kind for c in subset)) for kind, label in [('doc','page'),('diagram','diagram')]]
        summary = ' · '.join(f'{count} {label}{"s" if count!=1 else ""}' for label,count in counts if count)
        color = colors[note['id']]
        card = (f'<article class="panel topic-card" style="--bar-color:{color}">'
                '<div class="gantt-topic-name"><span class="gantt-dot"></span>' +
                action(note['title'], 'topic', note['id'], 'card-title') + '</div>')
        if summary:
            card += '<p class="topic-summary">' + escape(summary) + '</p>'
        if note.get('start_date'):
            card += '<p class="topic-summary">Start ' + escape(note['start_date']) + '</p>'
        if note.get('target_date'):
            card += '<p class="topic-summary">Target ' + escape(note['target_date']) + '</p>'
        card += '<div class="subitems">'
        for child in subset[:2]:
            card += action(child['title'], 'content', child['id'], 'text-link',
                           symbols[child['kind']] + ' &nbsp; ' + escape(child['title']))
        card += '</div><div class="card-foot"><span>' + str(note['child_count']) + (' connected item</span>' if note['child_count']==1 else ' connected items</span>') + action('Open topic →','topic',note['id']) + '</div></article>'
        cards.append(card)
    return timeline_markup(notes, colors=colors) + '<div class="topic-grid">' + ''.join(cards) + '</div>'


def render_topics(notes, content, theme, project, *, colors):
    from surface import render_surface
    return render_surface(topic_markup(notes, content, colors=colors), 'topics-gallery:' + project, theme)


def render_topic_duration(note, theme, project, *, colors):
    from surface import render_surface
    render_surface(timeline_markup([note], detail=True, colors=colors), f'topic-duration:{project}:{note["id"]}', theme)
