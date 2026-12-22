#!/bin/bash
# Mutants of saturn/game/mvc_gfxloops.h against tools/island/test_gfxloops.c (WSL): each line "old@new" is applied once; every mutant must make the test fail. usage: mutate_gfxloops.sh WORKDIR
W=${1:?}; R=$(cd "$(dirname "$0")/../.." && pwd); mkdir -p "$W"; cd "$W"
i=0; killed=0
while IFS='@' read -r old new; do
  i=$((i+1)); mkdir -p m$i; cp $R/tools/island/test_gfxloops.c m$i/
  python3 - "$R/saturn/game/mvc_gfxloops.h" "$old" "$new" m$i/mvc_gfxloops.h <<'PY'
import sys
s=open(sys.argv[1]).read(); o,n=sys.argv[2],sys.argv[3]
assert s.count(o)>=1,o
open(sys.argv[4],'w').write(s.replace(o,n,1))
PY
  gcc -O1 -w -I m$i m$i/test_gfxloops.c -o m$i/t && { timeout 120 ./m$i/t > m$i/out 2>&1; rc=$?; [ $rc -ne 0 ] && killed=$((killed+1)); echo "mutant $i [$old -> $new]: rc=$rc $(tail -1 m$i/out)"; }
done <<'LIST'
k = (lim > p + 4u) ? ((lim - p + 3u) >> 2) : 1u;@k = (lim > p + 4u) ? ((lim - p) >> 2) : 1u;
k = (lim > p + 4u) ? ((lim - p + 3u) >> 2) : 1u;@k = (lim > p) ? ((lim - p + 3u) >> 2) : 1u;
a[ar] += 4u * k * n;@a[ar] += 4u * k * n - 4u;
d[cr] |= 0xffffu;@d[cr] |= 0xfffeu;
fl[2] = (lim < np);@fl[2] = (lim <= np);
fl[3] = (int)(((lim ^ np) & (lim ^ res)) >> 31);@fl[3] = (int)(((lim ^ np) & (lim ^ res)) >> 30);
fl[1] = ((int)res < 0);@fl[1] = ((int)res <= 0);
if (orr) { for (u32 i = 0; i < cnt; i++) q[i] = (q[i] & mx) | my; }@if (orr) { for (u32 i = 0; i < cnt; i++) q[i] = (q[i] | mx) | my; }
if (orr) { for (u32 i = 0; i < cnt; i++) q[i] = (q[i] & mx) | my; }@if (orr) { for (u32 i = 0; i < cnt; i++) q[i] = (q[i] & mx) ^ my; }
else { for (u32 i = 0; i < cnt; i++) q[i] &= mx; }@else { for (u32 i = 0; i < cnt; i++) q[i] |= mx; }
last = MVC_BE32(q[cnt - 1u]);@last = MVC_BE32(q[cnt - 2u]);
s = v + add;@s = v + add + 1u;
x = (s < v);@x = (s <= v);
a3 = lng ? a0 + (ix << 4) : a0 + (u32)(int)(short)(ix << 4);@a3 = lng ? a0 + (u32)(int)(short)(ix << 4) : a0 + (ix << 4);
d[0] = ix << 4; d[2] = s;@d[0] = ix; d[2] = s;
fl[4] = (int)x;@fl[4] = 0;
len = step * (m - 1u) + inc * (n - 1u) + omax + 4u;@len = step * (m - 1u) + inc * (n - 1u) + omax;
len = step * (m - 1u) + inc * (n - 1u) + omax + 4u;@len = step * (m - 1u) + inc * (n - 1u) + 4u;
len = step * (m - 1u) + inc * (n - 1u) + omax + 4u;@len = inc * (n - 1u) + omax + 4u;
else { a[4] = a4 + inc * n; d[5] |= 0xffffu; }@else { a[4] = a4 + inc * (n - 1u); d[5] |= 0xffffu; }
if (outer) { a[2] += step * m;@if (outer) { a[2] += step * (m - 1u);
a[4] = a4 + step * (m - 1u) + inc * n;@a[4] = a4 + step * m + inc * n;
d[5] = 0xffffu; d[6] |= 0xffffu;@d[5] |= 0xffffu; d[6] |= 0xffffu;
d[5] = 0xffffu; d[6] |= 0xffffu;@d[5] = 0xffffu; d[6] |= 0xfffeu;
u32 n = outer ? K + 1u : (d[5] & 0xffffu) + 1u,@u32 n = outer ? K : (d[5] & 0xffffu) + 1u,
m = outer ? (d[6] & 0xffffu) + 1u : 1u@m = outer ? (d[6] & 0xffffu) : 1u
a4 = outer ? a[2] : a[4]@a4 = a[4]
a[1] = a1; a[3] = a3;@a[1] = a1; a[3] = a3 - 4u;
a0 < 0x8000u@a0 < 0x7000u
a1 + 2u * n * m > 0x400000u@a1 + 2u * n * m > 0x400002u
a0 + 0x100010u > 0x400000u@a0 + 0x100010u > 0x400010u
if (o1 > omax) omax = o1;@
r3 = s[3] | bi;@r3 = s[3];
d[4] = imm; d[7] |= 0xffffu;@d[7] |= 0xffffu;
a[0] += len; a[1] += len;@a[0] += len; a[1] += len - 16u;
mvc_gl_fmove(fl, d[3]);@mvc_gl_fmove(fl, d[2]);
if ((p & 3u) || (p >> 24) ||@if ((p & 3u) ||
(p & 0xffffu) + len > 0x10000u@(p & 0xffffu) + len > 0x10004u
(pg - 0x90u) < 3u@(pg - 0x90u) < 4u
pg == 0x70u@pg == 0x71u
if ((p & 3u) ||@if ((p & 1u) ||
if (ar == lr || ((p | lim) >> 24)) return 0;@if (ar == lr) return 0;
if (vr == cr) return 0;@
if (xr == cr || (orr && yr == cr)) return 0;@if (xr == cr) return 0;
mx = MVC_BE32(d[xr]), my = MVC_BE32(d[yr])@mx = d[xr], my = MVC_BE32(d[yr])
(inc | o0 | o1 | o2 | o3 | step) & 3u@(inc | o0 | o1 | o2 | o3) & 3u
if (a[ar] & 2u) {@if (a[ar] & 3u) {
while (cnt) { h[0] = h0; h[1] = h1; h += 2; cnt--; }@while (cnt) { h[0] = h1; h[1] = h0; h += 2; cnt--; }
if (lng ? (a0 + 0x100010u > 0x400000u) : (a0 < 0x8000u || a0 + 0x8010u > 0x400000u)) return 0;@if (lng ? (a0 + 0x100010u > 0x400000u) : (a0 + 0x8010u > 0x400000u)) return 0;
if (!(a3 & 3u) && (a3 & 0xfffu) <= 0xff0u) {@if ((a3 & 0xfffu) <= 0xff0u) {
if (!(a3 & 3u) && (a3 & 0xfffu) <= 0xff0u) {@if (!(a3 & 3u)) {
LIST
echo "mutants $i killed $killed"
