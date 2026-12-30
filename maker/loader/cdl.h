/* cdl: our own disc reader for the loader, in place of Sega's GFS and CDC libraries. One file at a time, polled, no interrupt used.
   The seven calls the game knows (table at 0x06013fc0) and cdl_init for the start. Every CD block command used is listed with its public source in COMMANDS.txt. */
#ifndef CDL_H
#define CDL_H
long cdl_init(void *sector);              /* CD block to a known state, root directory read through this 2048 byte buffer; 0 or negative */
long cdl_open(const char *name);          /* bytes of the file; -2 no such file, -3 a file is open already (it stays open) */
long cdl_read(void *dest, long sectors);  /* waits; bytes read (cut at the end of the file), negative on error */
void cdl_close(void);                     /* always frees the file, also in the middle of a read */
long cdl_seek(long sector);               /* the new sector, negative if outside the file or while a read is on its way */
long cdl_nwbegin(void *dest, long sectors);/* starts a read and returns; 0 or negative */
long cdl_nwpoll(void);                    /* one step: 1 all there, 0 still on its way, negative on error (again until nwstop, seek or close) */
void cdl_nwstop(void);                    /* ends the read; after it the drive has stopped */
unsigned short cdl_beats(void);           /* beats of the drive counted so far */
extern unsigned short cdl_ahead;          /* sectors the drive may read on beyond a request (0 as M6; the start's large files use more) */
extern void (*cdl_tick)(void);            /* called while cdl_read waits (boot display), or 0 */
enum { CDL_NOFILE = -2, CDL_INUSE = -3, CDL_NOTOPEN = -1, CDL_BUSY = -4, CDL_READERR = -5, CDL_DRIVE = -6, CDL_DEAD = -7, CDL_FORMAT = -8, CDL_ADDRESS = -9, CDL_COUNT = -10 };   /* -9, -10: the block says another sector address or another number of words than asked for */
#endif
