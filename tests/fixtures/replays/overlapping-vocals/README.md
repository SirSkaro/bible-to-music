# Synthetic overlapping vocals

`take.wav` is five seconds of 16 kHz, 16-bit mono PCM. The lead is macOS Samantha and the quieter backing voice is macOS Daniel. Each spoken word was synthesized separately with `say` at rate 125, converted to mono PCM and fitted to its slot before mixing. Times below are the mix inputs in milliseconds.

| Part | Word | First phrase | Second phrase |
| --- | --- | --- | --- |
| Lead | Hold | 300–550 | 3,300–3,550 |
| Lead | fast | 580–900 | Omitted |
| Lead | to | 980–1,150 | 3,980–4,150 |
| Lead | hope | 1,180–1,550 | 4,180–4,550 |
| Backing | hold | 1,050–1,350 | 4,050–4,350 |
| Backing | fast | 1,400–1,750 | 4,400–4,750 |

SHA-256 is `4ee53dd28745cbf66132727abf15b4ffc2a58a05b84c138dff1d072f52132983`.

## Manual Whisper feasibility check

The production listener adapter received the WAV bytes and a neutral clip ID. It ran the pinned Whisper large-v2 checkpoint on Apple Silicon using CPU INT8 and four threads, with word timestamps enabled, voice activity detection disabled and no previous-text conditioning. The installed versions were faster-whisper 1.2.1, CTranslate2 4.9.2 and PyAV 18.1.1. [Local listener setup](../../../../README.md#listen-to-one-original-wav)

| Phrase | Returned words with approximate spans in milliseconds |
| --- | --- |
| First | `hold` 0–540, `fast` 540–860, `kill` 1,080–1,160, `fast` 1,160–1,660 |
| Second | `hold` 2,720–3,560, `kill` 3,980–4,160, `fast` 4,160–4,540 |

Whisper returned two `fast` tokens in the first phrase and one in the second, consistent with the placed words. It mistranscribed parts of both overlaps and supplied no speaker attribution. A second manual run registered the same WAV with both arranged phrases in a temporary SQLite workspace and reviewed it through `ListenToTake`. The result was inconclusive. The ambiguity covered much of the clip, and the run did not isolate the planted lead omission. Reopening the saved review preserved the result and its evidence.

The fixture uses synthetic speech, so the result describes this mix. Automated acceptance scenarios use recorded listener observations and use this WAV for audio playback.
