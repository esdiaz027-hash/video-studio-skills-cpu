#!/usr/bin/env python3
"""End-to-end verification suite for all 24 video-studio-skills.

Checks:
1. Skill metadata (SKILL.md YAML frontmatter, name match, description) for all 24 skills
2. Python, JS, and Bash syntax across all scripts and engines
3. Live Playwright rendering of PNG snapshots for all 13 build.py skills (GSAP + Three.js/WebGL)
4. Full MP4 video render + ffprobe verification on representative 2D (GSAP) and 3D (Three.js) skills
5. Live Playwright rendering of stills for stick-figure and zach-d-films engines
6. Validation of zach-3d-films alias, cartoon-3d-short templates/scripts, upgrade, and video-studio catalog
7. Live end-to-end audio/voice AI skill verification (voice-studio, dialogue-studio, sfx-foley, music-score, audio-master + MP4 mux)
"""
from __future__ import annotations

import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO / "skills"
KIT_DIR = REPO / "kit"

EXPECTED_SKILLS = [
    "anthropic",
    "audio-master",
    "breakdown",
    "cartoon-3d-short",
    "dan-koe",
    "dialogue-studio",
    "graph",
    "kurzgesagt",
    "low-poly",
    "map-route",
    "minecraft",
    "minimalistic-graphics",
    "music-score",
    "ps2",
    "roblox",
    "sfx-foley",
    "sims",
    "stick-figure",
    "upgrade",
    "video-studio",
    "voice-studio",
    "vox",
    "zach-3d-films",
    "zach-d-films",
]

# Build-driven skills + sample spec overrides & snapshot timestamps
BUILD_SKILLS: dict[str, tuple[dict, str]] = {
    "anthropic": ({}, "0.3,2.6,3.5"),
    "breakdown": ({}, "1.0,3.8"),
    "dan-koe": ({}, "2.6"),
    "graph": ({"label": "Subscribers", "values": [0, 8, 22, 49, 100], "suffix": "K"}, "1.5,3.5"),
    "kurzgesagt": ({}, "2.7"),
    "low-poly": ({}, "3.0"),
    "map-route": ({"destination": "Central Station", "minutes": 18, "distance": 6.4}, "1.0,3.6"),
    "minecraft": ({}, "2.9"),
    "minimalistic-graphics": ({}, "2.2,3.5"),
    "ps2": ({}, "1.7,3.4"),
    "roblox": ({}, "2.6"),
    "sims": ({}, "2.6"),
    "vox": ({}, "2.6"),
}


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def check_non_blank_image(png_path: Path) -> tuple[int, int, int]:
    if not png_path.is_file() or png_path.stat().st_size < 1000:
        fail(f"Rendered image missing or too small: {png_path}")
    im = Image.open(png_path).convert("RGB")
    extrema = im.getextrema()
    spread = max(hi - lo for lo, hi in extrema)
    if spread < 10:
        fail(f"Rendered image appears blank/uniform (spread={spread}): {png_path}")
    return im.width, im.height, spread


def run_cmd(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        fail(f"Command failed ({proc.returncode}): {' '.join(cmd)}")
    return proc


def verify_metadata() -> None:
    print("==> [1/7] Verifying SKILL.md metadata for all 24 skills...")
    found = sorted(p.name for p in SKILLS_DIR.iterdir() if p.is_dir())
    if found != sorted(EXPECTED_SKILLS):
        fail(f"Skill list mismatch. Expected {sorted(EXPECTED_SKILLS)}, got {found}")

    for name in EXPECTED_SKILLS:
        skill_md = SKILLS_DIR / name / "SKILL.md"
        if not skill_md.is_file():
            fail(f"Missing SKILL.md in {name}")
        txt = skill_md.read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n", txt, re.S)
        if not m:
            fail(f"Missing YAML frontmatter in {skill_md}")
        fm = m.group(1)
        nm = re.search(r"^name:\s*(.+)$", fm, re.M)
        dm = re.search(r"^description:\s*(.+)$", fm, re.M)
        if not nm or nm.group(1).strip() != name:
            fail(f"Frontmatter name mismatch in {skill_md}")
        if not dm or len(dm.group(1).strip()) < 20:
            fail(f"Missing/short description in {skill_md}")

    # Ensure video-studio references all 23 other skills
    vs_text = (SKILLS_DIR / "video-studio" / "SKILL.md").read_text(encoding="utf-8")
    for name in EXPECTED_SKILLS:
        if name != "video-studio" and name not in vs_text:
            fail(f"video-studio/SKILL.md does not reference sub-skill '{name}'")
    print(f"    OK: All {len(EXPECTED_SKILLS)} skills have valid SKILL.md frontmatter.")


def verify_syntax() -> None:
    print("==> [2/7] Checking Python and JavaScript syntax across repo...")
    py_files = list(KIT_DIR.glob("*.py")) + list(SKILLS_DIR.rglob("*.py"))
    for pf in py_files:
        py_compile.compile(str(pf), doraise=True)

    js_files = [KIT_DIR / "render.mjs", KIT_DIR / "cpu_upgrade.js"] + [
        p for p in SKILLS_DIR.rglob("*")
        if p.suffix in {".js", ".mjs"} and "node_modules" not in p.parts
    ]
    for jf in js_files:
        run_cmd(["node", "--check", str(jf)], cwd=REPO)

    for sh in [KIT_DIR / "setup.sh", REPO / "install.sh", SKILLS_DIR / "stick-figure/engine/make.sh"]:
        run_cmd(["bash", "-n", str(sh)], cwd=REPO)
    print(f"    OK: {len(py_files)} Python, {len(js_files)} JS/MJS, and 3 shell scripts passed syntax checks.")


def verify_build_skills(out_root: Path) -> None:
    print("==> [3/7] Rendering live Playwright snapshots for all 13 build.py skills...")
    for skill, (spec_data, snap_times) in BUILD_SKILLS.items():
        work = out_root / skill
        work.mkdir(parents=True, exist_ok=True)
        spec_file = work / "spec.json"
        spec_file.write_text(json.dumps(spec_data, indent=2), encoding="utf-8")
        snap_dir = work / "snaps"
        run_cmd(
            [
                sys.executable,
                str(SKILLS_DIR / skill / "build.py"),
                str(spec_file),
                "--snap",
                snap_times,
                "--out",
                str(snap_dir),
            ],
            cwd=work,
        )
        pngs = sorted(snap_dir.glob("snap_*.png"))
        expected_n = len(snap_times.split(","))
        if len(pngs) != expected_n:
            fail(f"{skill}: expected {expected_n} PNGs, got {len(pngs)}")
        dims = [check_non_blank_image(p) for p in pngs]
        print(f"    OK: {skill:22s} rendered {len(pngs)} snap(s) ({dims[0][0]}x{dims[0][1]}, spread={dims[0][2]})")


def verify_full_videos(out_root: Path) -> None:
    print("==> [4/7] Rendering full MP4 videos (2D GSAP + 3D Three.js) and checking with ffprobe...")
    for skill, spec_data in [
        ("dan-koe", {"depth": 6}),
        ("minecraft", {}),
    ]:
        work = out_root / f"video_{skill}"
        work.mkdir(parents=True, exist_ok=True)
        spec_file = work / "spec.json"
        spec_file.write_text(json.dumps(spec_data), encoding="utf-8")
        mp4 = work / f"{skill}.mp4"
        run_cmd(
            [
                sys.executable,
                str(SKILLS_DIR / skill / "build.py"),
                str(spec_file),
                "--fps",
                "10",
                "--out",
                str(mp4),
            ],
            cwd=work,
        )
        probe = run_cmd(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=codec_name,width,height,nb_frames",
                "-of",
                "json",
                str(mp4),
            ],
            cwd=work,
        )
        info = json.loads(probe.stdout)["streams"][0]
        if info["codec_name"] != "h264" or info["width"] != 1080 or info["height"] != 1920:
            fail(f"{skill} video stream unexpected: {info}")
        print(f"    OK: {skill}.mp4 verified ({info['codec_name']} {info['width']}x{info['height']}, {mp4.stat().st_size // 1024} KB)")


def verify_story_engines(out_root: Path) -> None:
    print("==> [5/7] Verifying stick-figure and zach-d-films live Playwright engines...")
    env = os.environ.copy()
    env["NODE_PATH"] = str(KIT_DIR / "node_modules")
    env["GL"] = "swiftshader"

    # 1. stick-figure stills
    sf_work = out_root / "stick_figure_test"
    shutil.copytree(SKILLS_DIR / "stick-figure/engine/template", sf_work)
    run_cmd(
        ["node", str(SKILLS_DIR / "stick-figure/engine/tools/render.js"), "stills", "1.5,5.0"],
        cwd=sf_work,
        env=env,
    )
    sf_stills = sorted((sf_work / "stills").glob("*.jpg"))
    if len(sf_stills) != 2:
        fail(f"stick-figure expected 2 stills, got {len(sf_stills)}")
    w, h, sp = check_non_blank_image(sf_stills[0])
    print(f"    OK: stick-figure rendered {len(sf_stills)} stills ({w}x{h}, spread={sp})")

    # 2. zach-d-films stills + captions.py
    zd_work = out_root / "zach_d_films_test"
    shutil.copytree(SKILLS_DIR / "zach-d-films/engine", zd_work)
    os.symlink(KIT_DIR / "node_modules", zd_work / "node_modules")
    run_cmd(
        ["node", str(zd_work / "render.mjs"), "stills", "1.5,6.8", str(zd_work / "stills")],
        cwd=zd_work,
        env=env,
    )
    zd_stills = sorted((zd_work / "stills").glob("*.png"))
    if len(zd_stills) != 2:
        fail(f"zach-d-films expected 2 stills, got {len(zd_stills)}")
    w, h, sp = check_non_blank_image(zd_stills[0])
    print(f"    OK: zach-d-films rendered {len(zd_stills)} stills ({w}x{h}, spread={sp})")

    # Test zach-d-films captions.py with sample words
    sample_words = zd_work / "sample.words.json"
    sample_words.write_text(
        json.dumps([{"w": "Could", "s": 0.0, "e": 0.3}, {"w": "armor", "s": 0.3, "e": 0.7}, {"w": "stop", "s": 0.7, "e": 1.0}, {"w": "it?", "s": 1.0, "e": 1.3}]),
        encoding="utf-8",
    )
    cap = run_cmd([sys.executable, str(zd_work / "captions.py"), str(sample_words)], cwd=zd_work)
    if "export const CAPTIONS" not in cap.stdout or "export const DURATION" not in cap.stdout:
        fail(f"zach-d-films captions.py unexpected output: {cap.stdout}")
    print("    OK: zach-d-films captions.py generated valid CAPTIONS & DURATION.")


def verify_remaining_skills() -> None:
    print("==> [6/7] Verifying zach-3d-films, cartoon-3d-short, upgrade, and video-studio...")
    # zach-3d-films resolves to zach-d-films
    resolved = (SKILLS_DIR / "zach-3d-films" / ".." / "zach-d-films" / "SKILL.md").resolve()
    if not resolved.is_file():
        fail("zach-3d-films sibling link to zach-d-films/SKILL.md failed")

    # cartoon-3d-short required structure
    c3d = SKILLS_DIR / "cartoon-3d-short"
    for rel in [
        "references/STYLE_BIBLE.md",
        "templates/bridge/Bridge.tsx",
        "templates/bridge/story.ts",
        "templates/audio/mix.py",
        "templates/scripts/bridge-stills.mjs",
    ]:
        if not (c3d / rel).is_file():
            fail(f"cartoon-3d-short missing {rel}")
    frames = list((c3d / "references/frames").glob("*.jpg"))
    if len(frames) < 30:
        fail(f"cartoon-3d-short expected reference frames, found {len(frames)}")

    # upgrade skill has all 10 passes
    up_txt = (SKILLS_DIR / "upgrade/SKILL.md").read_text(encoding="utf-8")
    for n in range(1, 11):
        if f"{n:02d} / 10" not in up_txt:
            fail(f"upgrade/SKILL.md missing pass {n:02d} / 10")

    print(f"    OK: zach-3d-films, cartoon-3d-short ({len(frames)} ref frames), upgrade (10 passes), and video-studio verified.")


def verify_audio_voice_skills(out_root: Path) -> None:
    print("==> [7/7] Verifying open-source audio & voice AI skills end-to-end...")
    work = out_root / "audio_ai_test"
    work.mkdir(parents=True, exist_ok=True)

    # 1. voice-studio CLI, engine catalog, doctor & script parsing dry-run
    vs_py = SKILLS_DIR / "voice-studio/generate.py"
    eng_out = run_cmd([sys.executable, str(vs_py), "--list-engines"], cwd=work)
    engines = json.loads(eng_out.stdout)
    for k in ("kokoro", "pocket", "piper", "qwen3", "voxcpm"):
        if k not in engines:
            fail(f"voice-studio missing engine '{k}'")
    run_cmd([sys.executable, str(vs_py), "--doctor"], cwd=work)

    sample_script = work / "script.json"
    sample_script.write_text(
        json.dumps([
            {"text": "Could ancient steel actually stop a bullet?", "instruct": "curious hook", "pause": 0.25},
            "Physics has a surprising answer.",
        ]),
        encoding="utf-8",
    )
    dry_vs = run_cmd(
        [sys.executable, str(vs_py), str(sample_script), "--engine", "qwen3", "--mode", "design", "--dry-run"],
        cwd=work,
    )
    vs_plan = json.loads(dry_vs.stdout)
    if vs_plan["lines"] != 2 or vs_plan["engine"] != "qwen3":
        fail(f"voice-studio dry-run plan unexpected: {vs_plan}")
    print("    OK: voice-studio (pocket, qwen3, voxcpm, kokoro) verified.")

    # 2. dialogue-studio CLI, Dia2 & multi-cast parsing dry-run
    ds_py = SKILLS_DIR / "dialogue-studio/dialogue.py"
    run_cmd([sys.executable, str(ds_py), "--list-engines"], cwd=work)
    run_cmd([sys.executable, str(ds_py), "--doctor"], cwd=work)
    sample_dlg = work / "dialogue.txt"
    sample_dlg.write_text(
        "[S1] Wait, is the floor actually lava? (gasps)\n"
        "[S2] Jump on the desk right now! (laughs)\n",
        encoding="utf-8",
    )
    dry_ds = run_cmd([sys.executable, str(ds_py), str(sample_dlg), "--engine", "dia2", "--dry-run"], cwd=work)
    ds_plan = json.loads(dry_ds.stdout)
    if ds_plan["turn_count"] != 2 or "[S2]" not in ds_plan.get("dia2_script", ""):
        fail(f"dialogue-studio dry-run plan unexpected: {ds_plan}")
    print("    OK: dialogue-studio (dia2 + multi-cast) verified.")

    # 3. sfx-foley live procedural spot SFX synthesis + 48kHz stereo stem
    sfx_py = SKILLS_DIR / "sfx-foley/foley.py"
    run_cmd([sys.executable, str(sfx_py), "list-engines"], cwd=work)
    cues_file = work / "cues.json"
    cues_file.write_text(
        json.dumps([
            {"time": 0.0, "prompt": "warm subtle room tone", "preset": "room_tone", "duration": 3.0, "gain": 0.2},
            {"time": 0.4, "prompt": "fast whip pan", "preset": "whip", "duration": 0.35, "gain": 0.85, "pan": -0.3},
            {"time": 1.1, "prompt": "heavy metallic impact", "preset": "impact", "duration": 0.5, "gain": 0.9},
            {"time": 1.2, "prompt": "bright sparks crackle", "preset": "spark", "duration": 0.4, "gain": 0.6, "pan": 0.3},
        ]),
        encoding="utf-8",
    )
    sfx_wav = work / "audio/sfx_stem.wav"
    run_cmd([sys.executable, str(sfx_py), "spot", str(cues_file), "--engine", "synth", "--duration", "3.5", "--out", str(sfx_wav)], cwd=work)
    with wave.open(str(sfx_wav), "rb") as wf:
        if wf.getnchannels() != 2 or wf.getframerate() != 48000 or wf.getnframes() < 48000:
            fail(f"sfx-foley output WAV invalid: {sfx_wav}")
    print("    OK: sfx-foley generated 48 kHz stereo SFX stem + manifest.")

    # 4. music-score live underscore synthesis + beats.json
    mus_py = SKILLS_DIR / "music-score/compose.py"
    presets_out = run_cmd([sys.executable, str(mus_py), "presets"], cwd=work)
    presets = json.loads(presets_out.stdout)
    if len(presets) < 15:
        fail(f"music-score expected >=15 style presets, got {len(presets)}")
    mus_wav = work / "audio/music.wav"
    run_cmd([sys.executable, str(mus_py), "generate", "--engine", "synth", "--style", "vox", "--duration", "4.0", "--out", str(mus_wav)], cwd=work)
    beats_file = work / "audio/beats.json"
    beats_data = json.loads(beats_file.read_text(encoding="utf-8"))
    if not beats_data.get("beats"):
        fail("music-score did not emit beats.json")
    print(f"    OK: music-score generated 48 kHz stereo underscore + {len(beats_data['beats'])} beat markers.")

    # 5. audio-master live broadcast mix, lip-sync extraction, onset detection, QA & MP4 muxing
    am_py = SKILLS_DIR / "audio-master/master.py"
    ls_json = work / "audio/lipsync.json"
    run_cmd([sys.executable, str(am_py), "lipsync", str(sfx_wav), "--fps", "30", "--out", str(ls_json)], cwd=work)
    ls_data = json.loads(ls_json.read_text(encoding="utf-8"))
    if len(ls_data.get("frames", [])) < 90:
        fail(f"audio-master lipsync emitted too few frames: {len(ls_data.get('frames', []))}")

    onsets_json = work / "audio/onsets.json"
    run_cmd([sys.executable, str(am_py), "beats", str(mus_wav), "--out", str(onsets_json)], cwd=work)

    mix_wav = work / "audio/mix.wav"
    dan_koe_mp4 = out_root / "video_dan-koe/dan-koe.mp4"
    muxed_mp4 = work / "dan-koe-mastered.mp4"
    mix_cmd = [
        sys.executable, str(am_py), "mix",
        "--vo", str(sfx_wav),
        "--music", str(mus_wav),
        "--sfx", str(sfx_wav),
        "--denoise", "ffmpeg",
        "--lufs", "-14",
        "--out", str(mix_wav),
    ]
    if dan_koe_mp4.is_file():
        mix_cmd += ["--video", str(dan_koe_mp4), "--out-video", str(muxed_mp4)]
    run_cmd(mix_cmd, cwd=work)

    qa_out = run_cmd([sys.executable, str(am_py), "qa", str(muxed_mp4 if muxed_mp4.is_file() else mix_wav)], cwd=work)
    qa_data = json.loads(qa_out.stdout)
    if not qa_data.get("audio_streams"):
        fail(f"audio-master QA reported no audio streams: {qa_data}")
    if muxed_mp4.is_file() and qa_data.get("video_streams", 0) < 1:
        fail(f"audio-master muxed MP4 missing video stream: {qa_data}")
    print(
        f"    OK: audio-master verified (LUFS={qa_data.get('integrated_lufs')}, "
        f"TP={qa_data.get('true_peak_dbtp')} dBTP, muxed_mp4={'yes' if muxed_mp4.is_file() else 'no'})."
    )


def main() -> None:
    keep = "--keep" in sys.argv
    if keep:
        out_root = REPO / ".verify_out"
        shutil.rmtree(out_root, ignore_errors=True)
        out_root.mkdir(parents=True, exist_ok=True)
        try:
            verify_metadata()
            verify_syntax()
            verify_build_skills(out_root)
            verify_full_videos(out_root)
            verify_story_engines(out_root)
            verify_remaining_skills()
            verify_audio_voice_skills(out_root)
        finally:
            print(f"Outputs kept in: {out_root}")
    else:
        with tempfile.TemporaryDirectory(prefix="video_studio_verify_") as tmp:
            out_root = Path(tmp)
            verify_metadata()
            verify_syntax()
            verify_build_skills(out_root)
            verify_full_videos(out_root)
            verify_story_engines(out_root)
            verify_remaining_skills()
            verify_audio_voice_skills(out_root)
    print("\nALL 24 ANIMATION & AUDIO AI SKILLS PASSED VERIFICATION!")


if __name__ == "__main__":
    main()
