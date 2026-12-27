"""Shared CPU-optimized build driver for HTML/GSAP/Three.js animation skills.

Called by each skill's build.py:
    anim.build(HERE / 'template.html', DEFAULTS, duration=lambda s: 4.4, three=True, check=check)

CLI usage:
    python3 build.py <spec.json> [--preset draft|balanced|final] [--workers N] [--snap 1.0,2.5] [--fps 30] [--out output.mp4]
    python3 build.py --default   [--preset draft|balanced|final] [--workers N] [--snap 1.0,2.5] [--fps 30] [--out output.mp4]
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

KIT_DIR = Path(__file__).resolve().parent

CPU_PRESETS: dict[str, dict[str, Any]] = {
    "turbo": {
        "scale": 0.5,
        "render_fps": 15,
        "output_fps": 30,
        "interp": "blend",
        "format": "jpeg",
        "jpeg_quality": 88,
        "x264_preset": "ultrafast",
        "crf": 20,
        "cpu_quality": "draft",
    },
    "draft": {
        "scale": 0.5,
        "render_fps": 15,
        "output_fps": 15,
        "interp": "none",
        "format": "jpeg",
        "jpeg_quality": 84,
        "x264_preset": "ultrafast",
        "crf": 22,
        "cpu_quality": "draft",
    },
    "balanced": {
        "scale": 0.667,
        "render_fps": None,
        "output_fps": None,
        "interp": "blend",
        "format": "jpeg",
        "jpeg_quality": 92,
        "x264_preset": "veryfast",
        "crf": 18,
        "cpu_quality": "balanced",
    },
    "final": {
        "scale": 1.0,
        "render_fps": None,
        "output_fps": None,
        "interp": "none",
        "format": "jpeg",
        "jpeg_quality": 96,
        "x264_preset": "fast",
        "crf": 17,
        "cpu_quality": "high",
    },
}


def _parse_dimensions(html: str) -> tuple[int, int, int]:
    w = int(m.group(1)) if (m := re.search(r'data-width="(\d+)"', html)) else 1080
    h = int(m.group(1)) if (m := re.search(r'data-height="(\d+)"', html)) else 1920
    fps = int(m.group(1)) if (m := re.search(r'data-fps="(\d+)"', html)) else 30
    return w, h, fps


def _ensure_kit_ready(three: bool) -> None:
    gsap_ok = (KIT_DIR / "vendor" / "gsap.min.js").is_file() or (
        KIT_DIR / "node_modules" / "gsap" / "dist" / "gsap.min.js"
    ).is_file()
    three_ok = (KIT_DIR / "node_modules" / "three" / "build" / "three.module.js").is_file()
    pw_ok = (KIT_DIR / "node_modules" / "playwright").is_dir()
    if not (gsap_ok and pw_ok and (not three or three_ok)):
        sys.exit(
            f"Shared kit dependencies are missing in {KIT_DIR}.\n"
            f"Run:  bash {KIT_DIR / 'setup.sh'}"
        )


def _make_contact_sheet(snap_dir: Path) -> Path | None:
    pngs = sorted(snap_dir.glob("snap_*.png"))
    if len(pngs) < 2:
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    imgs = [Image.open(p) for p in pngs]
    tw = 360
    th = int(tw * imgs[0].height / imgs[0].width)
    cols = min(4, len(imgs))
    rows = (len(imgs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th), (18, 18, 22))
    for i, im in enumerate(imgs):
        r, c = divmod(i, cols)
        sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * th))
    out = snap_dir / "sheet.png"
    sheet.save(out)
    return out


def build(
    template_path: Path,
    defaults: dict[str, Any],
    duration: float | Callable[[dict[str, Any]], float] = 4.0,
    three: bool = False,
    check: Callable[[dict[str, Any]], None] | None = None,
    argv: list[str] | None = None,
) -> Path:
    parser = argparse.ArgumentParser(
        description="CPU-optimized renderer for skill animation specs into MP4 videos or PNG snapshots."
    )
    parser.add_argument(
        "spec",
        nargs="?",
        help="Path to spec.json (or omit with --default to use the built-in scene defaults)",
    )
    parser.add_argument(
        "--default",
        action="store_true",
        help="Use the skill's built-in DEFAULTS instead of a spec.json file",
    )
    parser.add_argument(
        "--snap",
        type=str,
        default=None,
        help="Comma-separated timestamps in seconds to render PNG snapshots (e.g. 1.0,2.5,3.8)",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=None,
        help="Output video FPS (default: from template or 30)",
    )
    parser.add_argument(
        "--render-fps",
        type=int,
        default=None,
        help="Internal WebGL/DOM capture FPS (e.g. 15 -> smoothly interpolated to 30fps for 2x speedup)",
    )
    parser.add_argument(
        "--interp",
        choices=["none", "dup", "blend"],
        default=None,
        help="How to convert --render-fps to --fps in FFmpeg (blend=smooth SIMD, dup=on-twos, none=same fps)",
    )
    parser.add_argument(
        "--grade",
        choices=["none", "cinematic"],
        default=os.environ.get("ANIM_GRADE", "none"),
        help="Optional FFmpeg SIMD post-FX pass (cinematic = soft bloom + filmic contrast + vignette, 100x faster than WebGL EffectComposer)",
    )
    parser.add_argument(
        "--preset",
        choices=["turbo", "draft", "balanced", "final"],
        default=os.environ.get("ANIM_PRESET", "balanced"),
        help="CPU speed/quality preset (turbo=540p@15fps->1080p@30fps, draft=540p@15fps, balanced=720p->1080p, final=1080p)",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=None,
        help="Explicit internal render scale override (e.g. 0.5, 0.667, 1.0; final output is always full res)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Parallel Chromium render workers (default: auto-tuned per 2D/3D engine)",
    )
    parser.add_argument(
        "--format",
        dest="frame_format",
        choices=["jpeg", "png"],
        default=None,
        help="Intermediate frame capture format for video encoding (default: jpeg for 5x faster CPU capture)",
    )
    parser.add_argument(
        "--out",
        type=str,
        default=None,
        help="Output .mp4 file path (or snapshot directory when --snap is used)",
    )
    args = parser.parse_args(argv)

    if not args.spec and not args.default:
        parser.error("provide a <spec.json> path or pass --default")

    spec = copy.deepcopy(defaults)
    spec_path: Path | None = None
    if args.spec:
        spec_path = Path(args.spec).resolve()
        if not spec_path.is_file():
            sys.exit(f"spec file not found: {spec_path}")
        user_spec = json.loads(spec_path.read_text(encoding="utf-8"))
        if not isinstance(user_spec, dict):
            sys.exit("spec.json must contain a JSON object")
        spec.update(user_spec)

    if check is not None:
        check(spec)

    tpl = Path(template_path).resolve()
    if spec.get("template"):
        custom = Path(spec["template"])
        if not custom.is_absolute() and spec_path is not None:
            custom = (spec_path.parent / custom).resolve()
        if not custom.is_file():
            sys.exit(f"custom template not found: {custom}")
        tpl = custom

    preset_cfg = CPU_PRESETS[args.preset]
    dur = float(duration(spec) if callable(duration) else duration)
    raw_html = tpl.read_text(encoding="utf-8")
    width, height, default_fps = _parse_dimensions(raw_html)
    out_fps = args.fps or preset_cfg["output_fps"] or default_fps
    render_fps = args.render_fps or preset_cfg["render_fps"] or out_fps
    render_fps = min(render_fps, out_fps)
    interp = args.interp or (preset_cfg["interp"] if render_fps < out_fps else "none")
    fps = out_fps

    rendered_html = raw_html.replace("__DURATION__", f"{dur:.4f}").replace(
        "__SPEC__", json.dumps(spec, ensure_ascii=False)
    )

    _ensure_kit_ready(three=three)

    snaps = None
    if args.snap:
        try:
            snaps = [float(x.strip()) for x in args.snap.split(",") if x.strip()]
        except ValueError:
            sys.exit(f"invalid --snap timestamps: {args.snap}")
        if not snaps:
            sys.exit("--snap requires at least one timestamp in seconds")

    if spec_path is not None:
        base_dir = spec_path.parent
        stem = spec_path.stem
    else:
        base_dir = Path.cwd()
        stem = Path(template_path).resolve().parent.name

    if snaps is not None:
        snap_dir = Path(args.out).resolve() if args.out else (base_dir / f"{stem}_snaps")
        out_video = None
        result_path = snap_dir
        # Keep snapshots at full resolution unless --scale was explicitly specified
        render_scale = args.scale if args.scale is not None else 1.0
    else:
        snap_dir = None
        out_video = Path(args.out).resolve() if args.out else (base_dir / f"{stem}.mp4")
        result_path = out_video
        render_scale = args.scale if args.scale is not None else float(preset_cfg["scale"])

    render_scale = max(0.25, min(1.0, float(render_scale)))
    env_workers = int(os.environ["ANIM_WORKERS"]) if os.environ.get("ANIM_WORKERS") else None
    workers = args.workers or env_workers or 0  # 0 => auto-detect in render.mjs

    extra_roots = [str(tpl.parent)]
    if spec_path is not None and str(spec_path.parent) not in extra_roots:
        extra_roots.append(str(spec_path.parent))

    with tempfile.TemporaryDirectory(prefix="anim_build_") as tmp:
        tmp_dir = Path(tmp)
        html_file = tmp_dir / "index.html"
        html_file.write_text(rendered_html, encoding="utf-8")

        cfg = {
            "htmlPath": str(html_file),
            "extraRoots": extra_roots,
            "width": width,
            "height": height,
            "fps": fps,
            "renderFps": render_fps,
            "interp": interp,
            "grade": args.grade,
            "duration": dur,
            "three": three,
            "snaps": snaps,
            "snapDir": str(snap_dir) if snap_dir else None,
            "outVideo": str(out_video) if out_video else None,
            "renderScale": render_scale,
            "cpuQuality": preset_cfg["cpu_quality"],
            "workers": workers,
            "frameFormat": args.frame_format or preset_cfg["format"],
            "jpegQuality": preset_cfg["jpeg_quality"],
            "x264Preset": preset_cfg["x264_preset"],
            "crf": preset_cfg["crf"],
        }
        cfg_file = tmp_dir / "config.json"
        cfg_file.write_text(json.dumps(cfg), encoding="utf-8")

        env = os.environ.copy()
        node_path = str(KIT_DIR / "node_modules")
        env["NODE_PATH"] = f"{node_path}{os.pathsep}{env['NODE_PATH']}" if env.get("NODE_PATH") else node_path

        cmd = ["node", str(KIT_DIR / "render.mjs"), str(cfg_file)]
        proc = subprocess.run(cmd, env=env)
        if proc.returncode != 0:
            sys.exit(proc.returncode)

    if snap_dir is not None:
        sheet = _make_contact_sheet(snap_dir)
        if sheet:
            print(f"contact sheet -> {sheet}")

    return result_path
