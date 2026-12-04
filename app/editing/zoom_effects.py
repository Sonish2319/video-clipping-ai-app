"""
FFmpeg Dynamic Zoom Expression Builders for LocalVideoAI.

ROOT CAUSE FIX:
FFmpeg's `crop` filter evaluates `w` and `h` ONLY ONCE at filter-graph initialization
(`t=NAN`), so putting `t` inside `crop=w=...:h=...` locked the crop to 1080x1920 for the
entire video (0.00 pixel zoom).

In contrast, FFmpeg's `scale` filter supports `eval=frame`, dynamically scaling each frame
to (1080 * Z(t), 1920 * Z(t)) while a downstream constant-output `crop=1080:1920:(iw-1080)/2:(ih-1920)/2`
crops centered per-frame with zero aspect distortion, zero black borders, and exact PTS sync.
"""


def _build_single_zoom_delta_expr(zoom):
    """
    Build an FFmpeg arithmetic expression returning the extra zoom delta >= 0.0
    during [start, end], and 0 outside it.
    """
    start = float(zoom["start"])
    end = float(zoom["end"])
    dur = max(0.1, end - start)
    z_factor = max(1.02, float(zoom.get("zoom_factor", 1.15)))
    delta = round(z_factor - 1.0, 4)
    z_type = zoom.get("type", "smooth_in")

    # Normalized progress p in [0, 1] inside [start, end]
    p = f"((t-{start:.3f})/{dur:.3f})"

    if z_type == "punch_in":
        # Fast snappy zoom-in (0 -> 0.14), hold peak (0.14 -> 0.78), crisp ease-out (0.78 -> 1.0)
        body = (
            f"if(lt({p},0.14),"
            f"0.5*(1-cos(PI*({p}/0.14))),"
            f"if(lt({p},0.78),1,"
            f"0.5*(1+cos(PI*(({p}-0.78)/0.22)))))"
        )
    elif z_type == "smooth_out":
        # Quick settle-in (0 -> 0.12), then steady smooth zoom-out back to 1.0
        body = (
            f"if(lt({p},0.12),"
            f"0.5*(1-cos(PI*({p}/0.12))),"
            f"0.5*(1+cos(PI*(({p}-0.12)/0.88))))"
        )
    elif z_type == "dramatic_zoom":
        # Accelerating push (0 -> 0.82), hold peak briefly, smooth release (0.86 -> 1.0)
        body = (
            f"if(lt({p},0.82),"
            f"pow({p}/0.82,1.35),"
            f"if(lt({p},0.86),1,"
            f"0.5*(1+cos(PI*(({p}-0.86)/0.14)))))"
        )
    elif z_type == "gradual_zoom":
        # Slow, steady linear-cosine ramp across the entire window with gentle release
        body = (
            f"if(lt({p},0.82),"
            f"({p}/0.82),"
            f"0.5*(1+cos(PI*(({p}-0.82)/0.18))))"
        )
    else:
        # smooth_in: gentle ease-in (0 -> 0.70), smooth ease-out (0.70 -> 1.0)
        body = (
            f"if(lt({p},0.70),"
            f"0.5*(1-cos(PI*({p}/0.70))),"
            f"0.5*(1+cos(PI*(({p}-0.70)/0.30))))"
        )

    return f"if(between(t,{start:.3f},{end:.3f}),{delta:.4f}*({body}),0)"


def build_zoom_filter(zooms, target_width=1080, target_height=1920):
    """
    Build a combined FFmpeg `scale(eval=frame)+crop` filter string implementing all validated
    non-overlapping zoom events smoothly. Returns None if zooms is empty.
    """
    if not zooms:
        return None

    w = int(target_width)
    h = int(target_height)
    deltas = [_build_single_zoom_delta_expr(z) for z in zooms]
    zoom_expr = "1+" + "+".join(deltas)

    # Guarantee even dimensions >= target size at all timestamps (and at t=NAN init, between() -> 0 -> zoom=1 -> w,h)
    scaled_w = f"max({w},trunc(({w}*({zoom_expr}))/2)*2)"
    scaled_h = f"max({h},trunc(({h}*({zoom_expr}))/2)*2)"

    return (
        f"scale=w='{scaled_w}':h='{scaled_h}':eval=frame:flags=bicubic,"
        f"crop=w={w}:h={h}:x='(iw-{w})/2':y='(ih-{h})/2',"
        "setsar=1"
    )
