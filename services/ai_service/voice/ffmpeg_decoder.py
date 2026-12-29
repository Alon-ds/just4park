"""Convert browser recordings (WebM/Ogg/MP4/WAV) to 16 kHz mono signed 16-bit PCM using ffmpeg.

Audio goes through pipes only: nothing is written to disk. Requires the `ffmpeg` binary on PATH.
"""

import asyncio
from collections.abc import Awaitable, Callable

from services.ai_service.voice.transcribe import PCM_SAMPLE_RATE

FFMPEG_ARGS = [
    "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
    "-i", "pipe:0", "-vn", "-f", "s16le", "-acodec", "pcm_s16le",
    "-ac", "1", "-ar", str(PCM_SAMPLE_RATE), "pipe:1",
]  # fmt: skip
# 20 s client cap, with headroom: 30 s of 16 kHz 16-bit mono.
MAX_PCM_BYTES = 30 * PCM_SAMPLE_RATE * 2

Runner = Callable[[list[str], bytes, float], Awaitable[bytes]]


class DecodeError(Exception):
    """The audio could not be decoded."""

    pass


async def run_subprocess(args: list[str], data: bytes, timeout: float) -> bytes:
    """Run a command (ffmpeg), give it the data on its input and return its output, within a time
    limit. A missing program or a failure raises DecodeError.
    """
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError:
        raise DecodeError("ffmpeg is not available") from None
    try:
        out, _ = await asyncio.wait_for(proc.communicate(data), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise DecodeError("ffmpeg timed out") from None
    if proc.returncode != 0:
        raise DecodeError("ffmpeg failed")
    return out


class FfmpegDecoder:
    """Converts a recording to raw 16-bit PCM audio with ffmpeg."""

    def __init__(self, runner: Runner = run_subprocess, timeout: float = 10.0) -> None:
        """Create the decoder with a command runner and a time limit."""
        self._runner = runner
        self._timeout = timeout

    async def to_pcm16(self, audio: bytes, content_type: str) -> bytes:
        """Convert the audio to mono 16-bit PCM. Too long audio raises DecodeError."""
        pcm = await self._runner(FFMPEG_ARGS, audio, self._timeout)
        if len(pcm) > MAX_PCM_BYTES:
            raise DecodeError("decoded audio too long")
        return pcm
