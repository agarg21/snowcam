#!/usr/bin/env bash
# Puts a static ffmpeg (https + HLS built in) on PATH for the collect pass, without apt.
# Source: the imageio-ffmpeg wheel on PyPI (pinned version), extracted once and kept in the Actions cache
# at ~/.cache/snowcam-ffmpeg. Fails (non-zero) if the binary cannot be fetched or does not run; the
# workflow then falls back to apt. 12-22: apt timed out at 4 min on two passes in a row.
set -euo pipefail
ver=0.8.2
dir="$HOME/.cache/snowcam-ffmpeg"
bin="$dir/ffmpeg"
if [ ! -x "$bin" ]; then
  tmp=$(mktemp -d)
  pip download --no-deps --only-binary=:all: --platform manylinux_2_28_x86_64 \
    "imageio-ffmpeg==$ver" -d "$tmp" -q
  python -m zipfile -e "$tmp"/imageio_ffmpeg-*.whl "$tmp/x"
  mkdir -p "$dir"
  cp "$tmp"/x/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-* "$bin"
  chmod +x "$bin"
  rm -rf "$tmp"
fi
# capture first: grep -q closing the pipe early would SIGPIPE ffmpeg under pipefail
demuxers=$("$bin" -hide_banner -demuxers); protocols=$("$bin" -hide_banner -protocols)
grep -qw hls <<<"$demuxers"
grep -qw https <<<"$protocols"
sudo ln -sf "$bin" /usr/local/bin/ffmpeg
echo "static ffmpeg: $("$bin" -version | head -1)"
