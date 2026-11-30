# Reference storytelling analysis

The local file `My First Pokemon Nuzlocke.mp4` was examined for technique. The analysis used FFprobe, FFmpeg scene detection, decoded frames from 00:03 to 22:50, FFmpeg EBU R128 and fifteen 16-second local English ASR windows. The contact sheet is stored in `.cache/storytelling/reference/representative-frames.jpg`. Reference pictures and audio remain outside the production assets.

## Direct observations

| Time | Decoded picture or speech evidence |
| --- | --- |
| 00:03–00:27 | A console opens the video visually. A worked example fills the screen with opposing combatants, health bars and a fire effect. ASR recognizes the speaker defining the challenge and first-encounter rule early. Strong visual changes occur at 05.71, 09.72, 11.72, 14.89 and 20.02 seconds. |
| 00:35–01:02 | A product-photo collage and price marker illustrate a personal purchase detail. A clean, outlined avatar then occupies a larger part of the frame. The speech sample shifts from backstory to the speaker's self-deprecating perspective. |
| 01:49–03:11 | A small recurring webcam sits beside game UI and a party tracker. The game and webcam remain simultaneously readable. The 03:05 ASR window includes apprehensive present-tense remarks around a game decision. |
| 04:50 and 06:23 | A high-angle illustrated floor and full figure change scale and presentation compared with the locked screen capture. The later capture again gives the game most of the frame. |
| 07:57 and 09:31 | The first frame contains smear and directional motion. The second frames a much larger foreground obstacle beside the wide-mouthed narrator. ASR around 09:00 records the narrator summarizing which moves did damage. |
| 11:12–12:50 | A named location sign, changing environments and group shots show progress and relationships. At 12:50 the ASR window contains a small puzzle setup followed by short live-play speech. |
| 14:28–17:24 | Close character interaction gives way to game view, capture feedback and roster information. The 14:59 sample addresses a named companion, while the 16:55 sample announces a final challenge. |
| 19:14–22:10 | Framing tightens from a group seen in a blue interior to a partial close shot and a large grief expression. At 22:10 the speech sample describes an affectionate retrospective rather than a rules explainer. |
| 22:50 | A credit layout gives space to art and production credits alongside a small game and webcam area. |

Rough screen geography is consistent through the gameplay sequences. The webcam and tracker use stable positions, while the illustrated avatar keeps the same silhouette and wardrobe across low, high and frontal views. Important reactions change eyes, mouth, torso angle and hands together. Camera scale ranges from small illustrated groups to cropped bodies and faces. Text generally names game events, locations or items and leaves most of the frame for the relevant action.

## Measurements

- Duration 1,380.728 seconds. Video is AV1, 1280×720, 24000/1001 fps. The audio stream is AAC stereo.
- FFmpeg's scene score above 0.30 at 320-pixel width returned 516 candidate changes. The median interval between candidates was 1.84 seconds, with a 0.81–3.50 second interquartile range. A flash or impact can register as an extra candidate and a cut between similar images can escape detection.
- The sampled transcript windows range from 9 to 59 recognized words per 16 seconds. Those figures combine narration and live speech and reflect recognition error. The low-density sample near 18:30 contrasts with the faster explanation near 00:30 and companion discussion near 14:59.
- Mixed soundtrack integrated loudness was −18.0 LUFS, loudness range 5.6 LU and measured true peak +0.5 dBTP. This establishes delivery dynamics. Individual score, voice and Foley placements cannot be isolated from the mixed file with these measurements.

## Production interpretation

The opening appears to make the difficulty legible before asking the viewer to follow the playthrough. Recorded footage can carry evidence of consequences while animated cuts can visualize internal reactions and compress time. Showing a party tracker consistently lets the audience notice losses without hearing each status update. Repeated framing can build familiarity, while an oversized foreground opponent or a held close-up makes a difficult moment distinct.

The later quiet stretch and retrospective speech suggest that a cut should give the loss room before returning to the story’s resolution. The studio takes that structure into an original story through a deliberately slower egg reveal and a physical callback to the welcome mat. Precise comedic timing, subjective narration quality, Foley identity and score entrances would need listening review. The visual evidence and mixed measurements alone do not establish those properties.
