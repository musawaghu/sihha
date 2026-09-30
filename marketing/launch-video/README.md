# Launch video

A 24-second launch video for Sihha, made from the live site at
https://sihha-sooty.vercel.app — its own rendered markup, compiled CSS and public demo
data, animated frame by frame. Nothing on screen is redrawn or invented.

| File | What it is |
|---|---|
| `brag.mp4`, `brag.jpg` | 1920×1080, 30 fps, and its poster (also frame 0) |
| `brag-vertical.mp4`, `brag-vertical.jpg` | 1080×1920 for phones, same timeline and soundtrack |
| `share-copy.txt` | Caption to post with either |
| `brag-plan.md` | The angle, storyboard and timings |

## Regenerating

```sh
./make.sh
```

Needs Node 22.12+, Python 3 with numpy, and Chrome (`CHROME_PATH` if it is not at the
Windows default). It fetches the live site, so a new deploy changes the next render.

- `extract.js` — saves the live stylesheet, `preview.json` and `cohort.json` under
  `site/`, and each component's rendered markup to `parts.json`.
- `compose.py` — writes `audio/mix.wav`: music and effects in D major at 96 BPM, on the
  same beat grid as the picture.
- `video.html` — the stage. `renderAt(t)` draws any frame as a pure function of time;
  `setup(parts, doc, format)` lays it out for landscape or vertical.
- `render.js` — drives headless Chrome through every frame, or takes stills to check:
  `node render.js stills --vertical 2.0 11.4`.

Only public data goes in: the demo note and cohort the site already serves. Figures are
the published ones with their sample size, and the disclaimer is on screen at the end.
