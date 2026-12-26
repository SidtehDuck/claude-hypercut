# Skimming hours of footage

- **Keyframe-only decode** (`-skip_frame nokey`) at 240 px gives about 1 frame/s from GoPro and phone HEVC. Reading the file is the bottleneck, not decoding:
  - ~80 MB/s on a USB SSD; slower on NTFS HDDs;
  - ~2.5 h of 4K GoPro took about 15–20 min in total over two drives in parallel;
  - 27 phone clips took 2.5 min.
- Run **one skim process per physical drive**. Two processes on the same HDD just thrash.
- `sheet.py` motion = mean absolute difference between consecutive keyframes (about 1 s apart). It's a coarse proxy for camera/subject motion and is good for ranking.
- To find "readable" night moments, rank keyframes by luma + 0.5 × motion, keep one per 6 s per clip, then render candidates with the intended look (e.g. the gradient map) before choosing.
- Probe everything first (`ffprobe` codec / size / fps / transfer) and summarise by format:
  - high-fps clips (60/120) are the slow-mo pool;
  - 8:7 GoPro 4K (3840x3360) gives full-res 9:16 and 16:9 crops;
  - PQ/HLG phone clips need tonemapping.
- Expect about 2–5% of POV ride footage to be usable for a hypercut. Most of it is the same handlebar view.
- Don't chain background jobs with `while pgrep -f "<pattern>"`: the waiting shell's own command line contains the pattern, so it waits forever. Wait on a PID instead, or just run the jobs sequentially.
