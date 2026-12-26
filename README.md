# claude-hypercut

Two Claude Code skills for fast edits. I made them for my ride videos.

- **[hypercut](skills/hypercut/SKILL.md)** goes through hours of footage in minutes, finds the drop in a track and builds a 5 to 15 second cut around it: slow, then really fast, then slow again. It can hand the cut over to DaVinci Resolve with everything still editable.
- **[ref-breakdown](skills/ref-breakdown/SKILL.md)** measures how someone else's edit is cut, graded and mixed. Handy when you like a reel and want to know why. It uses hypercut's cut finder, so keep the two together.

## Needs
ffmpeg, python3 with numpy. ref-breakdown also uses yt-dlp if you want to look at a whole channel. For the Resolve part, see [claude-resolve-pipeline](https://github.com/SidtehDuck/claude-resolve-pipeline).

Only used on Linux.

## Install
```sh
git clone https://github.com/SidtehDuck/claude-hypercut.git
cp -r claude-hypercut/skills/* ~/.claude/skills/
```
Then ask Claude something like "make a hypercut from these clips with this song".

MIT licensed.
