# Test videos

| File | Length | Size | Source | Use |
|---|---|---|---|---|
| `sample-ai-fashion.mp4` | 16.9 s, 9 shots, 540×960, with audio | ~0.9 MB | Provided by the rea-desktop project owner for use as a test sample in this repository (re-encoded smaller). Distributed with the repository under its Apache-2.0 license | end-to-end analysis, MCP over stdio, Windows installer check |

The video with many shots (60 one-second shots, for the frame-extraction patch and cancel tests) is not stored:
`tests/conftest.py` makes it with ffmpeg (`testsrc2` + `sine`) when the slow tests run.

Rules (`.claude/rules/testing.md`): short videos only, no copyrighted material, source written here.
`sample-ai-fashion.mp4` is longer than the 10 s guideline because the tests need at least 5 shots.
