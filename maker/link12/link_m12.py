"""link_m12.py OUT [--compare DIR]: RT.BIN, LW.BIN, CART.BIN and OVL.BIN from the translated objects of step one and our own sources, in one run.

What it does: 1 the ROM's pictures and program  2 generated headers  3 our own 20 objects  4 the link  5 the four files  6 compare.
Everything that belongs to M6 stands in the part INPUTS; the code below it knows no address of M6. A later disc gets its own INPUTS.
Lines marked WAS name what M6's own build took from a finished build, and where that really comes from.
"""
import sys,os,re,json,struct,subprocess,shutil,zipfile,hashlib,collections,concurrent.futures as cf
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent

# ============================================================ INPUTS (M6) ============================================================
ROMZIP=os.environ['MK_ROMZIP']                              # the tester's ROM set
VIEWS=HERE/'../prog/dumps'                                    # prog.bin, ops.bin: made from ROM set and key by ../dumps.py
CODE=HERE/'../prog/r1/final'                                  # translated objects: 82 chunks, dispatch, 240 groups (../prog/run.py, stage2.py)
EDITED={'c13':'c13','c18':'c18','c36':'c36','c49':'c49','c65':'c65'}   # chunks with HOME's edits by address, taken from:
EDITS=HERE/'../prog/r1/home'
COMPILER=os.environ['MK_COMPILER']   # gcc 9.3 for SH-2
S=HERE/'src'                                                  # our sources, frozen copies
LISTS=HERE/'lists'                                            # game derived numbers: rom_granules.bin (which 64 byte pieces of the ROM stay in the cart), select_tiles.txt (37 tile numbers)

# --- numbers for the generated headers. WAS: gen/ of build_adaptive (24 Nov) and header copies in scratch-7e27bf5d and scratch-8cf61726
OVL_SLOTS=[(53248,0x22c1e0,0),(43792,0x2391e0,0),(42992,0x243cf0,0),(40544,0x24e8e0,0)]+[(16384,0x2787000+0x4000*i,1) for i in range(8)]   # code slots: size, place, kind
ROM_CFG=dict(ROMG_BASE='0x27ac000u',ROMG_NT='320',ROMG_ARENA='0x27b6000u',ROMG_ARENA_BYTES='278528u',ROMG_FILL_U='16',ROMG_FILL_N='24',ROMD_BASE='0x27a7000u',ROMD_N='2',ROMD_OPXN='2',ROMD_CAP='0',ROMD_LISTMAX='4')
ART_CFG=dict(ART_DIR='0x0245f000u',ART_NSETS='0',ART_POOLLIST='0x0245e000u')
# directory of ROMG.BIN: entry: (first sector, bytes). Follows from the granule lists (granpack.py); 60 to 62 were added later by hand made parts, so for them these numbers are all there is here
ROMG_DIR={2:(0,65728),4:(33,52992),6:(59,34432),8:(76,41216),10:(97,41216),12:(118,57792),14:(147,46464),16:(170,49152),18:(194,27328),20:(208,51776),22:(234,29568),24:(249,39872),26:(269,28800),28:(284,64960),30:(316,39680),32:(336,38912),34:(355,53760),36:(382,154944),38:(458,182272),40:(547,212288),42:(651,174720),44:(737,199552),48:(835,35264),49:(853,30912),50:(869,21568),51:(880,32000),52:(896,37248),53:(915,17280),54:(924,41664),55:(945,21440),56:(956,16128),57:(964,53760),60:(1021,17920),61:(1012,18432),62:(997,30144),63:(991,10560)}
LOADING_FONT=dict(text='NOW LOADING',base=0x800000,palette=0x70ce)   # WAS: colours read from a MAME screenshot; they are the 16 words at this ROM address

# --- switches of our own objects
BASE='''-m2 -mb -O2 -ffixed-r14 -fno-strict-aliasing -fno-builtin -ffreestanding -w'''.split()
D_ALL='''-DROMFINE -DROMDEMAND -DMVC_RFP_EXT -DSAT_OVL -DSAT_BGDIRTY -DSAT_PALDIRTY -DSAT_PALTRAP -DSAT_OPX_CACHE=1 -DSAT_OPX_PG=1 -DSAT_OPX_V2 -DSAT_OPX_LEAN -DSAT_DISP_CACHE=1 -DSAT_VRAM_ALL_LOW
 -DSAT_GFX_YABA -DFIGHT_PIECE=8u -DSAT_IRQQ -DSAT_IQ_ON=1 -DBN_POLL_PC=0xd5ae4u -DBN_POLL_SLOT=14 -DSAT_SND_AUTO_GF=60 -DSAT_SND_IDLEONLY -DMVC_OBJ_LATCH_BANK -DMVC_HOME_ATTRACT_TEXT -DSAT_ROMG_TAIL_TABLES
 -DSAT_PAD2 -DSAT_RDC_COLD -DSAT_RLOG_OFF -DROMGRAN -DSAT_SOUND=1 -DSAT_SND_START=0 -DROMG_FILL -DSAT_LOADIND -DMVT6_VLC2 -DMVT6_V2ASM -DSAT_ZAM_SNAP'''.split()
D_MUSIC='-DMVC_AUDIO_STREAM=1 -DSTR_REFILL=20480UL -DSTR_STEPF=10u -DSAT_LD_NW -DMVC_AUDIO_NW'.split()
# --- what changes from disc to disc: written here by the step that takes a new disc over (D_NEW is added to the lists below)
D_NEW=dict(gfx='-DMVC_POSE_WHOLE=1 -DMVC_CUT_EARLY_EE=1 -DMVC_PIECE10=1 -DMVC_SEL_MUSIC=1 -DHOME_COPY_ALL=1 -DMVC_LONG_READ=1 -DMVC_LONG_MORE=1 -DMVC_MUS_TURN=1 -DHOME_TOSS=1 -DMVC_PICK_CALL=1 -DMVC_END_TILES=1 -DMVC_CRED_AHEAD=1 -DMVC_END_BLOCK=1 -DMVC_CRED_YIELD=1 -DMVC_END_ORDER=1 -DMVC_BK_KEEP=1 -DMVC_BOSS_GIVE=1 -DMVC_ROOM=1 -DMVC_FACE_LEVEL=1 -DMVC_DEMO_TWO=1 -DMVC_READ_AGAIN=1 -DMVC_PART_SUM=1 -DMVC_DEMO_ONE=1 -DMVC_FACE_BACK=1 -DMVC_READ_ON=1 -DMVC_WAIT_SHOW=1 -DMVC_OPEN_CATCH=1 -DMVC_OPEN_QUIET=1 -DMVC_ROMD_BLOCK=1 -DMVC_PIECE_ONE=1 -DMVC_RK_QUICK=1 -DMVC_STILL_ALL=1 -DMVC_DEMO_LONE=1 -DMVC_PART_ROOM=1 -DMVC_BOUNCE_OWN=1 -DMVC_SEL_WHOLE=1 -DMVC_CV_KEEP=1 -DMVC_RK_HIT=1 -DMVC_PAGE_ROOM=1 -DMVC_STAGE_SURE=1 -DMVC_FACE_ONE=2 -DMVC_COLD_LOW=1 -DMVC_BIG_N=64 -DMVC_SMX_N=64 -DMVC_GRAN_NW=1 -DMVC_KEEP_READ=1 -DMVC_LONG_ALL=1 -DMVC_FACE_DEMO=1 -DMVC_RK_FRESH=1 -DMVC_LONG_ONE=1 -DMVC_WHITE_BACK=1 -DMVC_COPY_IDLE=1 -DMVC_DEMO_FACE=1 -DMVC_TAB_LOW=1 -DMVC_SCENE_DARK=1 -DMVC_CARD_REST=1 -DMVC_FILE_LAST=1 -DMVC_FT_KEEP=1 -DMVC_CF_KEEP=1 -DMVC_BLACK_BARE=1 -DMVC_TUNE_FIRST=72 -DMVC_TITLE_PLAN=1',audio='-DMVC_SEL_MUSIC=1 -DMVC_PICK_CALL=1 -DMVC_SEL_EARLY=1 -DMVC_BOUNCE_OWN=1 -DMVC_STR_PLACE=1 -DMVC_TUNE_LOW=1',rt='-DMVC_BLOCK_ONCE=1 -DHOME_PAD_PASS -DSAT_OPX_SAFE',home='-DHOME_TOSS=1 -DTOSS_HALF -DHOME_KEYQ -DTOSS_NONE -DSTR_BEGIN=32768u -DHOME_PAD_PASS -DHOME_KEY_FOLD=1 -DHOME_KEYQ64=1 -DHOME_STAGE_VOTE=1 -DHOME_KEY_DROP=1 -DHOME_MENU_TAP=1',toss='-DTOSS_IQB=0x027ab400u')
MUS_PAGE=1                                                   # 1: the last page of the cart holds the select music and HOME's start pieces; the pool has 691 pages
D_LIVE='-DMVC_HOME_LIVE -DSAT_VBT_N=16'.split()
D_AUDIO='''-DMVC_STREAM_HANDOFF=1 -DMVC_STR_SLOT_REFILL -DMVC_STR_REUSE_DRAIN -DMVC_AUDIO_COMPACT=2 -DMVC_DEMAND_RESUME=1 -DMVC_STR_COMMIT=1 -DMVC_NK_BYTES=8192 -DMVC_UI_BYTES=40960UL -DMVC_MUS07=1 -DMVC_LOOP_FADE=1 -DMVC_BUSY_FIX=1 -DMVC_RESUME_IDENTITY=1 -DMVC_CACHE_SKIP_BUSY=1'''.split()+D_NEW['audio'].split()
D_RT='''-DROMG_TAIL_MIN_FREE=512 -DMVC_FILL_BOOT_SLOTS=16 -DMVC_STAGE_RESERVE=1 -DMVC_MATCH_ROM=2 -DMVC_BOUNDARY -DMVC_TITLE_ROM=1 -DMVC_TITLE_OVERLAYS=1 -DMVC_INTRO_OVERLAY=1 -DMVC_OVL_RUN=1 -DOVL_LOGN=32
 -DMVC_DEMO_HOLD=1 -DSAT_IQB -DMVC_UPD_CLOCK=1 -DSAT_FLHOLD -DMVC_KEEP_BLOBS=1 -DMVC_KEEP_PACK=1 -DMVC_STAGE_WAIT=1 -DMVC_OBJ_HOLD=1 -DMVC_OBJ_HOLD_OUT=1 -DMVC_OBJ_HOLD_WHERE=28'''.split()+D_NEW['rt'].split()
D_GFX='''-DMVC_CAD_PLOT_COST=1 -DMVC_OVL_IN_PLACE -USAT_GFX_YABA -DMVC_OVL_ASYNC=0 -DMVC_OVL_KEEP=1 -DMVC_ROMD_KEEP=2 -DMVC_BOSS_QUOTE=1 -DMVC_BLANK_LAST=1 -DMVC_SCORE_ART=1 -DMVC_END_ART=1 -DMVC_MAP_ART=1
 -DMVC_OVL_KEEP_START=1 -DMVC_SPLIT_LATE=1 -DMVC_OVL_RUN=2 -DMVC_CAD_LAX=1 -DMVC_ROMD_PIECE=1 -DMVC_CAD_LAX_START=1 -DMVC_CLEAN_CUT=1 -DMVC_PIECE_SOON=0 -DMVC_LOSER_ART=1 -DMVC_SEL_AHEAD=1 -DMVC_ATTRACT_ART=1
 -DMVC_BOSS_AHEAD=1 -DMVC_SEL_POSE=1 -DMVC_KEEP_SCATTER=0 -DMVC_HIDDEN_AHEAD=1 -DMVC_SLOT_HELD=2 -DMVC_PRIO_CAP=1 -DMVC_BIG_N=256 -DMVC_SEL_SOON=1 -DMVC_SUPER_BG=1 -DMVC_DEMO_HOLD=1 -DMVC_DEMO_PIECE=1
 -DMVC_WHITE_PAL=1 -DMVC_UPD_CLOCK=1 -DMVC_VS_CARD=1 -DMVC_TITLE_AGAIN=1 -DMVC_SEL_JOIN=1 -DMVC_TITLE_LATE=1 -DMVC_QUOTE_WHITE=1 -DMVC_TITLE_FIRST=1
 -DMVC_SEL_CUT=1 -DMVC_AGE_WRAP=1 -DMVC_SEL_BACK=1 -DMVC_MUS_FIRST=0 -DMVC_CAD_LAX_MAX=16u
 -DMVC_RK_ARENA=1 -DMVC_KO_AHEAD=1 -DMVC_ST_TRUST=1 -DMVC_MAP_CLOCK=1 -DMVC_BOOT_SKIP=1 -DMVC_RESET_CUT=1 -DMVC_OFF_FIRST=1 -DMVC_CUT_LIST=1 -DMVC_CV_LATE=1 -DMVC_FIG_WHOLE=1 -DMVC_PAUSE_WHITE=1
 -DMVC_ANIM_AHEAD=1 -DMVC_LATE_FIGHT=1 -DMVC_LATE_WAIT=1 -DMVC_STAGE_CUT=1 -DMVC_POSE_CUT=1 -DMVC_GRAN_STEP=1 -DMVC_LOW_ROOM=1 -DMVC_STAGE_WAIT=1 -DMVC_STAGE_ROOM=1
 -DMVC_BAND_CUT=1 -DMVC_CUT_EARLY=1'''.split()+D_NEW['gfx'].split()+['-DMVC_FAR_FOLLOW=1']
D_HOME='-DHOME_SCORE -DHOME_KEYS -DHOME_SEL_SOON -DHOME_STATE -DHOME_ADV_SKIP -DHOME_DEMO_START -DHOME_CART_GATE -DHOME_STAGE_KEEP -DHOME_LOOP_ASK -DHOME_LIST_CLEAR -DHOME_RESET_CUT -DHOME_STAGE_CUT -DHOME_CUT_EARLY'.split()+D_NEW['home'].split()
D_TELE='-DTELE_WATCH=0 -DTELE_WORDS=0xc00 -DTELE_COPY=0x1400'.split()     # WAS: tele.o was changed by hand in one byte (12 to 20 KB copied at start) and its source was not kept; src/speed/tele/tele.c is its tele_c.c without the later pause mark
# rt.o is placed by hand so that no other function moves: these functions go behind _mvc_rfx, then 28 free bytes; _obj_turn goes behind _gl_demand_table; the other free bytes stand where the code got shorter than M8's
CODEC=['-DMVT6_PAIR', '-DMVT6_LOW', '-DMVT6_WORDS=1', '-DPADN=16']      # the sprite decoder: [] = table layout 1; ['-DMVT6_PAIR','-DPADN=8'] = layout 2 (art/lists/sprites.txt must say the same)
# the decoder's two objects belong together, and to one table layout of the sprite files: layout, tables in low RAM (sat_gfx.c with MVC_TAB_LOW), sums of mvt6.o and mvt6_v2.o. Any other mix refuses every sprite file in the game, so the link step stops
CODEC_PAIRS=[(1,False,'c43929c4','043ab697'),(2,False,'129612ad','4a5a7a36'),(2,True,'e10572ff','8c77ef29'),(2,True,'9746595e','62646e42')]
LOW_ROW='*sat_gfx.o(.one_lw) . = ALIGN(4);'      # a line of the linker script in front of byte 0x32b78 of the low program
LW_TAIL='*home.o(.stage_lw) . = ALIGN(4); *sat_gfx.o(.card_lw) . = ALIGN(4);'      # a line behind LW_SIZE: the last own bytes of the low program
RFX_LEAF=True      # the short path of mvc_rfx (src/speed/rt/rfx_leaf.s)
RT_TURN=('_gl_demand_table','_obj_turn');RT_BEHIND=('_mvc_rfx',['_fl_held','_fl_take','_fl_enter']);RT_PADS=[('_mvc_rfx', '_iqb_pad', 28), ('_mvc_ld_hold_fs', '_pad2__mvc_ld_hold_fs', 4), ('_gl_demand_table', '_pad2__gl_demand_table', 12), ('_IOW16', '_pad2__IOW16', 60), ('_mvc_ovl_tick', '_pad2__mvc_ovl_tick', 48), ('_mvc_rom_quiesce', '_pad2__mvc_rom_quiesce', 88), ('_mvc_rom_tick', '_pad2__mvc_rom_tick', 44)]
HOME_STUBS='f_d0bee f_d0da2 f_cf3ac f_cec2e f_cfcb4 f_cdc34 f_ce91e f_ce624 f_cf9c0 f_cf5dc f_cdc42 f_d0376 f_cf7c4 f_cefe6 f_cdedc f_d003a'.split()
HOME_KEEP='''home_boundary home_irq home_response home_begin home_video home_claim home_append home_plotted home_complete home_text mvc_home_secret mvc_home_tick home_pads home_wait mvc_home_hit home_demo_wait home_f_d0ffe home_f_d118c
 home_f_d0568 home_f_d0990 home_f_d0bee home_f_d0da2 home_f_cf3ac home_f_d003a home_f_cec2e home_f_cfcb4 home_f_cdc34 home_f_ce91e home_f_ce624 home_f_cf9c0 home_f_cf5dc home_f_cdc42 home_f_d0376 home_f_cf7c4 home_f_cefe6 home_f_cdedc
 home_menu_request home_menu_ready home_menu_release home_menu_pad home_secrets keys_text keys_edit practice_on score_goal match_on mvc_home_helper home_edges home_again match_req memset'''.split()

# --- layout. A number is a chunk; ('at', n) moves to byte n of the section; text is a line of the linker script
OWN_ORDER='sh2zam_vlc2_consts sh2zam_memo_trim rt pad readout sat_gfx loadind mvt6 sat_tilecache sat_vdp1 sat_vdp2 sat_layer ctx hrd_dec mvt6_v2 mvc_audio'.split();OWN_LAST='home menu bgdmark tele'.split()   # order on the link line, chunks between them
CART0=[('at',0),'dispatch',49,48,51,44,50,46,53,'AUDIO',('at',0x3b018),47,65,55,54,60,66,52,67,57,58,56,75,64,72,63,68,62,70,61,59,77,69,74,76,78,80,73,79]
AUDIO_CART='mvc_audio_service be32 tab_bind cd_play_track cd_level channel_end req_pending file_name scsp_copy cache_forget mark_loaded plan_unmark str_stop str_commit smpc cd_service preempted.isra.0 mus_post music_stop mvc_audio_disc_begin mvc_audio_disc_end mvc_audio_release mvc_audio_match_ready mvc_audio_io_write8'.split()
CART2=[81]
LOW=[33,34,35,36,38,39,40,41,42,43,45,('at',0x32b78)]
HIGH=[('at',0x12c18),0,1,2,3,4,5,6,7,8,'*sat_gfx.o(.art_nw) . = ALIGN(4); *home.o(.key_end) . = ALIGN(4);',('at',0x2a4bc),*range(9,33),37,71]
AT=dict(eerow_a=0x6013080,eerow_h=0x6013710,padrow=0x6012e00,sm_rc=0x6012ea8,muspage=0x2786000,tele=0x600e000,cartin=0x24d1e00,cart0=0x2460000,cart2=0x24d2900,homecart=0x245e580,hometext=0x245fd84,blk=0x6011000,blk_k=0x600f1c0,sup=0x6010600,homeblk=0x6011800,lw=0x259000,hw=0x6014000)
RT_SPLIT=0x5adc;LW_SIZE=0x3a670;HW_SIZE=0x9287d;HOME_DATA=0x6c0      # rt's data starts here; sizes of LW and RT; HOME's zeroed data in front of the rest
MUST=dict(_sat_vbt=0x293ea0,___lw_end=0x2ff5b0,___hw_end=0x60efde0);FREE=dict(low=(0x300000,'___lw_end',1024),high=(0x60f0000,'___hw_end',512))
RT_CLEAR='_mvc_intro_overlay'                                 # this byte is 0 in RT.BIN and 1 in the link

# --- CART.BIN outside the program. WAS: taken from the finished disc of scratch-65c74877, which had it from pack_a and build.py
CART_BASE=0x2400000;CODE_ZONE=(0x60000,0xd3000)
MARKERS=[(0x387000,0x3a7000,0xe5),(0x3a7000,0x400000,0xe6)]   # code window; ROM frames and granule arena
POOL_AT=0x5e000;DIR_AT=0x5f000;POOL=(0xd3,0x387-MUS_PAGE);STAGE_PAGES=53       # free pages for pictures, the page list, the directory page
OLD_MX_PAGES=[0x45,0x52,0x67,0x65,0x74,0x49,0x69,0x6b,0x72,0x78,0x90,0x93,0x76,0x77,0x79]   # pages of the 15 fighter files of the base build (not M6's own sizes; M6 kept them)
COPIED=[('title_in',0xd7f00,0xfc),('tele',0xd3000,0x11c0),('blk_k',0xd41c0,0x1440),('sup',0xd5600,0xa00),('blk',0xd6000,0x800),('homeblk',0xd6800,0x1400),('padrow',0xd7e00,0xa8),('sm_rc',0xd7ea8,0x58)]          # link section, place in CART.BIN, room: copied to high RAM at start
SUMMED=[('homecart',0x5e580,0xa7c),('hometext',0x5fd84,0x278)];SUM_START=0x484d454e;PAGE=(0x386000,0x1000);EEROW=(0x690,0xdc)         # HOME's tables with a sum behind them

# --- OVL.BIN
OVL_LINK=OVL_SLOTS[0][1]
OVL_DROP={71:(0x11b56,0x11c5c)}                               # this table range is in the resident OPX.BIN already, group 71 leaves it out
# ========================================================== END OF INPUTS ==========================================================

OUT=Path(sys.argv[1]).resolve();O=OUT/'obj';G=OUT/'gen';TMP=OUT/'tmp'
for d in(OUT,O,G,TMP):d.mkdir()
J=Path(COMPILER);GCC=J/'bin/sh-elf-gcc.exe';OBJCOPY=J/'sh-elf/bin/objcopy.exe';NM=J/'sh-elf/bin/nm.exe'
ENV=dict(os.environ,PATH=f"{J/'bin'};{J/'sh-elf/bin'};"+os.environ['PATH'],TMP=str(TMP),TEMP=str(TMP),TMPDIR=str(TMP))
def run(*c,cwd=O):
    r=subprocess.run([str(x) for x in c],cwd=cwd,env=ENV,capture_output=True,text=True)
    if r.returncode:raise SystemExit('%s\n%s'%(' '.join(map(str,c))[-300:],r.stderr[-2000:]))
    return r.stdout
def need(x,why):
    if not x:raise SystemExit('STOP: '+str(why))

# ------------------------------------------------------------ 1 ROM
groups=json.loads((CODE/'ovl/groups.json').read_text())['groups']
prog,ops=(VIEWS/'prog.bin').read_bytes(),(VIEWS/'ops.bin').read_bytes()
def pictures():      # the 32 MB picture region: four chips of 16 bits side by side, then CPS2's reordering inside each 2 MB
    z=zipfile.ZipFile(ROMZIP);out=[]
    def un(a):
        n=len(a)
        if n<=2:return a
        q=n//4;a=np.concatenate([un(a[:n//2]),un(a[n//2:])]);return np.concatenate([a[:q],a[2*q:3*q],a[q:2*q],a[3*q:]])
    for bank in((13,15,17,19),(14,16,18,20)):
        w=np.stack([np.frombuffer(z.read('mvc.%dm'%k),'<u2') for k in bank],1).reshape(-1).view('<u8');out+=[un(w[i:i+0x40000]) for i in range(0,len(w),0x40000)]
    return np.concatenate(out).view('u1')
gfx=pictures()
def pens(raw):       # rows of 4 plane bytes -> 8 pens
    b=np.unpackbits(raw.reshape(-1,4),axis=1).reshape(-1,4,8);return b[:,0]|b[:,1]<<1|b[:,2]<<2|b[:,3]<<3
def packed(p):p=np.where(p==15,0,p+1).reshape(-1);return ((p[0::2]<<4)|p[1::2]).astype('u1').tobytes()

# ------------------------------------------------------------ 2 headers and the ROM part of the cart
gran=np.unpackbits(np.frombuffer((LISTS/'rom_granules.bin').read_bytes(),'u1'),bitorder='little').reshape(65536,64).any(1)     # one flag for 64 ROM bytes
def rom_pack():      # every 4 KB of the ROM keeps only its marked granules; a page is slid to the first place where they fall into free room
    pages=[list(np.nonzero(gran[p*64:p*64+64])[0]) for p in range(1024)]
    for p in range(1023):
        if pages[p] and pages[p][-1]==63:pages[p].append(64)      # a read over the end of a piece finds the next bytes
    occ=bytearray(65536+66);base=[None]*1024;first=0;img=bytearray(0x400000)
    for p in sorted((p for p in range(1024) if pages[p]),key=lambda p:(-len(pages[p]),p)):
        L=pages[p];s=first-L[0]
        while any(occ[s+g] for g in L):s+=1
        for g in L:occ[s+g]=1;img[(s+g)*64:(s+g)*64+64]=prog[p*4096+g*64:p*4096+g*64+64]
        base[p]=s*64
        while occ[first]:first+=1
    return img,base
rom,rom_base=rom_pack()
gen=lambda n,t:(G/n).write_text(t+'\n');defs=lambda d:'\n'.join('#define %s %s'%k for k in d.items());braces=lambda v:'{'+','.join(map(str,v))+'}'
gen('art_cfg.h',defs(ART_CFG));gen('rom_cfg.h','#ifndef ROMGRAN\n#define ROMGRAN 1\n#endif\n'+defs(ROM_CFG))
gen('inscript.h','#define SAT_INSCRIPT_N 0\nstatic const unsigned sat_inscript[0][4] __attribute__((section(".cartin"), aligned(4))) = {};')
gen('ovl_cfg.h',defs(dict(OVL_NSLOT=len(OVL_SLOTS),OVL_SSZ=braces('%du'%a for a,_,_ in OVL_SLOTS),OVL_SBASE=braces('%#xu'%b for _,b,_ in OVL_SLOTS),OVL_SKIND=braces(c for _,_,c in OVL_SLOTS),OVL_LINK1='%#xu'%OVL_LINK,OVL_NG=len(groups),OVL_MATCH=1)))
CI=' __attribute__((section(".cartin"), aligned(4)))'
gen('rom_gdir.h','static const u32 rom_gdir[64][2]'+CI+' = '+braces('{%d,%d}'%ROMG_DIR.get(i,(0,0)) for i in range(64))+';')
gen('rom_lists.h','static const u16 rom_lt[64][2]'+CI+' = '+braces(['{0,0}']*64)+';\nstatic const u16 rom_ll[1]'+CI+' = {0};')
gen('romg.h','const u8 sat_romg[8192] = '+braces(np.packbits(gran,bitorder='little'))+';')
gen('rompack.h','#define ROMPACK 1\nstatic const int rompack_base[1024] = '+braces('(-2147483647-1)' if b is None else b for b in rom_base)+';')
HOT=[int(x) for x in re.search(r'hot_key\[28\]=\{([\d,]+)\}',(S/'speed/rt/rt.c').read_text(encoding='utf-8'))[1].split(',')]
gen('hot_data.inc',','.join(str(b) for k in HOT for b in prog[16*k:16*k+16]))      # 28 often read pieces of the ROM, 16 bytes each
BK=[int(x) for x in re.search(r'boundary_keys\[28\][^=]*=\{([\d,]+)\}',(S/'speed/rt/rt.c').read_text(encoding='utf-8'))[1].split(',')]
gen('boundary_values.inc',','.join(str(b) for k in BK for b in prog[64*k+62:64*k+66]))      # 28 reads over the edge of a 64 byte piece
gen('bt_id.inc',','.join(map(str,struct.unpack_from('>8H',ops,0x15c94))))
glyph=lambda c:pens(gfx[LOADING_FONT['base']+64*ord(c):][:64].reshape(8,2,4)[:,0,:])
used={int(x) for c in LOADING_FONT['text']+'FREE PLAY' for x in np.unique(glyph(c))}-{15};lut=[0]*16
for k in used:
    v,=struct.unpack_from('>H',prog,LOADING_FONT['palette']+2*k);n=lambda s:((v>>s)&15)*17>>3;lut[k+1]=0x8000|n(0)<<10|n(4)<<5|n(8)
gen('loading_texture.inc',', '.join(map(str,packed(np.concatenate([glyph(c) for c in LOADING_FONT['text']],1))+struct.pack('>16H',*lut))))

# ------------------------------------------------------------ 3 our own objects
CW,KIT,ZAM,REPO=S/'cw_saturn',S/'cw_kit/saturn',S/'sh2zam/saturn',S/'repo_saturn'
I=lambda *p:[x for q in p for x in('-I',q)]
C=BASE+I(CW,CW/'rt',KIT,G,ZAM/'include')+D_ALL
def cc(src,name,*opt):run(GCC,*C,*opt,'-c',src,'-o',name+'.o')
sys.dont_write_bytecode=True;sys.path.insert(0,str(S));import zam_trim
def small():
    (O/'sh2zam_vlc2_consts.c').write_text(zam_trim.vlc2_consts_only((ZAM/'src/sh2zam_vlc2.c').read_text()));(O/'sh2zam_memo_trim.c').write_text(zam_trim.trim_for((ZAM/'src/sh2zam_memo.c').read_text(),['snap']))
    for n in('sh2zam_vlc2_consts','sh2zam_memo_trim'):cc(n+'.c',n)
    for f in(CW/'gfx/readout.c',CW/'gfx/loadind.c',KIT/'gfx/sat_tilecache.c',KIT/'gfx/sat_vdp1.c',KIT/'gfx/sat_vdp2.c',KIT/'gfx/sat_layer.c'):cc(f,f.stem)
    cc(CW/'codec/mvt6.c','mvt6',*[x for x in CODEC if 'PADN' not in x])
    for f in(CW/'rt/ctx.S',CW/'codec/hrd_dec.S',CW/'codec/mvt6_v2.S',S/'map/bgdmark.S'):run(GCC,'-m2','-mb','-DSAT_PALTRAP',*(CODEC if f.name=='mvt6_v2.S' else []),'-c',f,'-o',f.stem+'.o')
    cc(S/'speed/pad/pad.c','pad',*D_LIVE,'-DPAD_LATE')
    cc(S/'speed/audio/mvc_audio_m7.c','mvc_audio',*D_MUSIC,'-Os','-ffunction-sections',*D_AUDIO,*I(S/'speed/audio',S/'art/inc'))
    cc(S/'speed/tele/tele.c','tele',*I(REPO/'gfx',REPO),'-Os',*D_TELE)
    cc(S/'art/sat_gfx.c','sat_gfx',*D_MUSIC,*D_LIVE,*I(CW/'gfx',REPO/'gfx',REPO,S/'speed/obj44',S/'speed',S/'art/obj13'),*D_GFX,'-iquote',S/'art/base')
def runtime():       # rt.c, with four changes in the assembler text
    run(GCC,*C,*D_MUSIC,*D_LIVE,*I(REPO/'rt',REPO,S/'home',S/'art/ho'),*D_RT,'-S',S/'speed/rt/rt.c','-o','rt.s');t=(O/'rt.s').read_text()
    LEAF=(S/'speed/rt/rfx_leaf.s').read_text().split('@@B\n') if RFX_LEAF else None;need(not LEAF or len(LEAF)==2,'rfx_leaf.s: two parts')
    if LEAF:             # mvc_rfx: a short path without the stack in two pads; the C function keeps its place and is called mvc_rfx_long. In the assembler text: renamed in C, the compiler puts the functions out in another order
        for a in('\t.global\t%s\n','\t.type\t%s, @function\n%s:\n','\t.size\t%s, .-%s\n'):
            k,l=(a%((n,)*a.count('%s')) for n in('_mvc_rfx','_mvc_rfx_long'));need(t.count(k)==1,'rt: '+k);t=t.replace(k,l)
    long_=lambda f:'_mvc_rfx_long' if LEAF and f=='_mvc_rfx' else f
    t,n=re.subn(r'(?m)^(\s*\.long\s+)_ovl_pick1\s*$',r'\1_mvc_slot_pick',t);need(n==2,'rt: slot rule')               # the slot rule is in sat_gfx.c
    i=t.index('_sat_fatal:\n')+12;j=t.index('\t.size\t_sat_fatal')                                                     # a stop leads to the crash screen
    t=t[:i]+'\tsts\tpr,r6\n\tmov.l\t.Ltele,r0\n\tjmp\t@r0\n\tnop\n\t.align 2\n.Ltele:\n\t.long\t_tele_fatal\n'+(LEAF[0] if LEAF else '\t.space\t76\n')+t[j:]
    def behind(f,x):
        nonlocal t;k='\t.size\t%s, .-%s\n'%(f,f);need(t.count(k)==1,f);t=t.replace(k,k+x)
    def body(f):
        nonlocal t;m=re.search(r'(?:\t\.align \d+\n)*\t\.type\t'+f+r', @function\n'+f+r':\n.*?\t\.size\t'+f+r', \.-'+f+r'\n',t,re.S);need(m,f);t=t[:m.start()]+t[m.end():];return m[0]
    behind(RT_TURN[0],body(RT_TURN[1]))
    for f,name,n in RT_PADS:behind(long_(f),LEAF[1] if LEAF and name=='_pad2__IOW16' else '\t.align 2\n%s:\n\t.space %d\n'%(name,n))
    mv=''
    for f in RT_BEHIND[1]:mv+=body(f)
    behind(long_(RT_BEHIND[0]),mv);(O/'rt.s').write_text(t);run(GCC,'-m2','-mb','-c','rt.s','-o','rt0.o')
    run(OBJCOPY,'--globalize-symbol=_ovl_pick1','--globalize-symbol=_ovl_act','--globalize-symbol=_ga_top','--redefine-sym','_sat_pad_tick=_tele_vblank','--redefine-sym','_sat_gfx_unstick=_tele_wait','--redefine-sym','_rd_init=_tele_boot','rt0.o','rt.o')
def home():          # HOME: all units as one text, so that the compiler sees every caller
    H=O/'home';shutil.copytree(S/'home',H);T=I(H)+'-Os -std=gnu11'.split();X=D_MUSIC+D_LIVE+D_HOME+T+['-fno-tree-loop-distribute-patterns','-DMVC_HOME_REMATCH']
    seen=dict(home_driver='home_response home_in home_out home_begin home_video home_irq home_boundary home_claim home_append home_plotted home_complete home_freeze home_parked home_drawing home_text mvc_home_secret home_menu_request home_menu_ready home_menu_release home_menu_pad home_secrets',home_practice='home_tape tape_show practice_on practice_tick practice_start practice_damage',home_keys='keys_pads keys_text keys_edit')
    u=''
    for n in 'home_driver home_bridge home_pause home_modes pause_live home_practice home_moves home_keys'.split():
        t=(H/(n+'.c')).read_text()
        for k in seen.get(n,'').split():t,c=re.subn(r'(?m)^((?:volatile )?(?:void|int|u32|uint32_t|u8|char)(?: volatile)? \*?'+k+r'(?:\(|;| ))',r'__attribute__((externally_visible)) \1',t);need(c==1,k)
        if n!='home_driver':       # private names get the unit's name
            for k in sorted(set(re.findall(r'(?m)^static [^\n;={]*?\b(\w+)\s*(?:\(|\[|=|;)',t))):t=re.sub(r'(?<![\w>.])'+k+r'\b(?!\s*:)',n+'__'+k,t)
            u+=''.join('#undef '+k+'\n' for k in re.findall(r'(?m)^#define (\w+)',t))
        u+='#line 1 "%s.c"\n'%n+t
    (H/'home_unity.c').write_text(u);cc(H/'home_unity.c','unity',*X,'-fwhole-program','-DHOME_CART')
    A='-m2 -mb -ffixed-r14 -fno-strict-aliasing -ffreestanding -fno-builtin'.split()+T+['-ffunction-sections','-fdata-sections']
    run(GCC,*A,*D_HOME,'-c',H/'home_match.c','-o','match.o');run(GCC,*A,'-c',H/'probe_memory.c','-o','probe.o')
    if D_NEW['toss']:cc(H/'home_toss.c','toss',*X,'-fwhole-program','-DHOME_CART',*D_NEW['toss'].split())
    run(GCC,'-m2','-mb','-nostartfiles','-nostdlib','-Wl,-r,--gc-sections','-Wl,-u,_title_go',*['-Wl,-u,_'+k for k in ['toss_pre']*bool(D_NEW['toss'])+['home_pass']*('-DHOME_PAD_PASS' in D_HOME)+HOME_KEEP],*['toss.o']*bool(D_NEW['toss']),'unity.o','match.o','probe.o','-o','home.o')
    cc(H/'home_menu.c','menu',*X)
with cf.ThreadPoolExecutor(3) as ex:
    for f in[ex.submit(k) for k in(small,runtime,home)]:f.result()

# Link the report to the existing VDP1 counters and controller sample.
run(OBJCOPY,'--globalize-symbol=_v1','sat_gfx.o')
run(OBJCOPY,'--globalize-symbol=_sample','home.o')
run(OBJCOPY,'--redefine-sym','_meter_v1=_v1','--redefine-sym','_meter_sample=_sample','tele.o')

def decoder_fits():
    L=[l.split() for l in (HERE/'../art/lists/sprites.txt').read_text().splitlines()];lay=next(int(l[1]) for l in L if l[:1]==['layout']);low='-DMVC_TAB_LOW=1' in D_GFX
    got=tuple(hashlib.sha256((O/n).read_bytes()).hexdigest()[:8] for n in('mvt6.o','mvt6_v2.o'));need((lay,low)+got in CODEC_PAIRS,'the sprite decoder does not fit: files in layout %d, low tables %s, mvt6.o %s, mvt6_v2.o %s'%(lay,low,*got));print('decoder',*got,'layout',lay,'low tables',low,'PASS')
decoder_fits()
# ------------------------------------------------------------ 4 link
chunk=lambda n:CODE/'sh2/dispatch.o' if n=='dispatch' else EDITS/EDITED['c%d'%n]/'o.o' if 'c%d'%n in EDITED else CODE/('sh2/c%d/o.o'%n)
def rows(L):
    r=[]
    for x in L:
        if x=='AUDIO':r.append('*mvc_audio.o('+' '.join('.text.'+k for k in AUDIO_CART)+' .rodata .rodata.* .data)')
        elif isinstance(x,tuple):r.append('. = %#x;'%x[1])
        elif isinstance(x,str) and x[0]=='*':r.append(x)
        else:r.append('"%s"(.text .text.* .rodata .rodata.* .data)'%chunk(x).as_posix())
    return '\n        '.join(r)
ld=f'''_ROMB = {CART_BASE:#x};
SECTIONS {{
    .tele {AT['tele']:#x} : {{ *tele.o(.tele.a) *tele.o(.text .text.* .rodata .rodata.* .data .data.*) *tele.o(.bss .bss.* COMMON) LONG(0) . = ALIGN(16); }}
    .cartin {AT['cartin']:#x} : {{ *pad.o(.cartin) *rt.o(.cartin) *rt.o(.cartcode) }}
    /DISCARD/ : {{ *mvc_audio.o(.text.mvc_audio_resume_music) }}
    .cart0 {AT['cart0']:#x} : {{
        {rows(CART0)}
        . = ALIGN(4); *sat_gfx.o(.swap_a) }}
    .cart2 {AT['cart2']:#x} : {{ *sat_gfx.o(.fill_cart)
        {rows(CART2)}
        *sat_gfx.o(.keep_c) . = ALIGN(4); *tele.o(.tele_stub) . = ALIGN(4); *sat_gfx.o(.sm_ra) . = ALIGN(4); *sat_gfx.o(.fill_two) }}
    .homecart {AT['homecart']:#x} : {{ *home.o(.menu_data) }}
    .hometext {AT['hometext']:#x} : {{ {' '.join('*home.o(.text.home_'+k+')' for k in HOME_STUBS)} *home.o(.text.skip) *home.o(.menu_text) . = ALIGN(4); *sat_gfx.o(.sm_rb) }}
    .padrow {AT['padrow']:#x} : {{ *home.o(.padrow) *home.o(.padrow_d) . = ALIGN(4); }}
    .sm_rc {AT['sm_rc']:#x} : {{ *sat_gfx.o(.sm_rc) . = ALIGN(4); }}
    .title_in 0x06012f00 : {{ *home.o(.title_in) . = ALIGN(4); }}
    ASSERT(SIZEOF(.title_in) <= 0xfc, "title code does not fit")
    .muspage {AT['muspage']:#x} : {{ *sat_gfx.o(.muspage) . = ALIGN(4); *sat_gfx.o(.muspage_r) . = ALIGN(4); *mvc_audio.o(.muspage) . = ALIGN(4); *mvc_audio.o(.muspage_r) . = ALIGN(4); *home.o(.muspage) . = ALIGN(4); *home.o(.muspage_r) . = ALIGN(4); }}
    .blk_k {AT['blk_k']:#x} : {{ *sat_gfx.o(.blk_k) . = ALIGN(4); *rt.o(.blk_k) . = ALIGN(4); *mvc_audio.o(.blk_k) . = ALIGN(4); }}
    .eerow_a {AT['eerow_a']:#x} : {{ *sat_gfx.o(.eerow_a) . = ALIGN(4); }}
    .eerow_h {AT['eerow_h']:#x} : {{ *sat_gfx.o(.eerow_h) . = ALIGN(4); *home.o(.eerow_h) . = ALIGN(4); }}
    .sup {AT['sup']:#x} : {{ *sat_gfx.o(.blk_d) *sat_gfx.o(.blk_s) }}
    .homeblk {AT['homeblk']:#x} : {{ *menu.o(.text .text.* .rodata .rodata.* .data .data.*) }}
    .blk {AT['blk']:#x} : {{ *sat_gfx.o(.blk_a) *sat_gfx.o(.blk_b) LONG(0) . = ALIGN(16); }}
    .lw {AT['lw']:#x} : {{ *mvc_audio.o(.text.mvc_audio_fill)
        {rows([*LOW[:-1],*[LOW_ROW]*bool(LOW_ROW),LOW[-1]])}
        *(.boundary) . = ALIGN(4); *sat_gfx.o(.keep_lw .keep_lw.on) . = ALIGN(4); *mvc_audio.o(.text.step_demand .keep_lw.on)
        *(.home_init) *home.o(.text .text.* .rodata .rodata.* .data .data.*) *home.o(.hometail .hometail_r) ___home_code_end = .; . = {LW_SIZE:#x}; {LW_TAIL} }}
    .lwbss ALIGN(16) (NOLOAD) : {{ ___lwbss_s = .; *home.o(.bss .bss.* COMMON) *menu.o(.bss .bss.* COMMON) ___home_data_end = .; . = {HOME_DATA:#x}; *(.lwbss) *mvc_audio.o(.bss) ___lw_end = .; }}
    .hw {AT['hw']:#x} : {{ *ctx.o(.text) rt.o(.text .text.*) *home.o(.padtext) . = {RT_SPLIT:#x}; rt.o(.rodata .rodata.* .data .data.*)
        *_ashiftrt.o(.text .data) *_lshiftrt.o(.text .data)
        *readout.o(.text .rodata .rodata.* .data) *pad.o(.text .rodata) *sat_gfx.o(.text .text.* .rodata .rodata.* .data) *mvc_audio.o(.text.str_release)
        {rows(HIGH)}
        *(.text) *(EXCLUDE_FILE(*bgdmark.o) .text.*) *(.rodata) *(.rodata.*) *(.data) *(.data.*)
        . = ALIGN(4); *bgdmark.o(.text.bgdmark) . = ALIGN(4); *sat_gfx.o(.hwtail) *home.o(.hwtail) . = {HW_SIZE:#x}; }}
    .hwbss ALIGN(16) (NOLOAD) : {{ ___hwbss_s = .; *(.hwbss) *(.bss) *(COMMON) . = ALIGN(4); ___hwbss_e = .; }}
    .hwstk ALIGN(16) (NOLOAD) : {{ *(.hwstk) ___hw_end = .; }}
    /DISCARD/ : {{ *(.eh_frame*) *(.comment) }}
}}
'''
(OUT/'m6.ld').write_text(ld)
objs=[n+'.o' for n in OWN_ORDER]+[chunk(i) for i in sorted(x for x in CART0+CART2+LOW+HIGH if isinstance(x,int))]+[chunk('dispatch')]+[n+'.o' for n in OWN_LAST]
run(GCC,'-m2','-mb','-nostartfiles','-nostdlib','-T',OUT/'m6.ld',*objs,'-lgcc','-o',OUT/'m6.elf','-Wl,-Map='+str(OUT/'m6.map'),'-Wl,-e,_sat_start')

# ------------------------------------------------------------ 5 the four files
def elf(p):          # sections: name -> (address, bytes); symbols; relocations of .text
    b=p.read_bytes();o,=struct.unpack_from('>I',b,32);n,x=struct.unpack_from('>HH',b,48);H=[struct.unpack_from('>10I',b,o+40*i) for i in range(n)];raw=lambda h:b[h[4]:h[4]+h[5]] if h[1]!=8 else b''
    s=lambda t,i:t[i:t.index(b'\0',i)].decode();N=[s(raw(H[x]),h[0]) for h in H];sy=[];st=b''
    for h in H:
        if h[1]==2:st=raw(H[h[6]]);sy=[(s(st,q[0]),)+q[1:] for q in struct.iter_unpack('>IIIBBH',raw(h))]
    rel=[q for h in H if h[1]==4 and N[h[7]]=='.text' for q in struct.iter_unpack('>IIi',raw(h))]
    return {k:(h[3],raw(h)) for k,h in zip(N,H)},sy,rel
sec,symbols,_=elf(OUT/'m6.elf');sy={n:v for n,v,_,info,_,shn in symbols if n and shn}
glob={n:v for n,v,_,info,_,shn in symbols if info>>4 and shn}
for k,v in MUST.items():need(sy[k]==v,'%s is at %#x, must be %#x'%(k,sy[k],v))
for k,(end,s_,floor) in FREE.items():need(end-sy[s_]>=floor,'%s RAM: %d bytes free, floor %d'%(k,end-sy[s_],floor));print(k,'RAM free',end-sy[s_])
files={'LW.BIN':sec['.lw'][1]}
ra,rh=(sec['.'+k][1] if '.'+k in sec else b'' for k in('eerow_a','eerow_h'));need(len(ra)<=EEROW[0] and len(rh)<=EEROW[1],'the code rows behind the settings: %d and %d bytes'%(len(ra),len(rh)));files['EEROW.BIN']=ra.ljust(EEROW[0],b'\0')+rh      # goes into EE.BIN behind its 128 bytes (../text/ee12.py)
rt=bytearray(sec['.hw'][1]);k=sy[RT_CLEAR]-AT['hw'];need(rt[k]==1,RT_CLEAR);rt[k]=0;files['RT.BIN']=bytes(rt)

cart=rom
def put(at,data,room=None,zero=True):
    need(room is None or len(data)<=room,'no room at %#x: %d of %s'%(at,len(data),room));need(not zero or not any(cart[at:at+len(data)]),'place in use %#x'%at);cart[at:at+len(data)]=data
for a,b,v in MARKERS:cart[a:b]=bytes([v])*(b-a)
pool=list(range(*POOL));put(POOL_AT,struct.pack('>%dH'%len(pool),*pool))
def select_art():    # the directory page: header, sizes, and 37 tiles of the character select, packed by half rows
    codes=sorted({int(x.split()[0],16) for x in (LISTS/'select_tiles.txt').read_text().splitlines() if x.strip()});tiles=[struct.unpack('>32I',packed(pens(gfx[c*128:c*128+128]))) for c in codes]
    top=collections.Counter(h[i] for h in tiles for i in range(32) if h[i] and not(i>=2 and h[i]==h[i-2]));words=[v for v,n in top.most_common(64) if n>=3];idx={v:i for i,v in enumerate(words)}
    def pack(h):
        a=b=0;items=b''
        for i,v in enumerate(h):
            bit=1<<(31-i)
            if not v:continue
            if i>=2 and v==h[i-2]:b|=bit
            elif v in idx:a|=bit;items+=struct.pack('>H',4*idx[v])
            else:a|=bit;b|=bit;items+=struct.pack('>I',v)
        return struct.pack('>II',a,b)+items
    n=len(codes);ent=256+4*n;dic=256+8*n;pos=dic+4*len(words);base=CART_BASE+DIR_AT;P=bytearray(4096)
    struct.pack_into('>4s5I',P,0,b'MVAR',1,n,base+256,base+ent,base+dic);struct.pack_into('>3I15H',P,152,len(pool),CART_BASE+POOL_AT,STAGE_PAGES,*OLD_MX_PAGES)
    struct.pack_into('>%dI'%n,P,256,*codes);struct.pack_into('>%dI'%len(words),P,dic,*words)
    for i,h in enumerate(tiles):q=pack(h);struct.pack_into('>I',P,ent+4*i,DIR_AT+pos);P[pos:pos+len(q)]=q;pos+=len(q)+1&~1
    return bytes(P)
put(DIR_AT,select_art())
for k in('cart0','cartin','cart2'):a,b=sec['.'+k];at=a-CART_BASE;need(CODE_ZONE[0]<=at and at+len(b)<=CODE_ZONE[1],k);put(at,b)
for k,at,room in COPIED:
    if '.'+k in sec:put(at,sec['.'+k][1],room)
for k,at,room in SUMMED:
    a,b=sec['.'+k];need(a==CART_BASE+at,k);b=b.ljust(room,b'\0');need(len(b)==room,k);v=SUM_START
    for q in struct.unpack('>%dI'%(room//4),b):v=((v<<1|v>>31)+q)&0xffffffff
    put(at,b+struct.pack('>I',v))
if MUS_PAGE:         # the pool's last page: code, zeros, and a sum in the last word that the game checks before it enters the page
    b=sec['.muspage'][1];at,n=PAGE;need(len(b)<=n-4,'the music page: %d bytes'%len(b));b=b.ljust(n-4,b'\0');v=SUM_START
    for q in struct.unpack('>%dI'%(n//4-1),b):v=((v<<1|v>>31)+q)&0xffffffff
    cart[at:at+n]=bytes(n);put(at,b+struct.pack('>I',v))
files['CART.BIN']=bytes(cart)

def table(b,drop):   # a group's jump tables (opcode view) without the range that OPX.BIN has
    R=[struct.unpack_from('>II',b,4+12*i) for i in range(struct.unpack_from('>I',b)[0])];K=[(a,n) for a,n in R if (a,a+n)!=drop];need(len(K)==len(R)-1,'range to drop');h=struct.pack('>I',len(K));body=b'';o=4+12*len(K)
    for a,n in K:body+=bytes((o+len(body)^a)&1);h+=struct.pack('>III',a,n,o+len(body));body+=ops[a:a+n]
    return h+body
MAIN=(OUT.parent/'d/OPX.BIN').read_bytes()      # made before this step (data11.py): the runtime asks it first
sys.path.insert(0,str(OUT.parent));import opxgate
PROGRAM=opxgate.Program(CODE,ops)
head=bytearray(b'OVLE'+struct.pack('>I',len(groups))+bytes(4088));body=b''
def group(i):        # link one group at OVL_LINK: imports from the program, own addresses noted for moving it to another slot
    s_,S_,rel=elf(CODE/f'ovl/g/c{i}/g.o');t=bytearray(s_['.text'][1]);n=len(t);need(not n&3,i);own=[]
    for p,info,add in rel:
        name,val,_,_,_,shn=S_[info>>8];need(info&255==1 and not add and not p&3,(i,p));v,=struct.unpack_from('>I',t,p)
        if shn:v+=OVL_LINK+val;own.append(p)
        else:v+=glob[name]
        struct.pack_into('>I',t,p,v&0xffffffff)
    t+=struct.pack('>%dH'%len(own),*sorted(own));t+=bytes(-len(t)%4);at=len(t);x=(CODE/f'ovl/g/c{i}/opx.bin').read_bytes()
    if i in OVL_DROP:x=table(x,OVL_DROP[i])
    if x:x=opxgate.complete(PROGRAM,x,MAIN)[0]      # no range ends inside an entry that the program can read
    return bytes(t+x+bytes(-len(x)%4)+struct.pack('>HHI',n,len(own),at if x else 0))
with cf.ThreadPoolExecutor(4) as ex:
    for i,b in enumerate(ex.map(group,range(len(groups)))):struct.pack_into('>II',head,8+8*i,2+len(body)//2048,len(b));body+=b+bytes(-len(b)%2048)
files['OVL.BIN']=bytes(head+body)
for k,b in files.items():(OUT/k).write_bytes(b);print(k,len(b),hashlib.sha256(b).hexdigest()[:16])

# ------------------------------------------------------------ 6 compare
if '--compare' in sys.argv:
    R=Path(sys.argv[sys.argv.index('--compare')+1]);bad=0
    for k,b in files.items():
        r=(R/k).read_bytes()
        if b==r:print(k,'EQUAL')
        else:d=[i for i in range(min(len(b),len(r))) if b[i]!=r[i]];bad+=1;print(k,'DIFFERENT:',len(d),'bytes, sizes',len(b),len(r),'first at',[hex(i) for i in d[:6]])
    print('FAIL' if bad else 'PASS');sys.exit(bool(bad))
