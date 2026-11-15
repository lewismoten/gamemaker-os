# PI-2 list stall investigation — Sunday 2026-11-15

## ABI 1.11 adoption — Sunday, November 15, 2026

This section supersedes the GMOS-only mitigation's unresolved-ABI statements
below; the earlier investigation and shipped patch are retained as history.
Current changes apply to this develop-derived worktree (135 games), not the
separate historical 215-game shipped integration patch.

GMOS now gates cooperative publication on startup ABI major 1, minor >=11.
Cache publication stages RAM and submits directly to GAMES.IDX with call 22;
call 23 is polled once per waiting frame. Accepted handles are consumed, so no
fsync/close/rename follows submit. Dirty bytes/revisions survive PENDING and
ERROR and clear only on matching DONE. Later revisions stay dirty. Failure is
reported and idle retries back off one minute. Clean Quit drains saves and the
cache using displayed frames and health; on ABI 1.11 cache failure cancels Quit with the
snapshot retained. No polling loop runs inside a frame.

The same API covers the production high-score and F5 save transport under
/OS/SAVES: a three-entry queue owns snapshots, stages 4096 bytes per frame,
serializes jobs with the cache, retains errors for retry and frees only on DONE.
While storage is busy, all asset-dependent work waits: thumbnails, songs,
streaming VOC, reads/seeks/enumeration, launches and save loads. Waiting frames
present the current image, feed silence instead of SD-backed audio, poll e-ink,
send health and sleep 10 ms. Input queues until resume (SYN_DROPPED is recovered
through the existing path). This is an explicit interaction/audio pause, not a
claim of uninterrupted playback. See [publication policy](scan-cache.md).

Copied **sdk/include/sandbox/abi.h** and **sdk/include/sandbox/syscall.h**
byte-for-byte from kernel branch feature/async-cache-commit-1115, commit
**a958c60**. Other SDK files retain their previous provenance in sdk/PINNED.
ABI 1.10 and earlier retain synchronous publication and final-attempt Quit
behavior (including exit on failure); no unknown calls are made.

### Paired 70-second host runs

Before is the unchanged HEAD snapshot (6f17d78); after is the working tree.
Each row uses 135 distinct DICE-derived games, 4201 scheduled frames, the same
unchanged source fixture and final framebuffer CRC **2491779335**. Each publishes
once. Injected fsync is 423 ms; rename cases are 809 and 2100 ms. The new fake
worker spends the same total simulated media time in slices of at most 1 ms,
advancing once per benchmark frame; submission/status do no simulated SD work.
Frame maxima include native host rendering. Health is sampled at the real
scanner health calls and frame boundaries. The host scheduler is not a Pi model.

| ABI / injected rename | Max frame before → after | Max health gap before → after | Injected max work before → after | Over-budget frames before → after |
| --- | ---: | ---: | ---: | ---: |
| 1.10 / 809 ms | 1232.535 → 1232.507 ms | 809 → 809 ms | 1232 → 1232 ms | 1 → 1 |
| 1.10 / 2100 ms | 2523.532 → 2523.551 ms | 2100 → 2100 ms | 2523 → 2523 ms | 1 → 1 |
| 1.11 / 809 ms | 1232.557 → 1.682 ms | 809 → 16.667 ms | 1232 → 1 ms | 1 → 0 |
| 1.11 / 2100 ms | 2523.582 → 1.547 ms | 2100 → 16.667 ms | 2523 → 1 ms | 1 → 0 |

The ABI 1.11 host runs meet a **16.667 ms frame budget** for both maximum frame
cost and modeled health gap. Legacy results are unchanged apart from native
host timing noise. All four after scenarios restart with 135 cache hits and zero
rescans; partial TMP beside IDX is ignored. Truncated IDX or only partial TMP
rescans all 135 candidates. This does not qualify physical card latency, the
ARM worker switch or real framebuffer/audio costs.

Artifacts: `build/list-stall-before10/`, `build/list-stall-before11/`,
`build/list-stall-abi10/`, `build/list-stall-abi11/` (JSON and frame CSVs).
Reproduce with `python3 tools/bench_list_stall.py --abi 10 --out PATH` and
`--abi 11`; add `--repo` pointing at a temporary `git archive HEAD` snapshot for
before. No branch, index, stash or commit changes are required.

Tests also exercise submit failure/handle cleanup, pending second-writer and
asset open/read/seek/enumeration EBUSY, polling without storage work, dirty
retention on ERROR (including after publication), newer revisions surviving an
older DONE, and the frame-driven clean-Quit drain. The board save transport is
compiled against a separate fake kernel to test both ABI paths, immutable
snapshots after caller reuse, queue exhaustion, chunking, failure/backoff/retry,
DONE release, multiple save names and zero-byte saves.

### Validation and board work

- Final `make test-host`: **201 tests, OK, 8 skips**, **58.949 s**, including
  both ABI paths and the legacy-Quit failure regression.
- `make`: **passed**, ARM1176 GMOS.ELF linked against the copied SDK.
- `make quota`: **7.07 MiB / 8 MiB**, **956 KiB** headroom.
- Targeted list-stall/save tests passed; header byte comparisons and
  `git diff --check` passed.

No board, USB, flashing, ASan, commit or stash was used. On a spare card, still
measure real PI-2/Zero W worst worker slices, frame/health gaps, input overflow
recovery and paused/resumed music/VOC; exercise cold/warm scans, high scores,
F5 names/game saves, Quit during staging/publication, EBUSY retries, full/failing
cards and timeout recovery. Establish exact installed kernel/GMOS hashes and
ABI. Verify the ARM context switch/stack on hardware and interrupted publication,
restart and physical power cuts under the kernel's documented FAT failure model.
Host success does not establish physical durability or a universal frame bound.

### Adoption timeline (EST, UTC−05:00)

All times below are **Sunday, November 15, 2026**.

- **03:56 EST** — reviewed kernel 1.11 cache/storage and OS-author contracts;
  copied the two SDK headers and implemented conditional submission.
- **03:57–04:00 EST** — added retained save snapshots, frame service, pending SD
  deferral, fake worker and paired before/after benchmarks; first ARM link passed.
- **04:00–04:01 EST** — failure/retry, revision and Quit drain tests passed;
  ARM quota passed at 7.07 MiB with 956 KiB headroom.
- **04:02–04:05 EST** — completed docs and compatibility review, retained legacy
  Quit-on-error behavior, reran all 201 host tests (58.949 s, 8 expected skips),
  linked ARM again and rechecked quota, copied headers and whitespace. All
  changes remain uncommitted.

## Historical investigation and synchronous mitigation


## Evidence and build identity

The supplied `2026-11-14-pi2-bundle/BOARD-TEST.md` says GMOS remains
`2026-11-12-pi2-bundle/GMOS-09c1e33.ELF`. Its SHA-256 is
`eca20712a2173dd165c834e01d7c3730f5ac6c8a428374de6b92df883b118f15`.
`after-keyboard/info.txt` identifies kernel generation 38, boot n66 and previous
keyboard boot n65; `BOOT.TXT` records n66. Neither identifies a GMOS commit.
No readback hash of the installed ELF is supplied, so the mapping below is
conditional on the bundle's stated GMOS binary. It is unusually specific evidence.

`after-keyboard/FAULT.TXT` records:

- `/OS/GMOS.ELF`, `heartbeat missed 2 s`, PC/address `0x08003520`;
- run 188743 ms, 734469 calls, 249 presents;
- last audio summary: 7846734 rendered frames, 14616 queued, 740 underruns,
  four songs; then list frame CRC 2310467039 and underruns +132 at 178948 ms
  and +1 at 178957 ms, both `during: list`.

Reading the supplied ELF with Arm `nm` and `objdump` (no build/execution)
places `cache_flush` at `0x08003310`. At `0x0800351c` it executes `svc 0`
with r7=19, **SBX_CALL_RENAME**. `0x08003520` is the next instruction;
`0x08003524` calls `heartbeat`. This is a cache-publication stall, not a
fault inside the synthesizer. The heartbeat after rename cannot help when
rename itself outlasts the supervisor deadline.

In **09c1e33**, `src/scan_store.h:211` implements `cache_checkpoint`;
line 216 triggers at 25 fresh ZIPs or **30000000000 ns**, and line 220 calls
`cache_flush`. `src/main.c:1287` calls it while the archive is filling from
the list's idle loop. `src/scan_store.h:193` fsyncs and line 197 renames the
whole cache synchronously. The writes already checkpoint every 4096 bytes.
These line numbers refer to the original shipped revision.

`after-keyboard/CEC.TXT` has a n65 header and records foreground OS-pass maxima
601480 us at 60000 ms and 690609 us at 100001 ms, versus ordinary maxima around
16–32 ms later. It also contains a distinct 30-second CEC alive message; that
message is not evidence of an OS archive rescan. `USB.TXT` records a startup
stall absorbed by the kernel and max_pass 2315 us thereafter. `AUDIO.TXT` has
a n66 header and only early audio statistics (64 ms foreground gap). These
files span boots and are incomplete; they cannot establish a single aligned
188-second trace or rule out every kernel-side delay.

## Branch comparison and other periodic work

This worktree starts at develop `4016fb8`; it has no Archive tab/checkpoint
scheduler. `feature/gmos-menu-sounds-90s-1112` ends at `44fe7e0`, an ancestor
of 09c1e33. It adds the shallow idle audio ring and many preceding features,
but does not contain the later archive checkpoint change `3e42339`.
The bundle's code is a later integration, not just that audio branch.

The shipped folder watcher reads one 2 KiB directory buffer per idle pass on
a 30-second cadence (`main.c:406`); a changed directory can cause additional
work, but unchanged directories do not publish every 30 seconds. The CRC pass
reads 32 KiB chunks, with a ten-minute dirty-cache publication path. Those
and scan-completion publication reach the same synchronous `cache_flush`.
Thumbnail loading is on demand, one candidate per pass, not on a 30-second
timer. Library song changes occur after a loop past 20 seconds or a 90-second
limit and can perform reads; the shallow idle ring changes audio latency,
not the cache checkpoint cadence. List audio reports occur every ten seconds;
game diagnostic logs use a separate 30-second save path. E-ink submits changed
status with 2.1-second spacing and suppresses identical statuses. The ELF PC
and archive publication cadence distinguish the cache commits from these
other possible foreground costs. This fix does not claim all SD reads or
unrelated save/log commits are now bounded.

## Follow-up: persistence restored; hard latency bound remains unresolved

The no-publication workaround was removed. Production and the host transport
again share the same persistent-cache implementation, without a host maintenance
macro. Reads, metadata matching, RAM records and the GMI2 codec are unchanged.

The chosen GMOS-only mitigation is completion/idle publication (option a):

- Seal discovery in RAM, then publish on an input-empty pass with no demo and
  at least two seconds since input. The shipped patch removes the 25-ZIP /
  30-second serialization/publication entirely. Its existing CRC save requests
  also pass through the idle gate rather than publishing directly.
- Clean Quit publishes pending records. In the shipped integration it seals
  even an unfinished archive scan and includes dirty CRC progress. Abrupt power
  loss during discovery can discard progress since the last completed scan;
  it does not discard an already published index.
- A failed publication remains pending. Idle retries wait one minute; clean
  Quit makes a final attempt. Successful publication clears the pending bytes.
- Write GAMES.TMP in 4096-byte chunks, feed health between writes, fsync, close,
  then atomically rename to GAMES.IDX. Only IDX is read. Load validation still
  checks format, size, record lengths, count and CRC; partial TMP is ignored.

This policy preserves warm-boot reuse and removes recurring commits while the
archive fills. **It is not the requested root fix or a frame-budget guarantee.**
The SDK exposes only synchronous fsync and copy/publish rename. Moving a call
to idle does not let frames or heartbeat run inside that call. A 2100 ms rename
still exceeds the two-second heartbeat deadline. Splitting temporary-file writes
alone cannot fix the indivisible final commit. The benchmark intentionally
includes the idle publication in the frame and health maxima instead of hiding
it outside the measurement window.

A strict solution needs a cooperative kernel storage operation: submit a stable
snapshot, poll bounded steps through data flush and atomic publication, and
permit GMOS frames/health between steps. The kernel's FAT and SD operations
also need bounded service, not merely a supervisor exemption or a renamed
synchronous API. That API is absent from this worktree's pinned SDK. No kernel
changes or new ABI calls have been invented here. The hard-bound requirement
remains open; this candidate must not be described as fixing the supervisor fault.

`patches/09c1e33-list-stall.patch` applies the same policy to the actual shipped
source, plus updates its host probe and two tests that asserted periodic writes.
It does not import unrelated integration features. The shipped scanner suite
now checks that abrupt interruption does not publish during discovery, and that
clean Quit preserves all parsed entries for restart. **This is a mitigation
patch for review, not a board-qualified root fix.**

## Host reproduction and results

`tools/bench_list_stall.py` compiles the real scanner prefix using the host
profiling transport and links the revision's real menu/view/thumbnail drawing.
Each latency scenario draws 4201 scheduled frames over **70 simulated seconds**.
The card contains 135 distinct DICE-derived main games, JSL metadata, and 80
archive ZIPs for the shipped revision. Discovery advances one ZIP each half
second, so all 80 ZIPs finish at 39.5 s and completion publication is measured
inside the window. The earlier benchmark advanced one ZIP every two seconds,
which never completed the scan during 70 seconds; these new completion runs
therefore exercise the previously missing persistence path. They are a new
paired baseline and candidate measurement, not directly comparable to the old
32/62-second checkpoint timings.

The injected storage model uses fsync 423 ms plus rename 809 ms (historical
107 KB cold publication, where the latter included close), or rename 2100 ms
(a deadline stress case, not a measured duration of the fault). The virtual
clock is monotonic, including across stalled frames. Health gaps are measured
at the real scanner's health calls; frame cost includes the whole idle commit.
Native host work is measured separately. No sleeping, hardware, sanitizers or
crash probe is involved. Pi CPU and physical storage timings are unmeasured.

| Shipped 70 s run | Publications / storage-stalled frames | Max injected frame stall | Max frame incl. native host work | Max modeled heartbeat gap | Warm restart rescan count |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before, 809 ms rename | 4 / 4 | 1232 ms | 1232.969 ms | 809 ms | 0 / 215 |
| After, 809 ms rename | 1 / 1 | 1232 ms | 1232.900 ms | 809 ms | 0 / 215 |
| Before, 2100 ms rename | 4 / 4 | 2523 ms | 2523.891 ms | 2100 ms | 0 / 215 |
| After, 2100 ms rename | 1 / 1 | 2523 ms | 2523.834 ms | 2100 ms | 0 / 215 |

Before publishes at 12, 24.5, 37 and 39.5 simulated seconds; after publishes
only at completion, 39.5 s (input has been idle throughout). Heartbeats between
fsync and rename make the health maximum the longer call, while the frame
contains both. All runs end with 215 games and framebuffer CRC **1838420575**.
Native host maxima were 969/891 us before and 15108/834 us after, respectively;
scheduling noise and concurrent host work are not Pi timing predictions.

Each scenario launches a **new process against the same untouched source
files and metadata**. It validates the published index, obtains 215 hits and
zero rescans. Repeating with a half-written TMP beside IDX also gives zero
rescans. A truncated IDX is rejected and rescans all 215 candidates. Removing
IDX while leaving only partial TMP also rescans all 215. The discarded
no-publication workaround would require all 215 rescans after completion;
persistence is restored here, but synchronous publication latency is unchanged.

Raw results: `build/list-stall-followup-before/` and
`build/list-stall-followup-shipped-after/` (summary JSON and per-frame CSVs).
The develop-based source has no background Archive scheduler; its equivalent
host test uses 135 main games, one idle commit and zero warm rescans.

Reproduce without changing the branch, index, or user changes (use fresh temp
directories in place of the example names):

```sh
mkdir -p /tmp/gmos-list-before-followup /tmp/gmos-list-after-followup
git archive 09c1e33 | tar -x -C /tmp/gmos-list-before-followup
git archive 09c1e33 | tar -x -C /tmp/gmos-list-after-followup
git -C /tmp/gmos-list-before-followup apply --check /ABS/REPO/patches/09c1e33-list-stall.patch
git -C /tmp/gmos-list-after-followup apply /ABS/REPO/patches/09c1e33-list-stall.patch
python3 tools/bench_list_stall.py --repo /tmp/gmos-list-before-followup --out build/list-stall-followup-before
python3 tools/bench_list_stall.py --repo /tmp/gmos-list-after-followup --out build/list-stall-followup-shipped-after
make test-host
```

## Validation and remaining hardware work

- `make test-host`: **200 tests, OK, 8 skips**. ARM build/quota excluded.
- Patched shipped snapshot, `python3 -m unittest discover -s tests -p 'test_scan*.py' -v`:
  **46 tests, OK**. Includes clean-Quit partial-scan persistence and no warm ZIP reads.
- Latency benchmark: both scenarios before/after, including restart, partial
  TMP, truncated IDX, and TMP without IDX. The test also exercises the same
  production idle gate rejecting incomplete discovery and recent input.
- Host syntax-only checks of both full main.c files, using HOST_TEST and
  freestanding mode: passed. No ARM object or ELF was built in this follow-up.
- Python compilation, patch application check, and `git diff --check`: passed.
- Everything remains uncommitted. No stash, board, USB, flash, ASan or crash
  probe was used in this follow-up. The earlier unintended ARM compilation
  remains part of the investigation history; its outputs were removed then.

Still needed on PI-2 after a true cooperative storage fix: establish the
installed ELF hash, exercise large cold/warm archive scans and clean Quit,
measure worst frame and heartbeat gaps during fsync/publication, verify audio
underruns and input response, then test reboot/abrupt power interruption,
partial temp recovery, changed/removed sources, full/read-only media and
old-cache compatibility. The current synchronous mitigation can still fault
under stress; passing host functional tests is not evidence of a frame bound.

## Timeline (EST, UTC−05:00)

All investigation work below occurred **Sunday, November 15, 2026**. The reported
board event was **Saturday, November 14**; its exact EST wall-clock time is not
present in the supplied fault record (188743 ms is process runtime).

- **02:29:59 EST** — began read-only repository/log investigation.
- **02:30:55 EST** — checked SDK/cache transport and shipped-source differences.
- **02:33:53 EST** — host-only suite running; shipped before/after harness underway.
- **02:35:14 EST** — docs and patch handoff prepared; targeted regression rerun.
- **02:36 EST** — validation results and evidence consolidated; changes uncommitted.

Follow-up work also occurred **Sunday, November 15, 2026 (EST)**:

- **By 02:50 EST** — inspected the existing workaround and SDK; confirmed
  that fsync/rename have no cooperative interface, restored production persistence.
- **02:50–02:52 EST** — added completion/idle and clean-Quit publication;
  measured both injected latency scenarios and new-process restart reuse.
- **02:52–02:54 EST** — updated the shipped patch, added partial-temp/invalid-IDX
  checks, qualified clean-Quit partial progress, and ran host validation.

- **02:54:35 EST** — final host suite: 200 tests, OK (8 skips); full-source
  host syntax checks passed. The strict latency requirement remains unresolved.

- **02:56:05 EST** — final rerun confirmed 200 host tests OK (8 skips),
  and the fresh patch-applied shipped snapshot passed all 46 scanner tests.
