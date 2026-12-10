"""Read-only OBVPM timeline audio metadata. No decoding, native audio labels or queue changes."""
import json
from collections.abc import Mapping


def _int(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not value.is_integer():
        return None
    return int(value)


def _pin_window(pin):
    """Resolve an unshrunk latent window from the actual source header.

    OBVPM 0.6.0 H3MCtxPinSpec.source_start is a delivered-coordinate preview,
    not the raw coordinate used by track_audio.take_raw_start. Pixel pins,
    unresolved/short windows and missing anchors are deliberately uncertain.
    """
    if pin.get('source_kind') != 'clip':
        return None
    source = pin.get('source')
    meta = source.get('meta') if isinstance(source, Mapping) else None
    if not isinstance(meta, Mapping):
        return None
    base = _int(pin.get('tl_raw0'))
    n = _int(pin.get('requested_window'))
    delivered = _int(meta.get('delivered_frames'))
    head = _int(meta.get('pinned_head_frames', 0))
    tail = _int(meta.get('pinned_tail_frames', 0))
    if any(v is None for v in (base, n, delivered, head, tail)):
        return None
    if n < 5 or (n - 5) % 17 or min(delivered, head, tail) < 0:
        return None
    take = pin.get('take_from')
    if take == 'head':
        d_start, available = 0, delivered + tail
    elif take == 'tail':
        d_start, available = delivered - n, delivered + head
    elif take == 'at_frame':
        cut = _int(pin.get('take_from_frame'))
        if cut is None or not 1 <= cut <= delivered + (tail if pin.get('place') == 'after' else 0):
            return None
        d_start, available = cut - n, head + cut
    else:
        return None
    raw = head + d_start
    if n > available or raw < 0 or raw % 17 or raw + n > head + delivered + tail:
        return None
    return base + raw, n


def _merge(spans):
    result = []
    for lo, hi in sorted(spans):
        if result and lo <= result[-1][1]:
            result[-1][1] = max(result[-1][1], hi)
        else:
            result.append([lo, hi])
    return result


def timeline_audio_context(pin_specs, duration_frames):
    """Return compact facts about audio scheduled for the raw take, or None.

    Source: OBVPM 0.6.0 track_audio.track_spec / take_raw_start / tick_plan.
    Frame intersections are metadata only; actual masks, phase and audio
    denoise remain owned by OBVPM. Never infer media type from paths/track IDs.
    """
    if isinstance(pin_specs, Mapping):
        specs = [pin_specs]
    elif isinstance(pin_specs, (list, tuple)):
        specs = [s for s in pin_specs if isinstance(s, Mapping)]
    else:
        return None
    tracks = [s for s in specs if s.get('place') == 'track']
    if not tracks:
        return None
    track = tracks[0]  # Apply Pins uses the first entry, too.
    kind = track.get('kind')
    if kind == 'take_sound':
        return {'source': 'timeline_take_sound', 'coverage': 'unknown',
                'acoustic_analysis': False, 'content_type': 'unknown'}
    if kind != 'pinned_audio':
        return None
    items = track.get('items')
    if not isinstance(items, (list, tuple)):
        return None
    empty_silent = track.get('empty') == 'silent'
    if not items and not empty_silent:
        return None
    info = {'source': 'timeline', 'mode': 'held_audio',
            'coverage': 'unknown', 'acoustic_analysis': False,
            'content_type': 'unknown'}
    n = _int(duration_frames)
    if n is None or n <= 0:
        return info
    pins = [s for s in specs if s.get('place') != 'track']
    windows = {}
    for pin in pins:
        side = pin.get('place')
        if side not in ('before', 'after') or side in windows:
            return info
        window = _pin_window(pin)
        if window is None:
            return info
        windows[side] = window
    before = windows.get('before')
    after = windows.get('after')
    if sum(w[1] for w in windows.values()) >= n:
        return info
    if before:
        start = before[0]  # native extend side wins if bridge anchors disagree
    elif after:
        start = after[0] + after[1] - n
    else:
        start = _int(track.get('root_at'))
    if start is None:
        return info
    end = start + n
    # Leaving pin's own sound wins; report only the remaining scheduled span.
    # This is conservative (native release and early handover can start sooner).
    lo = start + (before[1] if before else 0)
    media, silence, ids = [], [], set()
    for item in items:
        if not isinstance(item, Mapping):
            return info
        at, length = _int(item.get('at')), _int(item.get('len'))
        if at is None or length is None or length <= 0:
            return info
        a, b = max(lo, at), min(end, at + length)
        if a >= b:
            continue
        span = (a - start, b - start)
        if item.get('silence') is True:
            silence.append(span)
        elif isinstance(item.get('file'), str) and item['file'].strip():
            media.append(span)
            ident = item.get('track', track.get('track'))
            if isinstance(ident, str) and ident:
                ids.add(ident)
        else:
            return info
    if not media and not silence and not empty_silent:
        return None
    media_spans = _merge(media)
    held_spans = _merge(media + silence)
    held = sum(b-a for a,b in held_spans)
    info.update(raw_window_frames=[start, end], considered_from_frame=lo-start,
                tracks=sorted(ids), media_coverage=('full' if sum(b-a for a,b in media_spans) == end-lo
                    else 'partial' if media else 'none'),
                coverage='full' if empty_silent or held == end-lo else 'partial',
                empty_space='silent' if empty_silent else 'free')
    # Avoid unbounded prompt growth; total coverage remains accurate.
    silence_spans = _merge(silence)
    if not media:
        info['content_type'] = 'silence_only'
    info['media_spans_in_take_frames'] = media_spans[:12]
    info['silence_spans_in_take_frames'] = silence_spans[:12]
    if len(media_spans) > 12 or len(silence_spans) > 12:
        info['spans_truncated'] = True
    return info


def append_audio_context(prompt, info):
    if not info:
        return prompt
    return (prompt + '\n\nCURRENT AUDIO CONTEXT (timeline metadata, not audio analysis):\n'
            + json.dumps(info, ensure_ascii=False, separators=(',', ':'))
            + '\nCoverage describes scheduled holds, not decoded sound or the final mix. '
              'Unknown coverage or content is not evidence of music. Where known, frame spans '
              'are relative to the raw take, excluding the leaving continuity window. '
              'User Direction governs the narrative role. Timeline audio has no numbered H3 Audio label.\n')
