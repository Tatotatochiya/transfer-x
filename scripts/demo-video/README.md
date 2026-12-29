# Demo video

`scripts/demo-video/render.sh` films a whole transfer, from listing to completion, on the real app and
writes `out/transferex-demo.mp4` (1080p, about 2½ minutes, narrated). It needs only Docker and takes about
10 minutes. Everything it makes is in `out/` and `.cache/`, which git ignores.

It runs its own throwaway copy of the app (`stack.sh`), with its own database. The clubs, people and crests
are invented (`seed.py`, `assets/`): keep it that way, because this repository is public.

| To change | Edit | Then run |
|---|---|---|
| Captions, or a line of narration | `script.json` | `render.sh cut` |
| The voice | `voice` in `script.json` (`voice.py --samples` compares four) | `render.sh cut` |
| Where the devices sit | `layouts.json` | `render.sh cut` |
| What happens on screen, or the close-ups | `record.mjs` | `render.sh` |

- The narration is made first and sets the pace: a shot never ends before its line does. If a longer line no
  longer fits the last filming, `render.sh cut` stops and asks for a full run.
- `human.mjs` moves the cursor, taps, scrolls and types like a person. The cursor and touch dot are added to
  the page while filming; the app itself isn't changed.
- If a button in the offer, Lite or deal screens is reworded, `record.mjs` needs the new words. When it stops,
  it leaves what each device showed in `out/failed-*.png`.
- After the seller signs, the buyer's page is reloaded off camera, because the app doesn't
  push that step to the other side.
- The voice is [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0), run offline.
