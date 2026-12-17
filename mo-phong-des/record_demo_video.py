"""Production offline MP4 renderer for replay_des_4lines.html (Playwright + WebCodecs/CDP + ffmpeg).

Drives the exact same 8-scene Director Tour or 1st/3rd-person vehicle camera built into
bao-cao/replay_des_4lines.html deterministically frame-by-frame (zero dropped frames,
zero cursor artifacts, locked 30/60 fps H.264 yuv420p +faststart).

Fast path (default): In-browser WebCodecs VideoEncoder (hardware H.264 Annex-B directly from
the WebGL canvas — zero GPU->CPU pixel readback, ~20-40x faster than CDP screenshots) muxed
losslessly into MP4 via `ffmpeg -c:v copy`. Automatically falls back to CDP MJPEG/PNG pipe
+ `libx264` if WebCodecs H.264 is unavailable or `--cdp-pipe` is passed.

Examples:
  py -X utf8 mo-phong-des/record_demo_video.py
  py -X utf8 mo-phong-des/record_demo_video.py --width 1920 --height 1080 --fps 30
  py -X utf8 mo-phong-des/record_demo_video.py --mode follow --fleet CTU --pov 1st --duration 25 --out ctu_fpv.mp4
"""

from __future__ import annotations

import argparse
import base64
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
import project_paths as pp  # noqa: E402


def find_chromium() -> str:
    cands = sorted(
        (Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright").glob(
            "chromium-*/chrome-win*/chrome.exe"
        ),
        reverse=True,
    )
    if not cands:
        raise FileNotFoundError(
            "Playwright Chromium not found under LOCALAPPDATA/ms-playwright. Run `playwright install chromium`."
        )
    return str(cands[0])


def find_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise FileNotFoundError("ffmpeg not found on PATH. Install FFmpeg first.")
    return exe


def _launch_browser_with_webgl(p, chromium_exe: str, html_path: Path, width: int, height: int, software_gl: bool):
    """Launch Chromium with hardware ANGLE first (faster on Windows), auto-falling back to SwiftShader."""
    attempts = (
        [("--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader")]
        if software_gl
        else [
            ("--use-gl=angle", "--ignore-gpu-blocklist"),
            ("--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"),
        ]
    )
    last_err: Exception | None = None
    for gl_args in attempts:
        browser = p.chromium.launch(
            executable_path=chromium_exe,
            headless=True,
            args=list(gl_args),
        )
        page = browser.new_page(viewport={"width": width, "height": height})
        try:
            page.goto(html_path.as_uri(), wait_until="domcontentloaded", timeout=60000)
            page.wait_for_selector("#donut-grid svg", timeout=30000)
            page.wait_for_function("() => typeof threeOk !== 'undefined' && threeOk", timeout=15000)
            return browser, page
        except Exception as exc:  # pragma: no cover - fallback path
            last_err = exc
            browser.close()
    raise RuntimeError(f"Failed to initialize WebGL in headless Chromium: {last_err}")


def _probe_webcodecs_h264(page, width: int, height: int, fps: int, bitrate: int) -> dict | None:
    return page.evaluate(
        """async ([w, h, fps, br]) => {
            if (typeof VideoEncoder === 'undefined' || typeof VideoFrame === 'undefined') return null;
            for (const codec of ['avc1.64002a', 'avc1.4d002a', 'avc1.42002a']) {
                for (const acc of ['prefer-hardware', 'prefer-software']) {
                    try {
                        const cfg = {
                            codec, width: w, height: h, bitrate: br, framerate: fps,
                            hardwareAcceleration: acc, avc: { format: 'annexb' },
                        };
                        const sup = await VideoEncoder.isConfigSupported(cfg);
                        if (sup && sup.supported) return cfg;
                    } catch (_) {}
                }
            }
            return null;
        }""",
        [width, height, fps, bitrate],
    )


def _render_via_webcodecs(
    page,
    ffmpeg_exe: str,
    out_path: Path,
    enc_cfg: dict,
    args: argparse.Namespace,
    scenes: list[dict],
    total_frames: int,
    duration_s: float,
) -> None:
    ff_cmd = [
        ffmpeg_exe,
        "-y",
        "-loglevel",
        "warning",
        "-fflags",
        "+genpts",
        "-f",
        "h264",
        "-framerate",
        str(args.fps),
        "-i",
        "-",
        "-c:v",
        "copy",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    state = {"bytes": 0, "err": None}

    def push_b64(b64_chunk: str) -> None:
        if state["err"] is not None:
            return
        try:
            raw = base64.b64decode(b64_chunk)
            proc.stdin.write(raw)  # type: ignore[union-attr]
            state["bytes"] += len(raw)
        except Exception as exc:  # pragma: no cover
            state["err"] = exc

    def log_progress(fi: int, t_vid: float, fps_real: float, eta_s: float, q_sz: int) -> None:
        mb = state["bytes"] / (1024 * 1024)
        print(
            f"[{fi}/{total_frames}] t={t_vid:.1f}s/{duration_s:.1f}s | {fps_real:.1f} fps | {mb:.1f} MB | q={q_sz} | ETA {eta_s:.0f}s",
            flush=True,
        )

    page.expose_function("_pyPushH264", push_b64)
    page.expose_function("_pyLogProg", log_progress)
    print(
        f"WebCodecs H.264 ({enc_cfg['codec']}, {enc_cfg['hardwareAcceleration']}, {enc_cfg['bitrate'] // 1_000_000} Mbps) -> {out_path.name}",
        flush=True,
    )
    try:
        page.evaluate(
            """async (cfg) => {
                const { encCfg, mode, speed, startSim, fps, totalFrames, scenes } = cfg;
                const dtReal = 1.0 / fps;
                const frameUs = Math.round(1_000_000 / fps);
                let pendingParts = [];
                let pendingBytes = 0;
                let encError = null;

                async function flushChunks() {
                    if (!pendingBytes) return;
                    const merged = new Uint8Array(pendingBytes);
                    let off = 0;
                    for (const p of pendingParts) { merged.set(p, off); off += p.byteLength; }
                    pendingParts = [];
                    pendingBytes = 0;
                    let bin = '';
                    const step = 0x8000;
                    for (let i = 0; i < merged.length; i += step) {
                        bin += String.fromCharCode.apply(null, merged.subarray(i, i + step));
                    }
                    await window._pyPushH264(btoa(bin));
                }

                const encoder = new VideoEncoder({
                    output: (chunk) => {
                        const buf = new Uint8Array(chunk.byteLength);
                        chunk.copyTo(buf);
                        pendingParts.push(buf);
                        pendingBytes += buf.byteLength;
                    },
                    error: (e) => { encError = e; },
                });
                encoder.configure(encCfg);

                const canvas = renderer.domElement;
                let simT = startSim;
                const tStart = performance.now();
                const logEvery = Math.max(1, fps * 5);

                for (let fi = 0; fi < totalFrames; fi++) {
                    if (encError) throw encError;
                    const tVid = fi * dtReal;
                    if (mode === 'tour') {
                        let spd = 3.0;
                        for (let s = 0; s < scenes.length; s++) {
                            if (tVid < scenes[s].t1) { spd = Number(scenes[s].speed || 3.0); break; }
                        }
                        simT += dtReal * spd;
                        simTime = simT;
                        videoTour.active = true;
                        videoTour.elapsedS = tVid;
                        renderFrame(false);
                    } else {
                        simT += dtReal * speed;
                        window._lastTickDt = dtReal;
                        simTime = simT;
                        renderFrame(false);
                    }

                    const vf = new VideoFrame(canvas, { timestamp: fi * frameUs, duration: frameUs });
                    encoder.encode(vf, { keyFrame: (fi % (fps * 2)) === 0 });
                    vf.close();

                    while (encoder.encodeQueueSize > 4) {
                        if (encError) throw encError;
                        await new Promise(r => setTimeout(r, 4));
                    }
                    if (pendingBytes >= 262144) {
                        await flushChunks();
                    }
                    if ((fi + 1) % logEvery === 0 || fi + 1 === totalFrames) {
                        await flushChunks();
                        const el = Math.max(0.001, (performance.now() - tStart) / 1000);
                        const fpsReal = (fi + 1) / el;
                        const eta = (totalFrames - fi - 1) / Math.max(0.01, fpsReal);
                        await window._pyLogProg(fi + 1, tVid, fpsReal, eta, encoder.encodeQueueSize);
                    }
                }
                await Promise.race([
                    encoder.flush(),
                    new Promise((_, rej) => setTimeout(() => rej(new Error('VideoEncoder.flush timeout')), 15000)),
                ]);
                encoder.close();
                if (encError) throw encError;
                await flushChunks();
            }""",
            {
                "encCfg": enc_cfg,
                "mode": args.mode,
                "speed": float(args.speed),
                "startSim": float(args.start_sim),
                "fps": int(args.fps),
                "totalFrames": int(total_frames),
                "scenes": scenes,
            },
        )
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if state["err"] is not None:
        raise RuntimeError(f"Error piping H.264 stream to ffmpeg: {state['err']}")
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")


def _render_via_cdp(
    page,
    ffmpeg_exe: str,
    out_path: Path,
    args: argparse.Namespace,
    scenes: list[dict],
    total_frames: int,
    duration_s: float,
) -> None:
    cdp = page.context.new_cdp_session(page)
    use_png = bool(args.png_pipe)
    ff_cmd = [
        ffmpeg_exe,
        "-y",
        "-loglevel",
        "warning",
        "-f",
        "image2pipe",
        "-vcodec",
        "png" if use_png else "mjpeg",
        "-framerate",
        str(args.fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        args.preset,
        "-crf",
        str(args.crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    dt_real = 1.0 / float(args.fps)
    sim_t = float(args.start_sim)
    cdp_params = (
        {"format": "png", "fromSurface": True}
        if use_png
        else {"format": "jpeg", "quality": 96, "fromSurface": True}
    )
    t_start = time.perf_counter()
    try:
        for fi in range(total_frames):
            t_vid = fi * dt_real
            if args.mode == "tour":
                spd = 3.0
                for sc in scenes:
                    if t_vid < sc["t1"]:
                        spd = float(sc.get("speed", 3.0))
                        break
                sim_t += dt_real * spd
                page.evaluate(
                    """([tSim, tTour]) => {
                        simTime = tSim;
                        videoTour.active = true;
                        videoTour.elapsedS = tTour;
                        renderFrame(false);
                    }""",
                    [sim_t, t_vid],
                )
            else:
                sim_t += dt_real * float(args.speed)
                page.evaluate(
                    """([tSim, dtStep]) => {
                        window._lastTickDt = dtStep;
                        simTime = tSim;
                        renderFrame(false);
                    }""",
                    [sim_t, dt_real],
                )
            shot = cdp.send("Page.captureScreenshot", cdp_params)
            proc.stdin.write(base64.b64decode(shot["data"]))
            if (fi + 1) % max(1, args.fps * 5) == 0 or fi + 1 == total_frames:
                elapsed = max(0.001, time.perf_counter() - t_start)
                fps_real = (fi + 1) / elapsed
                eta_s = (total_frames - fi - 1) / max(0.01, fps_real)
                print(
                    f"[{fi + 1}/{total_frames}] t={t_vid:.1f}s/{duration_s:.1f}s | {fps_real:.2f} fps | ETA {eta_s:.0f}s",
                    flush=True,
                )
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg exited with code {rc}")


def record_video(args: argparse.Namespace) -> Path:
    html_path = Path(args.html).resolve()
    if not html_path.exists():
        raise FileNotFoundError(f"Replay HTML not found: {html_path}")
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    chromium_exe = find_chromium()
    ffmpeg_exe = find_ffmpeg()

    with sync_playwright() as p:
        browser, page = _launch_browser_with_webgl(
            p, chromium_exe, html_path, args.width, args.height, bool(args.software_gl)
        )
        try:
            tour_dur = page.evaluate(
                """([startSim, hideBar]) => {
                    playing = false;
                    simTime = startSim;
                    setCleanViewMode(true);
                    playing = false;
                    syncPlayButtons();
                    if (hideBar) {
                        const bar = document.getElementById('clean-view-bar');
                        const dock = document.getElementById('veh-cam-dock');
                        if (bar) bar.style.display = 'none';
                        if (dock) dock.style.display = 'none';
                    }
                    renderFrame(true);
                    return window.VIDEO_TOUR_DURATION_S || 126;
                }""",
                [float(args.start_sim), bool(args.hide_bar)],
            )

            duration_s = float(args.duration) if args.duration > 0 else float(tour_dur)
            total_frames = max(1, int(round(duration_s * args.fps)))

            if args.mode == "follow":
                page.evaluate(
                    """([fleet, pov]) => {
                        window.setFollowVehicle(fleet, pov);
                        const dock = document.getElementById('veh-cam-dock');
                        if (dock) dock.style.display = 'none';
                    }""",
                    [args.fleet, args.pov],
                )
                scenes: list[dict] = []
            else:
                scenes = page.evaluate("() => window.VIDEO_TOUR_SCENES || []")

            default_br = 10_000_000 if args.width >= 1920 else 6_000_000
            bitrate = int(args.bitrate) if args.bitrate > 0 else default_br
            enc_cfg = (
                None
                if (args.cdp_pipe or args.png_pipe)
                else _probe_webcodecs_h264(page, args.width, args.height, args.fps, bitrate)
            )
            if enc_cfg is not None:
                _render_via_webcodecs(page, ffmpeg_exe, out_path, enc_cfg, args, scenes, total_frames, duration_s)
            else:
                _render_via_cdp(page, ffmpeg_exe, out_path, args, scenes, total_frames, duration_s)
        finally:
            browser.close()

    print(f"Rendered {out_path} ({out_path.stat().st_size:,} bytes)")
    return out_path


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Render production MP4 from replay_des_4lines.html")
    ap.add_argument("--html", default=str(pp.REPLAY_HTML), help="Path to replay_des_4lines.html")
    ap.add_argument(
        "--out",
        default=str(pp.REPORT_DIR / "video_mo_phong_4lines_AMS.mp4"),
        help="Output .mp4 path (ignored by .gitignore *.mp4)",
    )
    ap.add_argument("--mode", choices=["tour", "follow"], default="tour", help="Director tour or single-vehicle POV")
    ap.add_argument("--fleet", choices=["ACR", "CTU", "AGV", "AMM"], default="CTU", help="Fleet for --mode follow")
    ap.add_argument("--pov", choices=["3rd", "1st"], default="3rd", help="Camera POV for --mode follow")
    ap.add_argument("--speed", type=float, default=3.0, help="Sim speed multiplier for --mode follow")
    ap.add_argument("--start-sim", type=float, default=3600.0, help="Initial simulation timestamp (s)")
    ap.add_argument("--duration", type=float, default=0.0, help="Duration in seconds (0 = full Tour duration)")
    ap.add_argument("--width", type=int, default=1280, help="Video width (default 1280)")
    ap.add_argument("--height", type=int, default=720, help="Video height (default 720)")
    ap.add_argument("--fps", type=int, default=30, help="Output frame rate (default 30)")
    ap.add_argument("--bitrate", type=int, default=0, help="WebCodecs target bitrate in bps (0 = auto 6M/10M)")
    ap.add_argument("--crf", type=int, default=18, help="libx264 CRF when using --cdp-pipe (default 18)")
    ap.add_argument("--preset", default="medium", help="libx264 preset when using --cdp-pipe (default medium)")
    ap.add_argument("--hide-bar", action="store_true", default=True, help="Hide Clean View pill bar in MP4")
    ap.add_argument("--cdp-pipe", action="store_true", default=False, help="Force slower CDP screenshot pipe + libx264")
    ap.add_argument("--png-pipe", action="store_true", default=False, help="Force lossless PNG CDP pipe + libx264")
    ap.add_argument("--software-gl", action="store_true", default=False, help="Force SwiftShader CPU WebGL")
    return ap.parse_args()


if __name__ == "__main__":
    record_video(parse_args())
