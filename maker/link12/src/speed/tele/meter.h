/* Master samples the fight at vblank. Totals settle at pause or when the fight ends.
   The previous segment stays intact until the next fight. */
typedef struct {
    u32 fields,updates,pictures,disc,draw,worst,hitches;
    u32 last_shown, gap, base_fields,base_disc,base_draw,base_pic;
    u16 base_upd;
    u8 running,active;
} Meter;
static inline void pace(Meter *m,u32 n,u32 shown)
{
    u32 gap=m->gap+n;
    if(shown!=m->last_shown){
        if(gap>m->worst)m->worst=gap;
        if(gap>=3)m->hitches++;
        m->last_shown=shown;
        gap=0;
    }
    m->gap=gap;
}
static FN void edge(Meter *m,u32 fields,u32 disc,u32 draw,u32 shown,u16 upd)
{
    if(m->active){
        m->fields+=fields-m->base_fields;
        m->disc+=disc-m->base_disc;
        m->draw+=draw-m->base_draw;
        m->pictures+=shown-m->base_pic;
        m->updates+=(u16)(upd-m->base_upd);
        m->active=0;
    }else{
        m->base_fields=fields;
        m->base_disc=disc;
        m->base_draw=draw;
        m->base_pic=m->last_shown=shown;
        m->base_upd=upd;
        m->gap=0;
        m->active=1;
    }
}
#ifndef METER_HOST
extern volatile u32 meter_v1[],meter_sample[],home_freeze,sat_ld_hold_on;
extern volatile u16 mvc_upd;
Meter meter;
extern volatile u32 match_raw,match_open;
static u32 stage_id;
static inline void measure(u32 n)
{
    /* Versus re-enters 8/4 while the rematch menu owns both pads. */
    u32 ended=R32((u32)RAMB+0x4104)!=0x00080004u || sat_ld_hold_on || match_open;
    if(ended && !meter.active){meter.running=0;return;}
    u32 frozen=home_freeze;
    if(!meter.active && frozen)return;
    u32 shown=UNC(meter_v1[6]);
    if(meter.active){
        pace(&meter,n,shown);
        if(!frozen && !ended)return;
    }else if(!meter.running){
        meter=(Meter){.running=1};
        stage_id=RAMU[0x4113];
    }
    edge(&meter,tele.fields,tele.w_kind[0]+tele.w_kind[1],UNC(meter_v1[9]),shown,mvc_upd);
    if(ended)meter.running=0;
}
#endif
/* udiv is only used while parked. Room for at most five digits, '+' means saturation. */
static FN char *num(char *p,u32 x)
{
    if(x>99999){*p++='+';x=99999;}
    char digits[5]; u32 n=0;
    do {digits[n++]='0'+x%10;x/=10;} while(x);
    do {*p++=digits[--n];} while(n);
    return p;
}
static FN void line(char *p,const char *format,u32 a,u32 b)
{
    while(*format){
        char c=*format++;
        if(c=='#'){p=num(p,a);a=b;}
        else *p++=c;
    }
    *p=0;
}
static FN void report(char out[6][25],volatile Meter *s,u32 hz,u32 stage)
{
    u32 f=s->fields;
#ifdef MVC_M17
    line(out[0],"M17 S#  # HZ",stage,hz);
#else
    line(out[0],"M16 S#  # HZ",stage,hz);
#endif
    line(out[1],"FPS #  UPS #", (s->pictures*hz+f/2)/f,(s->updates*hz+f/2)/f);
    line(out[2],"FIELDS # PIC #",f,s->pictures);
    line(out[3],"REPEAT # MAX #",f-s->pictures,s->worst);
    line(out[4],"DISC # DRAW #",s->disc,s->draw);
    line(out[5],"HITCH #  B RESUME",s->hitches,0);
}
#ifndef METER_HOST
extern volatile u8 *menu_text(volatile u8 *,u32,volatile u8 *,u32,u32 *,const char *,u32);
/* Slave only. The existing menu renderer consumes the rows synchronously. */
volatile u8 *meter_menu(volatile u8 *v,u32 base,volatile u8 *end,u32 count,u32 *memo,const char *rows,u32 down)
{
    char out[6][25];
    volatile Meter *s=&UNC(meter);
    /* Hold P1 Z alone on the rematch screen. Release restores voting.
       During play require the first item of the P1 pause menu. */
    u32 show=down ? (u16)UNC(match_raw)==0xffefu :
        rows[0]=='P' && rows[1]=='A' && rows[2]=='U' && rows[8]=='1' &&
        rows[10]=='1' && rows[11]=='/' && UNC(home_freeze) && !(UNC(meter_sample[0])&16);
    if(show && !s->active && s->fields && (down || s->running)){
        report(out,s,(V2R(4)&1)?50:60,UNC(stage_id));
        if(down)line(out[5],"HITCH #  RELEASE Z",s->hitches,0);
        rows=out[0];
    }
    return menu_text(v,base,end,count,memo,rows,down);
}
#endif
