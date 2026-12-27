---
name: before-after
description: Capture and compare UI behavior across two builds, revisions or states. Use for before/after screenshots, synchronized side-by-side screen recordings, animated WebP walkthroughs and PR visual evidence. Can also compose existing captures.
---

# Before & after

Make one difference easy to see without reading the PR. Show the same action on the left (Before) and right (After). Default to one finished comparison per behavior. Keep original captures separate and available for inspection.

## Choose the evidence

- Use **PNG** for a stable difference such as a missing label, alignment or restored image. Capture the same checkpoint on both sides.
- Use **MP4** when the sequence matters, including focus, gestures, navigation, undo, persistence or a transient failure. Keep the pointer or touch indicator visible when it explains the action.
- Use **animated WebP** for discrete checkpoints or several short cases. Keep the source PNGs available. Describe these as stills, never as a continuous recording.

## Capture a fair pair

1. Identify the two actual builds. For a PR, use the agreed base and candidate. For a follow-up, label the earlier revision explicitly. Record short revision IDs, fixture, viewport and actions privately. When the user supplies captures, use their stated provenance and leave unknown IDs blank.
2. Write a short replay before recording. For example, select the middle block, open Quick add, dismiss it, press Enter and type a marker. Decide which visible detail will distinguish the outcomes. Show an extra action like typing or reopening when it proves focus or persistence.
3. Use separate worktrees or builds and reset a disposable fixture on each side. Match content, account state, locale, theme, viewport, display scale, zoom, scroll offset and initial selection. Do not overwrite a working checkout or use private production data. Capture only the app or simulator. Inspect notifications, filenames and account details before sharing.
4. Reuse the same automation or replay the same gestures. Use the product's existing capture tools. For a browser, use a fixed viewport and the same scripted interactions in fresh contexts. On iOS Simulator, target a verified UDID with `xcrun simctl io "$udid" screenshot "$file"` or `xcrun simctl io "$udid" recordVideo "$file"`. Stop the recording with SIGINT and wait for it to finalize. For desktop, constrain the recorder to the app window. On a dedicated macOS VM running Cua Spacesd, follow [the guest capture guide](references/spacesd.md) for window screenshots or a full-screen app recording through StreamService.
5. Start before the trigger. Hold the decisive result long enough to read, typically two seconds. Align the first meaningful input by trimming leading idle time independently. Keep elapsed time intact after that trigger, particularly for performance claims. If later actions drift, recapture or split into separate comparisons. Keep failures visible. Do not fabricate a missing side or infer a successful fix from a caption.

If a side is unavailable, report what is missing and deliver any useful verified capture. Never silently reuse one side for both. In Auto Maintain, the verifier must deliver the finished comparison and retain both originals privately for review. Return the paths and SHA-256 digests to the leader. Only the leader may publish the approved comparison.

## Render

Set `skill` to the absolute directory containing this loaded SKILL.md. Run [compare.py](scripts/compare.py) from the media directory. Keep generated files outside the skill checkout. Use `uv run --no-project` for the inline Pillow dependency, or Python 3.10+ with Pillow 10.1+. MP4 also requires ffprobe and FFmpeg with libx264. Use a fresh output name each time.

Choose a short action title, brief revision labels and a caption directing attention to the actual difference. The renderer places text outside the captured UI. Set `COMPARE_FONT` to a suitable font file for unsupported glyphs. Keep both input dimensions identical. Apply the same crop to both captures if needed and preserve the trigger and outcome.

```sh
render="${skill:?Set skill to the loaded before-after directory}/scripts/compare.py"
uv run --no-project "$render" base.png candidate.png -o "Tab shortcuts.png" \
  --title "Finding tab shortcuts" --refs "Base" "Candidate" \
  --caption "Compare the command names returned by the same search."

uv run --no-project "$render" base.mov candidate.mov -o "Quick add.mp4" \
  --title "Closing Quick add" --refs "Base" "Candidate" \
  --start 0.8 1.2 --duration 10 \
  --caption "Watch the selected block in the middle." \
  --cue 2 "Open Quick add, then dismiss it." \
  --cue 7 "Check where the new text appears after Enter."
```

The silent H.264 output plays at real speed, sampled at 30 fps. Starts are seconds into the two original clips. Cues are seconds into the aligned output and replace the previous caption. By default the movie ends with the shorter remaining clip. Confirm both outcomes fit. For frame-critical differences faster than 30 fps, supply source frames or a higher-rate native recording.

For a sequence, first render one paired PNG per checkpoint at the same size. Hold time is in milliseconds. Deliver multiple comparisons as separate media files with descriptive filenames.

```sh
uv run --no-project "$render" "English.png" "Chinese.png" --hold 2400 -o "Languages.webp"
```

## Auto Maintain verifier

Use the pinned renderer on the worker VM. Create a private directory outside Git per case. Copy the approved Before and After sources into it with different filenames. Keep only source media, output and the generated receipt there. Use the exact run, cycle, task and case IDs from the brief, including leading zeros. From the case directory run one of these examples.

```sh
uv run --no-project "$render" before.png after.png -o search.png \
  --context "$run_id" "$cycle" "$task" "$case_id" --title "Canceling a search"
uv run --no-project "$render" before.mov after.mov -o search.mp4 \
  --context "$run_id" "$cycle" "$task" "$case_id" --start 0.8 1.2 --duration 10
uv run --no-project "$render" open-before.png open-after.png close-before.png close-after.png \
  -o checkpoints.webp --context "$run_id" "$cycle" "$task" "$case_id" --hold 2400
```

With `--context`, supply alternating Before and After originals for WebP. The renderer creates each paired frame, then the animation. For every format it writes a private receipt next to the output, for example `search.mp4.json`. Preserve the original filenames and receipt bytes when transferring the directory. Report the SHA-256 of the receipt with the case result. Keep all source files and the receipt out of the PR.

```sh
shasum -a 256 search.mp4.json
uv run --no-project "$render" --verify search.mp4.json
```

Verification checks the renderer hash, sources, decoded media, alignment parameters and output against the receipt. The leader runs only verification. Inspect real-time playback and compare the trigger and outcomes manually.

## Verify and deliver

Inspect the actual output at review size. Check both labels against the source, compare the trigger and final state, and read every caption at its cue. Play the recording or inspect decoded frames around each transition. Shorten text or tighten the common crop if a reviewer would need to zoom. Report the observed result, any trim or comparison limitation, and links to the files. Keep delivery local unless publication is authorized.
