import argparse
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TaskID, TextColumn, TimeElapsedColumn

console = Console()

LUT_FILE = "DJI Avata 2 D-Log M to Rec.709 V1._.cube"
MIN_SEGMENT_SECONDS = 10


def get_duration(video: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error",
         "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1",
         str(video)],
        text=True, capture_output=True, check=True,
    )
    return float(result.stdout.strip())


def get_fps(video: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=r_frame_rate",
         "-of", "default=noprint_wrappers=1:nokey=1",
         str(video)],
        text=True, capture_output=True, check=True,
    )
    num, den = result.stdout.strip().split("/")
    return float(num) / float(den)


def encode_segment(
    input_path: Path,
    lut_escaped: str,
    start: float,
    duration: float,
    output_path: Path,
    label: str,
    progress: Progress,
    task_id: TaskID,
    overall_id: TaskID,
) -> Path:
    cmd = [
        "ffmpeg",
        "-ss", str(start),
        "-i", str(input_path),
        "-t", str(duration),
        "-vf", f"lut3d='{lut_escaped}'",
        "-c:v", "libx264",
        "-crf", "18",
        "-preset", "ultrafast",
        "-pix_fmt", "yuv420p",
        "-an",
        "-progress", "pipe:1",
        "-y", str(output_path),
    ]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    prev = 0
    for line in proc.stdout:
        if line.startswith("frame="):
            try:
                frame = int(line.split("=")[1])
                progress.update(task_id, completed=frame)
                progress.advance(overall_id, advance=frame - prev)
                prev = frame
            except ValueError:
                pass
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"{label}: {proc.stderr.read()[-400:]}")
    return output_path


def fmt(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s" if m else f"{s}s"


def convert(input_path: Path, lut_path: Path, workers: int, video_duration: float, fps: float) -> Path:
    output_path = input_path.with_stem(input_path.stem + "_rec709").with_suffix(".mp4")
    lut_escaped = str(lut_path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

    workers = min(workers, max(1, int(video_duration / MIN_SEGMENT_SECONDS)))
    seg_duration = video_duration / workers
    concurrent = max(1, workers // 2)
    seg_frames = max(1, round(seg_duration * fps))

    console.print(f"\n[bold]{input_path.name}[/bold]  ({fmt(video_duration)}, {fps:.2f}fps)  →  {workers} segmentů")

    seg_paths = [None] * workers
    seg_start = time.monotonic()

    progress = Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=30),
        MofNCompleteColumn(),
        TextColumn("•"),
        TimeElapsedColumn(),
        console=console,
    )
    overall = progress.add_task("[cyan]celkem", total=workers * seg_frames)
    seg_tasks: dict[int, TaskID] = {}

    with tempfile.TemporaryDirectory(dir=input_path.parent) as tmp_str:
        tmp = Path(tmp_str)
        for i in range(workers):
            seg_paths[i] = tmp / f"seg_{i:03d}.mp4"

        with progress:
            for i in range(workers):
                seg_tasks[i] = progress.add_task(
                    f"[dim]seg {i+1:2d}/{workers}[/dim]",
                    total=seg_frames, completed=0,
                )

            with ThreadPoolExecutor(max_workers=concurrent) as pool:
                futures = {
                    pool.submit(
                        encode_segment,
                        input_path, lut_escaped,
                        i * seg_duration, seg_duration,
                        seg_paths[i],
                        f"seg {i+1}/{workers}",
                        progress, seg_tasks[i], overall,
                    ): i
                    for i in range(workers)
                }

                for future in as_completed(futures):
                    future.result()
                    i = futures[future]
                    progress.update(seg_tasks[i], completed=seg_frames,
                                    description=f"[green]seg {i+1:2d}/{workers}[/green]")
                    # overall already tracks frames, just update description


                    done = sum(1 for f in futures if f.done())
                    elapsed = time.monotonic() - seg_start
                    if done >= concurrent and done < workers:
                        batches_done = done / concurrent
                        eta = (elapsed / batches_done) * ((workers - done) / concurrent)
                        progress.update(overall,
                                        description=f"[cyan]segmenty  ETA ~{fmt(eta)}[/cyan]")

        concat_list = tmp / "concat.txt"
        concat_list.write_text("\n".join(f"file '{p}'" for p in seg_paths))

        video_joined = tmp / "video.mp4"
        console.print("  Spojuji segmenty...")
        subprocess.run(
            ["ffmpeg", "-f", "concat", "-safe", "0",
             "-i", str(concat_list), "-c", "copy", "-y", str(video_joined)],
            text=True, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True,
        )

        console.print(f"  Muxuji audio → {output_path.name}")
        subprocess.run(
            ["ffmpeg",
             "-i", str(video_joined),
             "-i", str(input_path),
             "-map", "0:v:0", "-map", "1:a?",
             "-movflags", "+faststart",
             "-c", "copy", "-y", str(output_path)],
            text=True, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True,
        )

    total = time.monotonic() - seg_start
    speed = video_duration / total if total > 0 else 0
    console.print(f"  [green]✓[/green] {output_path.name}  [dim]({fmt(total)}, {speed:.1f}×)[/dim]")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Convert D-Log M videos to Rec.709 using a .cube LUT.")
    parser.add_argument("-w", "--workers", type=int, default=os.cpu_count() or 4,
                        help="parallel segments per file (default: cpu count)")
    parser.add_argument("videos", nargs="*", type=Path,
                        help="video files to convert (default: all *_D.MP4 in project folder)")
    args = parser.parse_args()

    project_dir = Path(__file__).parent
    lut_path = project_dir / LUT_FILE

    if not lut_path.exists():
        console.print(f"[red]LUT soubor nenalezen:[/red] {lut_path}", highlight=False)
        sys.exit(1)

    if args.videos:
        missing = [v for v in args.videos if not v.exists()]
        if missing:
            for v in missing:
                console.print(f"[red]Soubor nenalezen:[/red] {v}", highlight=False)
            sys.exit(1)
        videos = sorted(args.videos)
    else:
        videos = sorted(project_dir.glob("*_D.MP4"))

    if not videos:
        console.print("[red]Žádná *_D.MP4 videa nenalezena.[/red]")
        sys.exit(1)

    console.print("Zjišťuji délky a FPS videí...")
    durations = {v: get_duration(v) for v in videos}
    fps_map = {v: get_fps(v) for v in videos}

    def out(v: Path) -> Path:
        return v.with_stem(v.stem + "_rec709").with_suffix(".mp4")

    pending = [v for v in videos if not out(v).exists()]
    skipped = len(videos) - len(pending)
    if skipped:
        console.print(f"[dim]Přeskočeno {skipped} (již hotovo).[/dim]")
    if not pending:
        console.print("[green]Vše hotovo.[/green]")
        return

    total_footage = sum(durations[v] for v in pending)
    n = len(pending)
    label = "video" if n == 1 else ("videa" if n < 5 else "videí")
    console.print(f"Ke zpracování: [bold]{n} {label}[/bold]  |  záběrů: [bold]{fmt(total_footage)}[/bold]  |  {args.workers} workers")

    run_start = time.monotonic()
    encoded_so_far = 0.0
    failed = []

    for i, video in enumerate(pending, 1):
        dur = durations[video]
        fps = fps_map[video]
        try:
            convert(video, lut_path, args.workers, dur, fps)
            encoded_so_far += dur
            elapsed = time.monotonic() - run_start
            remaining = total_footage - encoded_so_far
            if remaining > 0:
                speed = encoded_so_far / elapsed
                eta = remaining / speed if speed > 0 else 0
                console.print(
                    f"  [dim][{i}/{n}] hotovo {fmt(encoded_so_far)} z {fmt(total_footage)}"
                    f"  |  běží {fmt(elapsed)}  |  ETA ~{fmt(eta)}[/dim]\n"
                )
        except (RuntimeError, subprocess.CalledProcessError) as e:
            console.print(f"[red]ERROR:[/red] {e}")
            failed.append(video)

    total_elapsed = time.monotonic() - run_start
    speed = total_footage / total_elapsed if total_elapsed > 0 else 0
    console.print(
        f"\n[bold green]Hotovo.[/bold green] {n - len(failed)}/{n} videí"
        f"  |  {fmt(total_elapsed)}  |  průměrná rychlost {speed:.1f}×"
    )

    if failed:
        console.print(f"[red]{len(failed)} soubor(ů) selhal.[/red]")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    finally:
        print("\033[?25h\033[?1049l", end="", flush=True)
        subprocess.run(["stty", "sane"], capture_output=True)
