# dlogm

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
uv run main.py                                    # všechna *_D.MP4 ve složce
uv run main.py DJI_20260405115628_0001_D.MP4      # jedno konkrétní video
uv run main.py DJI_...0006_D.MP4 DJI_...0007_D.MP4  # více videí
```

Výstupní soubory se uloží vedle originálů s příponou `_rec709`:

```
DJI_20260405115628_0001_D.MP4  →  DJI_20260405115628_0001_D_rec709.mp4
```

### Počet vláken

```bash
uv run main.py -w 12       # 6jádrový / 12-vláknový procesor
uv run main.py --workers 6 # pouze fyzická jádra
uv run main.py             # výchozí: automaticky dle počtu CPU (os.cpu_count())
```

Lze kombinovat:

```bash
uv run main.py -w 12 DJI_20260405115628_0001_D.MP4
```

Pro 6jádrový / 12-vláknový procesor je `-w 12` optimální.

## Jak to funguje

```
video.mp4 (120s, 12 vláken)
  ├─ seg 1  0s–10s  ──┐
  ├─ seg 2  10s–20s   │
  ├─ ...              ├── paralelně (FFmpeg × 12)
  └─ seg 12 110s–120s ┘
       ↓
  spojení segmentů  (-c copy, bez překódování)
       ↓
  mux původního audia
       ↓
  output_rec709.mp4
```

1. Video se rozdělí na N časových úseků (N = počet vláken)
2. Každý úsek se enkóduje samostatně s LUT filtrem
3. Segmenty se bez překódování slepit dohromady
4. Audio se zkopíruje z originálu

Minimální délka segmentu je 10 sekund — kratší videa dostanou automaticky méně vláken.

## Nastavení enkódování

Uprav `main.py` dle potřeby:

| Parametr | Výchozí | Popis |
|----------|---------|-------|
| `-crf` | `18` | Kvalita (0–51, nižší = lepší, větší soubor) |
| `-preset` | `ultrafast` | Rychlost vs. velikost souboru (viz níže) |
| `-c:v` | `libx264` | Video kodek (`libx265` pro lepší kompresi) |

### Preset: rychlost vs. velikost

| preset | čas | velikost souboru | kvalita |
|--------|-----|-----------------|---------|
| `slow` | nejpomalejší | nejmenší | CRF 18 |
| `fast` | ~3× rychlejší | +15 % | CRF 18 |
| `ultrafast` | nejrychlejší | +40 % | CRF 18 |

CRF hodnota řídí vizuální kvalitu — ta zůstává stejná bez ohledu na preset.
Preset ovlivňuje pouze rychlost enkódování a velikost výstupního souboru.

## LUT

`DJI Avata 2 D-Log M to Rec.709 V1._.cube` — 33×33×33 3D LUT ve formátu DaVinci Resolve.
