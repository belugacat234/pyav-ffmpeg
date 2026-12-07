"""Checks a PyAV wheel built against the LGPL-only FFmpeg: licence, no x264/x265, and that the codecs
aiortc and LatencyRelay use are present and work. Exits non-zero on any failure."""
import fractions
import pathlib
import sys

import av
import av._core as core

problems = []
meta = core.library_meta
first = next(iter(meta.values()))
configuration = first.get("configuration", "")
licence = first.get("license", "")
print("av", av.__version__)
print("licence:", licence)
print("configure:", configuration)
for name, info in sorted(meta.items()):
    print(f"  {name} {'.'.join(map(str, info.get('version', ())))}  {info.get('license')}")
if not licence.startswith("LGPL"):
    problems.append(f"licence is {licence!r}")
stripped = configuration.replace("--disable-libx264", "").replace("--disable-libx265", "")
for word in ("x264", "x265", "--enable-gpl", "--enable-nonfree"):
    if word in stripped:
        problems.append(f"configuration contains {word}")

libs = pathlib.Path(av.__file__).resolve().parent.parent / "av.libs"
dlls = sorted(p.name for p in libs.glob("*.dll")) if libs.is_dir() else []
print("av.libs:", *dlls, sep="\n  ")
if any(n.lower().startswith("libx26") for n in dlls):
    problems.append("libx264/libx265 DLL in av.libs")

# What aiortc 1.15 and LatencyRelay open by name.
encoders = ["h264_amf", "h264_nvenc", "h264_qsv", "h264_mf", "libvpx", "libopus", "pcm_alaw", "pcm_mulaw", "g722"]
decoders = ["h264", "libvpx", "vp8", "libopus", "pcm_alaw", "pcm_mulaw", "g722"]
for name in encoders:
    try:
        av.Codec(name, "w")
    except Exception as exc:  # noqa: BLE001
        problems.append(f"encoder {name} missing: {exc}")
for name in decoders:
    try:
        av.Codec(name, "r")
    except Exception as exc:  # noqa: BLE001
        problems.append(f"decoder {name} missing: {exc}")

try:  # capture path: BGRA -> YUV420p (swscale)
    f = av.VideoFrame(width=64, height=36, format="bgra")
    f.reformat(width=32, height=18, format="yuv420p")
except Exception as exc:  # noqa: BLE001
    problems.append(f"reformat failed: {exc}")
try:  # audio path: AudioResampler (swresample / avfilter)
    r = av.AudioResampler(format="s16", layout="stereo", rate=48000)
    a = av.AudioFrame(format="flt", layout="stereo", samples=960)
    a.sample_rate = 48000
    a.pts = 0
    r.resample(a)
except Exception as exc:  # noqa: BLE001
    problems.append(f"AudioResampler failed: {exc}")
try:  # VP8 software fallback, as aiortc opens it
    c = av.CodecContext.create("libvpx", "w")
    c.width, c.height, c.pix_fmt = 64, 36, "yuv420p"
    c.bit_rate = 500_000
    c.framerate = fractions.Fraction(30, 1)
    c.time_base = fractions.Fraction(1, 30)
    vf = av.VideoFrame(width=64, height=36, format="yuv420p")
    vf.pts = 0
    if not list(c.encode(vf)) + list(c.encode(None)):
        problems.append("libvpx produced no packets")
except Exception as exc:  # noqa: BLE001
    problems.append(f"libvpx encode failed: {exc}")
try:  # Opus, as aiortc opens it
    c = av.CodecContext.create("libopus", "w")
    c.bit_rate, c.format, c.layout, c.sample_rate = 96000, "s16", "stereo", 48000
    c.time_base = fractions.Fraction(1, 48000)
    af = av.AudioFrame(format="s16", layout="stereo", samples=960)
    af.sample_rate = 48000
    af.pts = 0
    list(c.encode(af))
except Exception as exc:  # noqa: BLE001
    problems.append(f"libopus encode failed: {exc}")

if problems:
    print("FAILED:", *problems, sep="\n  ")
    sys.exit(1)
print("wheel check passed")
