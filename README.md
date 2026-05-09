# dlogm

Converts DJI Avata 2 D-Log M footage to Rec.709 using a 3D LUT and FFmpeg.
Each video is split into parallel segments to fully utilize all CPU threads.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- FFmpeg

```bash
sudo apt install ffmpeg
```

## Usage

Place `*_D.MP4` files and the `.cube` LUT file in the project folder, then run:

```bash
uv run main.py                          # all *_D.MP4 in the folder
uv run main.py file.MP4                 # specific file
uv run main.py file1.MP4 file2.MP4     # multiple files
```

Already converted files (with `_rec709` suffix) are skipped automatically.

Output files are saved alongside the originals with a `_rec709` suffix:

```
DJI_20260405115628_0001_D.MP4  →  DJI_20260405115628_0001_D_rec709.mp4
```

### Workers

```bash
uv run main.py -w 12       # 6-core / 12-thread CPU
uv run main.py --workers 6 # physical cores only
uv run main.py             # default: os.cpu_count()
```

Can be combined:

```bash
uv run main.py -w 12 file.MP4
```

## How it works

```
video.mp4 (120s, 12 workers)
  ├─ seg 1   0s– 10s  ──┐
  ├─ seg 2  10s– 20s    │
  ├─ ...                ├── parallel (FFmpeg × 6 at a time)
  └─ seg 12 110s–120s  ──┘
       ↓
  concat segments  (copy, no re-encode)
       ↓
  mux original audio
       ↓
  output_rec709.mp4
```

1. Video is split into N time segments (N = workers)
2. Segments are encoded in parallel with the LUT filter (max N/2 at a time to avoid OOM)
3. Segments are joined without re-encoding
4. Audio is copied from the original

Minimum segment length is 10 seconds — shorter videos get fewer workers automatically.

## Encoding settings

Edit `main.py` as needed:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `-crf` | `18` | Quality (0–51, lower = better, larger file) |
| `-preset` | `ultrafast` | Speed vs. file size (see below) |
| `-c:v` | `libx264` | Codec (`libx265` for better compression) |

### Preset: speed vs. file size

| preset | speed | file size | quality |
|--------|-------|-----------|---------|
| `slow` | slowest | smallest | CRF 18 |
| `fast` | ~3× faster | +15% | CRF 18 |
| `ultrafast` | fastest | +40% | CRF 18 |

CRF controls visual quality — it stays the same regardless of preset.
The preset only affects encoding speed and output file size.

## LUT

`DJI Avata 2 D-Log M to Rec.709 V1._.cube` — 33×33×33 3D LUT in DaVinci Resolve format.

---

# dlogm (česky)

Konvertuje DJI Avata 2 záběry z D-Log M do Rec.709 pomocí 3D LUT souboru a FFmpeg.
Každé video se zpracovává paralelně po segmentech — plně využívá všechna jádra CPU.

## Požadavky

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- FFmpeg

```bash
sudo apt install ffmpeg
```

## Použití

Vlož `*_D.MP4` soubory a `.cube` LUT soubor do složky projektu a spusť:

```bash
uv run main.py                          # všechna *_D.MP4 ve složce
uv run main.py soubor.MP4               # jedno konkrétní video
uv run main.py s1.MP4 s2.MP4           # více videí
```

Videa která už mají výstupní soubor (`_rec709`) jsou přeskočena automaticky.

Výstupní soubory se uloží vedle originálů s příponou `_rec709`:

```
DJI_20260405115628_0001_D.MP4  →  DJI_20260405115628_0001_D_rec709.mp4
```

### Počet vláken

```bash
uv run main.py -w 12       # 6jádrový / 12-vláknový procesor
uv run main.py --workers 6 # pouze fyzická jádra
uv run main.py             # výchozí: automaticky dle počtu CPU
```

Lze kombinovat:

```bash
uv run main.py -w 12 soubor.MP4
```

## Jak to funguje

```
video.mp4 (120s, 12 workers)
  ├─ seg 1   0s– 10s  ──┐
  ├─ seg 2  10s– 20s    │
  ├─ ...                ├── paralelně (FFmpeg × 6 najednou)
  └─ seg 12 110s–120s  ──┘
       ↓
  spojení segmentů  (bez překódování)
       ↓
  mux původního audia
       ↓
  výstup_rec709.mp4
```

1. Video se rozdělí na N časových úseků (N = počet workerů)
2. Segmenty se enkódují paralelně s LUT filtrem (max N/2 najednou kvůli RAM)
3. Segmenty se bez překódování sloučí dohromady
4. Audio se zkopíruje z originálu

Minimální délka segmentu je 10 sekund — kratší videa dostanou automaticky méně workerů.

## Nastavení enkódování

| Parametr | Výchozí | Popis |
|----------|---------|-------|
| `-crf` | `18` | Kvalita (0–51, nižší = lepší, větší soubor) |
| `-preset` | `ultrafast` | Rychlost vs. velikost souboru |
| `-c:v` | `libx264` | Kodek (`libx265` pro lepší kompresi) |

### Preset: rychlost vs. velikost

| preset | čas | velikost souboru | kvalita |
|--------|-----|-----------------|---------|
| `slow` | nejpomalejší | nejmenší | CRF 18 |
| `fast` | ~3× rychlejší | +15 % | CRF 18 |
| `ultrafast` | nejrychlejší | +40 % | CRF 18 |

CRF hodnota řídí vizuální kvalitu — ta zůstává stejná bez ohledu na preset.

## LUT

`DJI Avata 2 D-Log M to Rec.709 V1._.cube` — 33×33×33 3D LUT ve formátu DaVinci Resolve.
