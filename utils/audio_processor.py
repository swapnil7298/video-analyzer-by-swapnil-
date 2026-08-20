import yt_dlp
from pydub import AudioSegment
import os
import shutil

DOWNLOAD_DIR = 'downloads'
os.makedirs(DOWNLOAD_DIR,exist_ok = True)

# ── Locate ffmpeg/ffprobe ────────────────────────────────────────────────────
# winget installs ffmpeg to a deeply nested path that isn't on PATH until
# the shell is restarted.  We find it once at import time and tell both
# yt-dlp and pydub where it lives.
_FFMPEG_DIR = None

def _find_ffmpeg_dir():
    """Return the directory containing ffmpeg.exe, or None."""
    # 1. Already on PATH?
    ff = shutil.which("ffmpeg")
    if ff:
        return os.path.dirname(ff)
    # 2. Common winget install location
    winget_root = os.path.join(
        os.environ.get("LOCALAPPDATA", ""),
        "Microsoft", "WinGet", "Packages",
    )
    if os.path.isdir(winget_root):
        for root, dirs, files in os.walk(winget_root):
            if "ffmpeg.exe" in files:
                return root
    return None

_FFMPEG_DIR = _find_ffmpeg_dir()

if _FFMPEG_DIR:
    # Tell pydub where to find ffmpeg/ffprobe
    AudioSegment.converter = os.path.join(_FFMPEG_DIR, "ffmpeg.exe")
    AudioSegment.ffprobe   = os.path.join(_FFMPEG_DIR, "ffprobe.exe")
    # Also put it on PATH for any subprocess that might need it
    os.environ["PATH"] = _FFMPEG_DIR + os.pathsep + os.environ.get("PATH", "")

def download_youtube_audio(url :str) ->str:
    output_path = os.path.join(DOWNLOAD_DIR, "%(title)s.%(ext)s")
    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": output_path,
        # The "web"/"tv"/"ios"/"mweb" clients now gate their media URLs behind a
        # GVS PO token; without one YouTube serves the manifest but 403s the
        # actual bytes. "android" and "tv_simply" still hand out playable URLs.
        # Do NOT set a custom user_agent here — yt-dlp sends the UA that matches
        # whichever client answered, and overriding it re-triggers the 403.
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "tv_simply"],
            }
        },
        "socket_timeout": 30,
        "retries": 5,
        "http_headers": {
            "Accept-Language": "en-US,en;q=0.9",
        },
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
                "preferredquality": "192",
            }
        ],
        "quiet": True,
        "no_warnings": True,
    }
    if _FFMPEG_DIR:
        ydl_opts["ffmpeg_location"] = _FFMPEG_DIR
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)

        # FFmpegExtractAudio records the real post-conversion path here.
        # prepare_filename() still reports the pre-postprocessor extension.
        for download in info.get("requested_downloads") or []:
            if download.get("filepath"):
                return download["filepath"]

        return os.path.splitext(ydl.prepare_filename(info))[0] + ".wav"



def convert_to_wav(input_path: str) -> str:
    """Convert any audio/video file to WAV format using pydub."""
    output_path = os.path.splitext(input_path)[0] + "_converted.wav"
    audio = AudioSegment.from_file(input_path)
    audio = audio.set_channels(1).set_frame_rate(16000) #16khz
    audio.export(output_path, format="wav")
    return output_path



def chunk_audio(wav_path : str , chunk_minutes : int = 10) -> list:
    audio = AudioSegment.from_wav(wav_path)
    chunk_ms = chunk_minutes * 60 * 1000 

    chunks = []

    for i, start in enumerate(range(0,len(audio),chunk_ms)):
        chunk = audio[start : start + chunk_ms]
        chunk_path = f"{wav_path}_chunk_{i}.wav"
        chunk.export(chunk_path , format = "wav")

        chunks.append(chunk_path)
    
    return chunks 


def process_input(source: str) -> list:
    if source.startswith("http://") or source.startswith("https://"):
        print("Detected YouTube URL. Downloading audio...")
        wav_path = download_youtube_audio(source)
    else:
        print("Detected local file. Converting to WAV...")
        wav_path = convert_to_wav(source)

    print("Chunking audio...")
    chunks = chunk_audio(wav_path)
    print(f"Audio ready — {len(chunks)} chunk(s) created.")
    return chunks