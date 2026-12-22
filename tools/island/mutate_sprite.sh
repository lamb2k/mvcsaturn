#!/bin/bash
# Mutants of saturn/game/mvc_sprite.h against tools/island/test_sprite.c (WSL): each line "old|new" is applied once; every mutant must make the test fail. usage: mutate_sprite.sh WORKDIR
W=${1:?}; R=$(cd "$(dirname "$0")/../.." && pwd); mkdir -p "$W"; cd "$W"
i=0; killed=0
while IFS='@' read -r old new; do
  i=$((i+1)); mkdir -p m$i; cp $R/tools/island/test_sprite.c m$i/
  python3 - "$R/saturn/game/mvc_sprite.h" "$old" "$new" m$i/mvc_sprite.h <<'PY'
import sys
s=open(sys.argv[1]).read(); o,n=sys.argv[2],sys.argv[3]
assert s.count(o)>=1,o
open(sys.argv[4],'w').write(s.replace(o,n,1))
PY
  gcc -O1 -w -I m$i m$i/test_sprite.c -o m$i/t && { timeout 120 ./m$i/t > m$i/out 2>&1; rc=$?; [ $rc -ne 0 ] && killed=$((killed+1)); echo "mutant $i [$old -> $new]: rc=$rc $(tail -1 m$i/out)"; }
done <<'LIST'
hi = (hi + (u32)(int)c[0]) & 0xffffu;@hi = (hi + (u32)(int)c[0]) & 0xfffu;
hi = (hi + (u32)(int)c[0]) & 0xffffu;@hi = (hi + (u32)(u8)c[0]) & 0xffffu;
lo = (lo + (u32)y) & 0xffffu;@lo = (lo + (u32)(y & 0xff)) & 0xffffu;
lo = (lo + (u32)y) & 0xffffu;@lo = (lo + (u32)c[0]) & 0xffffu;
d4 = (((hi << 16) | lo) & d6) | d1;@d4 = (((hi << 16) | lo) | d6) | d1;
d4 = (((hi << 16) | lo) & d6) | d1;@d4 = (((hi << 16) | lo) & d6);
d[0] = MVC_BE32(d4); d[1] = raw;@d[0] = MVC_BE32(d4); d[1] = MVC_BE32(raw);
} while (--k);@} while (--k > 1);
o[0] = a1 + n * 4u;@o[0] = a1 + n * 4u + 4u;
o[1] = a2 + n * 2u;@o[1] = a2 + n * 2u - 1u;
o[2] = a4 + n * 8u;@o[2] = a4 + n * 8u - 8u;
o[4] = MVC_BE32(raw);@o[4] = raw;
o[5] = (u32)y & 0xffffu;@o[5] = (u32)y & 0xffu;
((a4 >> 16) & 0xffu) != 0x70u@((a4 >> 16) & 0xffu) != 0x71u
(a4 & 0xffffu) + n * 8u > 0x10000u@(a4 & 0xffffu) + n * 8u > 0x10008u
(a2 & 0xffffu) + n * 2u > 0x10000u@(a2 & 0xffffu) + n * 2u > 0x10002u
(a1 & 0xffffu) + n * 4u > 0x10000u@(a1 & 0xffffu) + n * 4u > 0x10004u
pg < 0x40u || pg - 0x90u < 3u@pg < 0x41u || pg - 0x90u < 3u
pg == 0xffu@pg == 0xfeu
(a1 & 1) || (a4 & 3)@(a4 & 3)
raw = MVC_LD32U(s); s += 4;@raw = MVC_LD32U(s); s += 2;
#define MVC_LD32U(p) ((u32)((const u16 *)(p))[0] | (u32)((const u16 *)(p))[1] << 16)@#define MVC_LD32U(p) ((u32)((const u16 *)(p))[1] | (u32)((const u16 *)(p))[0] << 16)
(a1 & 1) || (a4 & 3)@(a1 & 1)
LIST
echo "mutants $i killed $killed"
