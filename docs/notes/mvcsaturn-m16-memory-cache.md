# MvC Saturn M16 | Memory layout and cache strategy

[dev/m16-stutter](https://github.com/lamb2k/mvcsaturn/tree/dev/m16-stutter) · [Reviewed revision 7459f895](https://github.com/lamb2k/mvcsaturn/tree/7459f8954e9179714478d3230b44a5b2028fc7cf) · 2 January 2027

**Start with the ROMD data allocator.** It can discard many useful sectors while searching for one contiguous span. It also lets speculative sectors evict saved program code. Both behaviors are reproducible using the branch's C functions on a PC. The next decision is which one costs more display time during actual fights.

In a full-cache test, inserting **one 2 KiB sector** displaced **13 entries at the median and 24 at the 95th percentile** across 1,000 shuffled layouts. Every layout had a suitable pair among the entries removed. The test fixes the occupancy, object sizes and incoming request, then varies recency order. These are stress-test results. Gameplay frequency, time saved and console speed remain unmeasured.

## What to try first

| Order | Change | Memory cost or opportunity | What would justify keeping it |
|---|---|---|---|
| 1 | Find a fit before evicting data | One 16-bit occupancy mask and local indices. Keep the 160-entry limit. | Fewer discarded live bytes and later disc reads, with no increase in long holds or placement time that offsets the gain |
| 2 | Give demanded sectors priority over speculative followers | No extra cart pages. Test a fresh search for the requested sector. | Fewer program reloads during team attacks without a compensating rise in data waits |
| 3 | Keep a working program copy when promotion fails | Reuse the 88-byte placement bitmap where safe | Fewer returns to disc after failed promotions |
| 4 | Compact raw piece tails and measure lookup costs | Up to 1,792 bytes per eligible resident tail. A separate rank index needs 24 bytes. | More complete requests served from RAM or lower slave CPU time |
| 5 | Test a small, reclaimable first-use preload | Try 4, 8 and 16 pages before the 35-page ceiling | Shorter first-use stalls on unseen matchups after accounting for load time, art displacement and sound |

**First comparison.** Run stock M16 against `cost`, then `cost` against `guard` to separate the overhead of checking a victim from the value of protecting it. Test `save`, `epoch` and each proposed change separately against stock. The first two proposals change **what gets evicted** and **which requests create pressure**.

## 1. Where a fight can stall

The [disc builder][build] invokes [link_m12.py][objects], which compiles the copies in `maker/link12/src/`. The [active flags][flags] select `MVC_ROMD_BLOCK`, `MVC_RK_QUICK`, `MVC_RK_FRESH`, `MVC_RK_HIT`, `MVC_COPY_IDLE`, `MVC_PIECE_ONE`, program copies and execution in place. The [include order][includes] selects `romd_block.h` over the older `romd_keep9.h`. The [branch experiments][bench] run separately from the disc build.

| Request | Existing path | What to time |
|---|---|---|
| Granule fill | The [master waits][master] for the slave. [fill_poll][fill] checks the RAM sector cache before suspending the disc stream. A mapped request that fits one sector may read a packed 8 KiB block. Otherwise it falls back to the ordinary reader. | Request to slave pickup, pickup to acknowledgement, subsequent insertion work |
| Full data or opcode piece | [rom_poll][piece] needs 4,160 bytes. A complete hit avoids the drive. On a miss, one three-sector read supplies the piece, then the slave caches those sectors. | Partial hits that still go to disc, tail residency and subsequent complete hits |
| Program section | [ovl_group][group] checks code already executable in place, then a saved copy, then disc. A saved copy must still pass ownership, checksum and relocation checks. | Reloads of the same group after eviction or a failed promotion |

**The distinction that matters for timing** is when the master resumes. On the [packed-block path][block] the requested bytes are published with `ovl_done` before the slave processes the cache insertions. That work can delay the next request, draw or sound service. Charging it all to the current disc wait would misidentify the stall. Record when the slave becomes available again, ideally with emulator-side probes. [MVC_ROOM][diag] compiles many diagnostic writes away.

### Memory budget at this revision

| Region | Layout | Consequence |
|---|---|---|
| [Cartridge pool][layout] | `0x024D3000–0x02785FFF`, 691 × 4 KiB = 2,764 KiB. Stage budget of 53 pages is inside the pool. The following page at `0x02786000` is separate. | 704 is the array ceiling. [Graphics][pool] takes pages from the low end. Counts can include [reclaimable music or idle code][yield]. A high count does not guarantee a contiguous run. |
| [Program slots][config] | Four fixed low Work RAM slots and eight 16 KiB cartridge slots at `0x02787000–0x027A6FFF` | An idle slot may be reusable only while no current mapping needs its home. |
| [Piece frames and tables][config] | Two data and two opcode frames of 4,160 bytes from `0x027A7000`. The [interrupt buffer][iqb] follows at `0x027AB400`. Granule tables start at `0x027AC000`. | Do not count gaps between major addresses as a scratch area. |
| [Fighter data arena][rk] and [fill ring][ring] | Arena `0x027B6000–0x027F9FFF`, 272 KiB. The 24 × 1 KiB FIFO ends at `0x027FFFFF`, with a 16-slot boot limit. | ROMD can borrow the arena above the moving `ga_top` in battle, excluding the last 4 KiB for [tail tables][tailtables]. At most 67 pages before subtracting loaded data. |
| [ROMD sector cache][rk] | 160 × 8-byte descriptors = 1,280 bytes in low Work RAM. Each payload uses 1–8 units of 256 bytes within a single page. | The directory caps payload at 320 KiB even if more pages are free. Track tag exhaustion separately from lack of bytes or a contiguous span. |
| [Program copies][keep] and [in-place code][ovr] | 32 × 20-byte copy records, each spanning up to three runs. 24 × 16-byte in-place records, owner `0xFE`. | Copies are disposable and leave pages unowned. Executable pages are owned. [Promotion][pin] must leave 32 unowned pages, which may already hold disposable bytes. |

**Space for new bookkeeping is tight.** The [linker constants][layout] and [checks][limits] leave 2,640 bytes low and 544 bytes high before the required 1,024/512-byte floors. That is only 1,616/32 bytes above the floors. Exact end symbols are also checked. Every trial needs an explicit map, including stack use and section padding. A two-byte occupancy mask for each of 691 pool and 67 arena pages alone would consume 1,516 bytes. Start with local masks.

## 2. Evict only the entries needed for a fit

[The current insertion loop][put] clears a directory tag before it knows where a new payload can go. If placement fails, it clears more tags in global least-recently-used order and retries the page belonging to each victim. A 2 KiB sector needs eight adjacent 256-byte units **on one page**. Freeing 1 KiB on many different pages cannot meet that requirement.

### What the host test found

The test runs the maker's placement functions with mock memory and owner tables. It closes the arena, makes 40 pool pages available, fills each with four 1 KiB records, and requests one 2 KiB sector. Each trial starts fresh. Only the mapping from age to physical slot changes.

| Oldest-to-newest order | Old entries lost | Minimum required in this layout |
|---|---:|---:|
| Adjacent slots on the same page first | 2 | 2 |
| One slot on each of 40 pages before revisiting page 0 | 41 | 2 |
| 1,000 shuffled orders, median | 13 | 2 |
| Same orders, 95th percentile | 24 | 2 |

In the 41-entry case, the first slot on page 0 and the next slot there were sufficient. The other 39 KiB lost belonged to other pages. Across all 1,002 orders, an independent check found that the first age cutoff allowing an adjacent pair matched the number removed. This gives a practical replacement rule that need not touch a younger entry than M16 already sacrifices in these cases.

**Instrument actual tag loss.** In this full, valid test, `rk_ctr[6]` reported 40 for the 41-entry case. The first invalidation happens before the counted loop. Compare live keys and bytes before and after each insertion, distinguish stale records, and record the first later demand for each victim.

### Proposed implementation

1. Keep the existing fast path for duplicate checks, empty tags and free spans. Treat a potential victim as available only in the search until a destination has been chosen.
2. On pressure, walk candidates from oldest toward newest. For the candidate's page, build a 16-bit mask of units occupied by records **newer** than the current cutoff. Respect graphics ownership, saved program copies and the arena boundary. Look for a run of the requested length.
3. At the first fit, recheck ownership and invalidate only records whose intervals overlap the chosen span. Reuse one of those tags. If a free span exists but all tags are live, select exactly one directory victim. Preserve the order of survivors.
4. If no fit exists, leave valid entries intact and bypass caching that insertion. Check a bounded search against the full search offline. Measure extra directory scans, slave ticks and lost hit opportunities before choosing a bound.

The same technique can use the existing page scan in [rk_in][place] with an age cutoff, then one final overlap pass. It avoids maintaining a second persistent view of page occupancy. Keep ownership and checksum validation on every hit.

## 3. Stop speculative reads from evicting program code

The [builder][packer] stores a requested sector followed by predicted sectors in a fixed-size block. The [checked-in list][rows] has **1,333 blocks, 7,211 follower entries and 1,151 blocks with at least five followers**. Sector 16 appears as a follower 902 times. These are counts in a packing list. They say nothing about how often a fight loads a block or uses its followers.

[rb_read][block] inserts the block in reverse order so the requested sector finishes most recent. All entries use the same insertion routine. Even a valid duplicate can move to the front without a game request. With a stable reuse stamp, [rk_room][pressure] can discard the oldest saved program copy on the fifth failed placement in battle. That path does not apply the [12-request protection][hold] used when one program copy competes with another.

**Reproduced case.** Use the real order for [sector 15][row15], synthetic 1 KiB entries, an empty data directory, no arena space, one otherwise available page holding a program copy, and zero pressure. Followers 469, 699, 552 and 702 fail to fit. Follower 700 triggers the loss of the program copy and is stored. Sector 15 is stored last. One read was enough to cross the threshold. Whether the lost code was valuable depends on its next use.

| Trial | One change to isolate | What to measure |
|---|---|---|
| A | Skip all followers after publishing the requested bytes. Cache the requested sector normally. | Upper bound on lost prefetch benefits and reduction in insertion work |
| B | Reserve the requested sector first. Admit followers only into real holes with an available descriptor. Skip already valid duplicates without promotion. Give new followers low priority until demanded. | Preserved useful prefetch and fewer program reloads |
| C | Preserve M16's ordering, but only allow the demanded sector to advance program eviction pressure. | Separates program displacement from data-cache pollution |

For B, skip a follower **before** clearing any tag, changing pressure or entering the victim loop. Keep the requested sector most recent. Count useful followers per 256 bytes admitted, where useful means first demanded before eviction or reclamation.

**One more placement edge case.** The [quick cursor][pressure] only moves forward within a block. In a page with 15 units occupied, an eight-unit search failed. A one-unit search with that same cursor also failed. Starting at zero found unit 15. Retry the requested sector once with a fresh cursor before charging pressure. If that helps, compare per-size cursors using eight 16-bit offsets with the simpler retry. Reset any cursor whose assumptions changed after a removal.

### How the four branch trials fit

[The existing trials][bench] are mutually exclusive. `save` cancels pending pressure at four or more failures on a successful program save. `epoch` starts a new count on the next failed placement following a save or reuse. Both can still see a burst of speculative failures within one block.

[The new guard][turn] tests the saved group's **original slot base** and age. For a low Work RAM slot used within two program lookups, it can defer eviction for up to eight failed placements. The copy's payload still lives in the cartridge pool. `cost` runs the same eligibility checks and evicts. Count eligible victims, deferrals, actual subsequent reuses and extra data misses. If `guard` saves program loads but data stalls rise, test follower admission before lengthening the deferral window. Decode the guard's 0x8000 marker separately from ordinary failure counts.

## 4. Make the existing memory hold more useful work

### Preserve program copies when a promotion fails

After a successful [copy hit][group], [ovr_pin][pin] can drop an idle in-place entry and clear the group's saved copy before confirming that a physically contiguous run exists. A copy spread across three runs can be valid while no single run fits. The current slot can still serve the request, but a later return may require disc access.

Plan the move against a temporary [page bitmap][kmap]. First try without releasing an idle entry. If necessary, simulate releasing one eligible idle entry and excluding the group's own copy. Preserve the 32-page rule, physical adjacency and slot checks. If no plan works, leave the tables untouched. Before the first write, invalidate overlapping copies and retire any confirmed idle victim. Keep the original slot authoritative through readback and relocation. Publish the new base last. Never revive a copy whose bytes were overwritten.

A later trial can evaluate the existing, disabled [MVC_PART_HOME][home] path. Eight 16 KiB homes represent a **128 KiB theoretical ceiling** for code reuse, dependent on live mappings. Record actual idle-home time and group reuse first. Test redirects, slot aliasing and opcode-table invalidation on every move.

### Compress the raw third sector without changing the disc

[The builder][format] places 4,096 bytes plus up to 64 bytes of lookahead in three sectors. The rest is zero padding. [rk_two][two] sends all three to [rk_store][store] as 2,048-byte raw entries. A fully raw trio costs 6,144 bytes. Two full sectors plus a single 256-byte unit for the third cost **4,352 bytes**, saving **1,792 bytes or 29.2%**. It still needs three tags and the same disc read.

Introduce a distinct short-raw representation for confirmed third sectors only. Check the expected zero padding before admission, checksum the retained unit and reconstruct the zeros. [rk_whole][whole] currently reads 512 words for every raw entry. Changing only the size bits would read into a neighbor. Test requests crossing byte 64, the all-zero tails at pieces 1023 and 1279, corruption, reclamation and reads spanning all three sectors. Skip this change if the directory fills first or most live tails are already compressed.

### Reduce SH-2 lookup traffic

The [SH7604 hardware manual][sh] describes a 4 KiB, four-way cache with 16-byte lines. [Sega's dual-CPU guidance][sega] explains the lack of snooping. Retain the master's post-completion purge, the [slave's freshness check][fresh] and [snapshot handoff][wake]. A valid page owner alone cannot prove that a cached line is current.

| Candidate | Concrete experiment | Tradeoff |
|---|---|---|
| [Sector directory][place] | Split 160 eight-byte records into contiguous 16-bit keys, 16-bit locations and 32-bit sums. Align each base to 16 bytes. A full key-only search spans 20 lines instead of 80 with aligned arrays. Total payload stays 1,280 bytes. | These spans describe the addresses touched. Actual misses depend on residency. [rk_load][load] scans twice and promotion shifts records. Time complete hits and moves, especially three-sector requests. Keep key, location and sum synchronized. |
| [Block rank][rank] | Generate 12 cumulative 16-bit counts at 256-sector boundaries. Check membership first, then count earlier bits only within that group. The worst mapped sector search shrinks from 3,027 bit tests to at most 255. | A host model of the 24-byte index returned the correct block number or miss for all 3,840 input sectors. It helps only mapped misses. Verify code and table fit in the [0xA00-byte allocation][sup] for `.sup`. |
| [Sprite lookup][draw] | After the existing parity-indexed memo check, try the prior same-table command's slot for emitted command `k < 512`. Check slot bounds and full tile key, then perform all [normal hit bookkeeping][tile]. Fall back on any mismatch. | This needs no new table. Shifting object order may add wasted probes. Check clipping, blank tiles, aborted draws, menu transitions and command readback. |
| [Idle tile prefetch][prefetch] | Keep the 48-upload cap. Check [pending work][abort] per object and every 8 or 16 candidate tiles, before clipping. Add an elapsed-tick budget and preserve cadence accounting. | The current loop polls again after an upload. Hits and clipped tiles can take time without advancing that cap. Measure request pickup delay against extra draw-time misses. |

**A possible source of scratch space.** The [tile cache][textures] uses 8,192 two-byte hash heads in high Work RAM for [3,584 texture slots][slots]. Test 4,096 heads alone, the prior-command hint alone, then both. The smaller table makes 8,192 bytes available in that region if slower chains are acceptable. Reserve the difference in place during the trial and check all symbols. This would fund the preload workspace below without reducing texture capacity in VDP1 memory.

## 5. Preload the first expensive move selectively

The [P024 reader][reader] is a host-tested experiment. Its most defensible use is to cover expensive **first** requests that ordinary reuse policies cannot help. Start by simulating it over recorded demand and physical page lifetimes. Train on some team and stage combinations and hold out others. Rank slices by complete requests rescued and measured wait fields avoided per occupied byte. Penalize longer pre-fight loading, displaced code, extra decode time and late sound.

| Budget | Constraint |
|---|---|
| 35 × 4,096 = 143,360 bytes maximum | Directory and packed slices share this cap. With 340 entries, the directory consumes exactly 4,096 bytes. The maximum payload at 340 entries is 139,264 bytes. |
| 35 live bytes + 2,048 decode bytes + 4,160 staging bytes = 6,243 bytes | Standalone maximum is 149,603 bytes before alignment, code and ownership metadata. A smaller hash table could cover these 6,243 bytes with 1,949 bytes left before overhead. The bank itself still needs cart space. |
| At most 340 entries, one interval per sector | `verify25` accepts a larger count than `fetchbank`. Enforce the stricter limit and size cap at installation. Account for address gaps when combining two distant slices of one sector. |

1. **Choose the run.** Measure the largest physically contiguous, safely reclaimable extent after essential art and program allocations. The current reader assumes contiguous backing. Use a smaller bank or skip it if no run fits. Keep the most valuable slices near a directory page that survives longest.
2. **Protect each page.** Verify the complete immutable block on installation. Serialize access on the slave. Revoke intersecting pages before every writer, including data and program copies that leave `pool_own` zero. Include stage, character, selection music, in-place code and resets. Losing page zero invalidates the bank. Reassignment alone never resurrects a page. Test a revoked page in the middle of a read spanning two sectors and a [malformed stream with a valid checksum][malformed].
3. **Serve complete requests.** After a normal ROMD miss and before `disc_suspend`, try the bank in both fill and full-piece paths. Keep the [audio bounce buffer][bounce] untouched. Stage the entire result and acknowledge once. On any failure discard it and retry the original request through the normal path. Never expose partial output.
4. **Count real rescues.** Keep one logical load record and add a provider field separately. A miss at `rk_load` rescued by P024 is still counted as a miss by the existing comparator. Measure physical reads, service time and net time from confirmation through the first big move.

## 6. Decide on player-visible results

[M15 documented][history] a fight that finished about 4% faster while half-second pauses increased from 39 to 47. For this branch, make **total fields spent in long holds and the longest hold** the primary outcomes. Report elapsed time, ordinary hitches, audio and visual quality alongside them.

### Matched comparison plan

- **Use fixed scenarios.** Repeat a cold and warm team hyper, consecutive team hypers, a tag-heavy fight, a stage with a large background, the final boss and a rematch. Include a quiet control and held-out teams. Run matched pairs within each drive model. Start with five pairs per scenario and increase if results vary. Record build hash, starting state, pads, display rate and drive settings.
- **Keep provenance.** Run [the four assembly trials][trial] only against their exact, unmodified section hashes. Give source changes a separate build manifest and preserve [disc checks][disc]. If functions move, regenerate recorder addresses and the comparator's [LOAD and PUT identifiers][ids]. Never silently treat an invalid capture as a speedup.
- **Collect the right traces.** [compare.py][compare] needs instrumented Ymir captures with `step.tsv`, `visible.bin`, `ranks.bin`, `keep.tsv` and `voices.tsv`. Preserve input, combat fields, fighter hashes and complete ordered data and program requests. For a trial that changes which layer sees requests, also instrument the common boundary above it and compare logical requests there. Keep the original strict checks for like-for-like tests.
- **Trace the first changed result.** Use the [repeat and change counters][changes] for both caches. Join `first_change.index` to the preceding placement and the next display gap. Check `hits_gained`, `hits_lost` and `window_shifts` separately. A miss after a prior request includes prior hits. A miss after a prior miss is a subset. Both use warm-up history. Data keys include offset and length, so also join by physical sector to detect overlapping requests.
- **Separate clocks.** Compare refreshes from step 5 to 4000 and 600 to 4000. Report closed gaps of at least 30 refreshes, their sum and maximum. The [Versus screen][report] uses three or more for HITCH. DISC and DRAW can overlap. At 60 Hz, 30 refreshes is 0.5 seconds. The screen cannot supply the emulator logs.
- **Guard sound and art.** The [audio comparison][sound] checks ordered unique request keys and reports missing and late starts. Its booleans do not enforce identical playback. Compare actual starts per occurrence, missing clips, delays over one tick, queued and dropped events. Review matching pictures for missing sprites, team faces and scrolling errors. Investigate whole-RAM differences separately.
- **Promotion rule.** Prefer a repeatable drop in long-hold fields with no worse maximum on the trouble scenarios, no new gameplay or presentation faults, and no material regression in total time or startup. If only one drive model wins, keep the result model-specific. Verify on Fenrir with 4 MB RAM and on SAROO before making hardware claims.

### Checks performed

The branch's C preload test and all five Python comparison tests passed on Linux with GCC 14.2 and Python 3.12. The allocator stress test and block-rank check below also passed. The reviewed tree contained no paired M16 gameplay captures. I did not build a disc, assemble the SH-2 patch variants, time Ymir fights or test a physical console. The [M16 notes][m16check] describe a separate counter-overhead check.

```sh
# From the repository root
work=$(mktemp -d)
gcc -std=c11 -O2 -Wall -Wextra -Werror tools/bench/m16_cache/test_preload.c -o "$work/preload"
"$work/preload"
python3 -B tools/bench/m16_cache/test_compare.py

# With matching recorder captures
python3 -B tools/bench/m16_cache/compare.py BASELINE TRIAL
# Add --last 4100 only when both recordings extend to that step.
```

<details>
<summary>Reproduce the allocation stress cases and the 24-byte rank check</summary>

Run the following Python script from the root of the pinned checkout on x86-64 Linux. The test compiles the allocator portion of the branch header with mock owners and host addresses. It substitutes ordinary memory for the uncached address alias. Assertions check the sector-15 admission order, the exhausted cursor and every shuffled victim count. The harness uses no game data and measures no SH-2 timing.

```python
# From the checkout root on x86-64 Linux, with Python 3 and GCC.
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
from random import Random
from collections import Counter
import re

inc = Path("maker/link12/src/art/inc")
rows = [[int(x) for x in s.split()] for s in
        Path("maker/data/lists/romd_blocks.txt").read_text().splitlines()
        if s.strip() and not s.startswith("#")]
f = Counter(x for r in rows for x in r[1:])
print("blocks, followers, >=5 followers, sector 16", len(rows), sum(f.values()),
      sum(len(r) >= 6 for r in rows), f[16])
w = [int(x, 16) for x in re.findall(r"0x([0-9a-f]+)u", (inc/"rb_list.h").read_text())]
def hit(s):
    return s//32 < len(w) and (w[s//32] >> (s%32)) & 1
prefix = [sum(hit(q) for q in range(i)) for i in range(0, len(w)*32, 256)]
ref = {r[0]:i for i,r in enumerate(rows, 1)}
for s in range(3840):
    n = 1 + prefix[s//256] + sum(hit(q) for q in range(s//256*256, s)) if hit(s) else 0
    assert n == ref.get(s, 0)

# Use the branch's actual placement logic. Supply mock pool memory and owner tables.
src = (inc/"romd_block.h").read_text().split("#if MVC_RK_HIT", 1)[0]
src = src.replace("#define RK_RAW(a) ((a) | 0x20000000u)", "#define RK_RAW(a) (a)")
c = r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define MVC_RK_QUICK 1
#define MVC_RK_FRESH 1
#define MVC_COPY_IDLE 1
#define MVC_ROMD_KEEP 2
#define MVC_OVL_KEEP_H
#define UNCACHED(x) (x)
#define KEEP_N 32u
#define KEEP_R 3u
typedef struct {u16 g1,nb; u32 base,sum; u16 r[3],t;} Keep;
static Keep keep[KEEP_N];
static volatile u32 keep_ctr[8];
static u32 pool_n=691, pool[691][1024], data[512];
static u8 pool_own[691], RAMB[0x4106];
volatile u32 ga_top=278528;
#define POOLA(i) ((u32)pool[i])
""" + src + r"""
#endif
void reset(int n) {
    memset(pool_own,1,691); memset(pool_own,0,n);
    memset(keep,0,sizeof keep); memset(rk,0,sizeof rk);
    for(int i=0;i<8;i++) rk_ctr[i]=keep_ctr[i]=0;
    RAMB[0x4105]=8;
}
int main(void) {
    assert((size_t)pool<0xffffffffu && (size_t)RAMB<0xffffffffu);
    u32 cur=0, block[]={15,700,702,552,699,469};
    reset(1); keep[0].g1=9; keep[0].r[0]=1;
    for(int i=5;i>=0;i--) {
        rk_put(0x3000u | (block[i]+1),data,&cur);
        assert(!!keep[0].g1 == (i>1));
    }
    assert(rk_ctr[1]==2 && rk_find(15)==0);
    reset(1); cur=0; rk[0].key=0x7001; rk[1].key=0x6002; rk[1].at=8;
    assert(rk_place(8,&cur)==RK_BAD && rk_place(1,&cur)==RK_BAD);
    cur=0; assert(rk_place(1,&cur)==15);
    for(int t=0;t<1002;t++) {
        reset(40); cur=0;
        for(int j=0;j<160;j++) {
            unsigned a; assert(scanf("%u",&a)==1);
            RomdKeep *r=&rk[159-j]; r->key=0x3000u|(j+1); r->at=a*4;
            r->sum=rk_sum((u32*)rk_addr(r->at),256);
        }
        rk_put(0xf000u|301u,data,&cur);
        int lost=0;
        for(int j=0;j<160;j++) lost += rk_find(j)==RK_N;
        assert(rk_find(300)==0 && rk_ctr[6]==lost-1);
        printf("%d\n",lost);
    }
}
"""
rng = Random(16)
cases = [list(range(160)), [j%40*4+j//40 for j in range(160)]]
cases += [rng.sample(range(160),160) for _ in range(1000)]
with TemporaryDirectory() as d:
    exe = str(Path(d)/"test")
    run(["gcc","-O2","-no-pie","-Wno-pointer-to-int-cast","-Wno-int-to-pointer-cast",
         "-I",str(inc),"-x","c","-","-o",exe],input=c,text=True,check=True)
    data = " ".join(str(i) for case in cases for i in case)
    out = run([exe],input=data,capture_output=True,text=True,check=True)
    losses = list(map(int,out.stdout.split()))
    sample = sorted(losses[2:])
    print("grouped, striped, random p50/p95", *losses[:2],sample[499],sample[949])
# At the first viable age cutoff, how many removals actually overlap the fit?
for case, count in zip(cases, losses, strict=True):
    age = {slot:j+1 for j,slot in enumerate(case)}
    cut = min(max(age[k],age[k+1]) for k in range(160) if k%4!=3)
    assert cut == count
print("An adjacent pair exists within every observed victim set.")
```

Expected output with Python 3.12

```text
blocks, followers, >=5 followers, sector 16 1333 7211 1151 902
grouped, striped, random p50/p95 2 41 13 24
An adjacent pair exists within every observed victim set.
```

</details>

[build]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/make_disc.py#L95-L100
[objects]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/link_m12.py#L166-L172
[flags]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/link_m12.py#L31-L50
[includes]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5373-L5389
[bench]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/README.md#L3-L18
[master]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/speed/rt/rt.c#L2345-L2359
[fill]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5402-L5428
[piece]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5315-L5331
[group]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5593-L5647
[block]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L247-L275
[layout]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/link_m12.py#L73-L84
[pool]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L1098-L1151
[yield]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/sel_mus_gfx.h#L8-L35
[config]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/link_m12.py#L23-L25
[iqb]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/speed/rt/rt.c#L2557-L2561
[rk]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L1-L30
[ring]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/speed/rt/rt.c#L2267-L2323
[tailtables]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/speed/rt/rt.c#L2436-L2449
[keep]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/keep9.h#L1-L33
[ovr]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/ovl_run.h#L1-L37
[pin]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/ovl_run.h#L256-L292
[limits]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/link_m12.py#L282-L285
[put]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L128-L155
[place]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L58-L81
[packer]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/data/romd_blk.py#L41-L63
[rows]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/data/lists/romd_blocks.txt#L1-L1334
[pressure]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L76-L109
[hold]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/keep9.h#L158-L194
[row15]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/data/lists/romd_blocks.txt#L2-L5
[turn]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/turn.s#L1-L51
[kmap]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/keep9.h#L43-L69
[home]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/ovl_run.h#L195-L255
[format]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/data/data11.py#L49-L53
[two]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5260-L5270
[store]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L235-L239
[whole]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L186-L201
[fresh]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L156-L166
[wake]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5791-L5834
[load]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L203-L234
[rank]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/inc/romd_block.h#L240-L246
[draw]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L4869-L4904
[tile]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/cw_kit/saturn/gfx/sat_tilecache.h#L65-L89
[prefetch]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5216-L5248
[abort]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L5008-L5016
[textures]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L319-L347
[slots]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L53-L64
[reader]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/preload.c#L22-L86
[bounce]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L1422-L1437
[history]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/docs/M15_NOTES.md#L67-L72
[trial]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/cache_trial.py#L46-L90
[disc]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/make_disc.py#L127-L142
[ids]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/compare.py#L7-L11
[compare]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/compare.py#L145-L200
[changes]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/compare.py#L89-L117
[report]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/docs/M16_NOTES.md#L9-L19
[sound]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/compare.py#L120-L142
[m16check]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/docs/M16_NOTES.md#L33-L35
[sup]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/link_m12.py#L79-L84
[diag]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/maker/link12/src/art/sat_gfx.c#L67-L74
[malformed]: https://github.com/lamb2k/mvcsaturn/blob/7459f8954e9179714478d3230b44a5b2028fc7cf/tools/bench/m16_cache/test_preload.c#L74-L92
[sh]: https://antime.kapsi.fi/sega/files/sh7604.pdf#page=19
[sega]: https://segaretro.org/images/c/c7/ST-TECH.pdf#page=93
