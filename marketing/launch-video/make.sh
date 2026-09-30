#!/bin/sh
# Regenerate both launch videos from the live site, about two minutes end to end.
#   ./make.sh            landscape and vertical
# Needs Node 22.12+, Python 3 with numpy, and Chrome (set CHROME_PATH if it is not
# at the Windows default). ffmpeg comes from the ffmpeg-static package.
set -e
cd "$(dirname "$0")"

npm ci --no-audit --no-fund
node extract.js                  # live CSS, public data and component markup
python compose.py                # audio/mix.wav, on the same 96 BPM grid as the picture

FF=node_modules/ffmpeg-static/ffmpeg.exe
[ -x "$FF" ] || FF=node_modules/ffmpeg-static/ffmpeg

for format in landscape vertical; do
  if [ "$format" = vertical ]; then flag=--vertical; out=brag-vertical; frames=frames-vertical
  else flag=; out=brag; frames=frames; fi
  rm -rf "$frames"
  node render.js frames $flag
  # Poster: the settled "See it run" frame at 11.4 s, baked in as frame 0 so
  # every platform's thumbnail shows it without changing the duration.
  "$FF" -loglevel error -y -i "$frames/f-00342.png" -q:v 2 "$out.jpg"
  cp "$frames/f-00342.png" "$frames/f-00000.png"
  # +1.1 dB brings the mix to -16 LUFS with a -2 dBFS peak.
  "$FF" -loglevel error -y -framerate 30 -i "$frames/f-%05d.png" -i audio/mix.wav \
    -af "volume=1.1dB" -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -r 30 \
    -c:a aac -b:a 192k -ar 48000 -movflags +faststart -shortest "$out.mp4"
  echo "wrote $out.mp4 and $out.jpg"
done
