# Capture inside a Cua macOS guest

Run the client inside the logged-in guest. Spacesd owns its Screen Recording permission. An SSH shell can report a different permission state. Keep the service on loopback. Keep credentials on the guest. Never print them or include them in command arguments.

## Screenshots

Use an authenticated MCP connection to the guest-local Spacesd service. Its name depends on the agent. Call `check_permissions` with `prompt=false`. Use `list_windows` and match the intended app and window. Call `get_window_state` with its `pid`, `window_id`, `include_screenshot=true`, and `include_accessibility_tree=false`. Save the returned image or specify an absolute guest path in `screenshot_out_file`. For an approved full display, use `get_desktop_state`. Check that the PNG shows the expected content.

## Continuous video

On the tested macOS 26.5.2 image with cua-driver 0.38.0, MCP `start_recording` can report success for action logs even when the video backend fails. Use [spacesd.py](../scripts/spacesd.py) and the adjacent [capture.proto](../scripts/capture.proto) instead. They implement the view-only subset of the [Spacesd streaming protocol](https://github.com/trycua/cua/blob/fca21937bc4e1420a23d544d11dbdf987f0266e6/libs/cua/proto/cua/env/v1/stream.proto).

The recorder captures the **entire primary display without audio**. Use a dedicated guest with only the target app visible. If unrelated windows or notifications cannot be excluded, use a window capture tool instead. The guest needs `uv`, a running Cua Spacesd app on port 3211, and a private Spacesd token file owned by the guest user. The recorder uses `CUA_ENV_TOKEN_FILE` when set and otherwise reads `~/.cua/spacesd/token` on the guest.

Copy the skill directory to the guest if necessary. Run these commands there with `skill` set to the absolute guest skill directory and `evidence` set to an existing private directory outside the checkout.

```sh
uv run --no-project "$skill/scripts/spacesd.py" --seconds 12 "$evidence/base.mp4"
```

Start the replay from another guest session when the recorder prints `Recording started`. Wait for the command to finish. Reset the fixture and repeat on the candidate with a fresh output name. Review both recordings before [composing the pair](../SKILL.md#render).

The recorder requests H.264 with a 30 fps ceiling using `StreamService.OpenMedia`. It reads wire v2 WebSocket packets, calls `CloseMedia` on exit, and preserves capture timestamps when muxing. The recording starts at the first capture timestamp. Frames at or beyond the requested end are excluded even if delivery was delayed. A local timeout bounds the wait on a static display. The final frame holds through the requested end. Check a moving region during the action and inspect the final state. The recorder decodes the result and checks its duration and frame count before publishing the local file.

If a stream fails, verify the logged-in desktop, Spacesd permission, local configuration, and protocol version. Never substitute a sequence of action screenshots for a continuous recording.
