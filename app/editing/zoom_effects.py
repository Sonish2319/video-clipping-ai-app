"""
FFmpeg Dynamic Zoom Expression Builders for LocalVideoAI.
Generates jitter-free time-based crop+scale filter chains for smooth_in, smooth_out,
punch_in, and dramatic_zoom effects on 1080x1920 vertical video.
"""


def _build_single_zoom_delta_expr(zoom):
    """
    Build an FFmpeg arithmetic expression returning the extra zoom delta >= 0.0
    during [start, end], and 0 outside it.
    """
    start = float(zoom["start"])
    end = float(zoom["end"])
    dur = max(0.1, end - start)
    z_factor = max(1.01, float(zoom.get("zoom_factor", 1.15)))
    delta = round(z_factor - 1.0, 4)
    z_type = zoom.get("type", "smooth_in")

    # Normalized progress p in [0, 1] inside [start, end]
    p = f"((t-{start:.3f})/{dur:.3f})"

    if z_type == "punch_in":
        # Snappy rise (0 -> 0.14), hold peak (0.14 -> 0.80), quick ease-out (0.80 -> 1.0)
        body = (
            f"if(lt({p},0.14),"
            f"0.5*(1-cos(PI*({p}/0.14))),"
            f"if(lt({p},0.80),1,"
            f"0.5*(1+cos(PI*(({p}-0.80)/0.20)))))"
        )
    elif z_type == "smooth_out":
        # Quick settle in (0 -> 0.16), then gradual slow pull-back to 1.0
        body = (
            f"if(lt({p},0.16),"
            f"0.5*(1-cos(PI*({p}/0.16))),"
            f"0.5*(1+cos(PI*(({p}-0.16)/0.84))))"
        )
    elif z_type == "dramatic_zoom":
        # Accelerating push (0 -> 0.84) followed by smooth release (0.84 -> 1.0)
        body = (
            f"if(lt({p},0.84),"
            f"pow({p}/0.84,1.35),"
            f"0.5*(1+cos(PI*(({p}-0.84)/0.16))))"
        )
    else:
        # smooth_in: gentle ease-in (0 -> 0.72), brief hold, gentle ease-out (0.72 -> 1.0)
        body = (
            f"if(lt({p},0.72),"
            f"0.5*(1-cos(PI*({p}/0.72))),"
            f"0.5*(1+cos(PI*(({p}-0.72)/0.28))))"
        )

    return f"if(between(t,{start:.3f},{end:.3f}),{delta:.4f}*({body}),0)"


def build_zoom_filter(zooms, target_width=1080, target_height=1920):
    """
    Build a combined FFmpeg crop+scale filter string implementing all validated
    non-overlapping zoom events smoothly. Returns None if zooms is empty.
    """
    if not zooms:
        return None

    deltas = [_build_single_zoom_delta_expr(z) for z in zooms]
    zoom_expr = "1+" + "+".join(deltas)

    # Ensure even crop dimensions to stay valid for YUV420p and hardware encoders
    crop_w = f"max(2,trunc((iw/({zoom_expr}))/2)*2)"
    crop_h = f"max(2,trunc((ih/({zoom_expr}))/2)*2)"
    crop_x = "(iw-ow)/2"
    crop_y = "(ih-oh)/2"

    return (
        f"crop=w='{crop_w}':h='{crop_h}':x='{crop_x}':y='{crop_y}',"
        f"scale={int(target_width)}:{int(target_height)}:flags=bicubic,"
        "setsar=1"
    )
