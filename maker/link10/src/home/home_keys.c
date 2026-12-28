/* HOME-04 button maps, for the session. One map per port, applied only to what the fight reads: every menu reads the
 * physical pad. Each of the six attacks sits on exactly one button: what would take an attack away swaps two buttons instead. */
#include "home_pause.h"
typedef uint8_t k8;
enum { K_NONE, K_LP, K_MP, K_HP, K_LK, K_MK, K_HK, K_TAG, K_PARTNER, K_TWO, K_THREE, K_COUNT };
static const uint16_t key_bit[8] = {0x400, 0x100, 0x200, 0x008, 0x040, 0x020, 0x010, 0x080};    /* A B C L X Y Z R */
static const uint16_t key_out[K_COUNT] = {0, 0x040, 0x020, 0x010, 0x400, 0x100, 0x200, 0x210, 0x120, 0x060, 0x070};
static const k8 key_default[8] = {K_LK, K_MK, K_HK, K_NONE, K_LP, K_MP, K_HP, K_NONE};
static k8 key_map[2][8] = {{K_LK, K_MK, K_HK, K_NONE, K_LP, K_MP, K_HP, K_NONE}, {K_LK, K_MK, K_HK, K_NONE, K_LP, K_MP, K_HP, K_NONE}};
static k8 key_row;
uint32_t keys_pads(uint32_t raw)            /* both pads, active low */
{
    uint32_t in = ~raw, out = in & 0xf800f800u;
    for (unsigned p = 0; p < 2u; p++) {
        const unsigned w = in >> 16u*p & 0x7f8u;
        unsigned v = 0;
        if (w) for (unsigned i = 0; i < 8u; i++) if (w & key_bit[i]) v |= key_map[p][i] ? key_out[key_map[p][i]] : key_bit[i];
        out |= (uint32_t)v << 16u*p;
    }
    return ~out;
}
void keys_prompts(MVC_pause_bindings *b)    /* what the move lists print */
{
    static const k8 name[8] = {1, 2, 3, 7, 4, 5, 6, 8};
    for (unsigned p = 0; p < 2u; p++, b++) {
        b->tag = b->partner = 0;
        for (unsigned i = 0; i < 8u; i++) {
            const unsigned a = key_map[p][i];
            if (a - 1u < 6u) b->attack[a - 1u] = name[i];
            else if (a == K_TAG) b->tag = name[i];
            else if (a == K_PARTNER) b->partner = name[i];
        }
    }
}
int keys_edit(unsigned owner, unsigned edge)
{
    static k8 from[8], whose = 2;           /* the map when the cursor came to this button: values passed on the way leave no trace */
    k8 *m = key_map[owner & 1u];
    unsigned i, a, old, j = 8;
    if (whose != owner) { for (i = 0; i < 8u; i++) from[i] = m[i]; whose = (k8)owner; }
    if (edge & (MVC_PAUSE_MENU_RIGHT | MVC_PAUSE_MENU_LEFT)) {
        a = (m[key_row] + (edge & MVC_PAUSE_MENU_RIGHT ? 1u : K_COUNT - 1u)) % K_COUNT;
        old = from[key_row];
        for (i = 0; i < 8u; i++) {
            m[i] = from[i];
            if (i == key_row || a == old) continue;
            if (a && from[i] == a) j = i;                                                   /* the two buttons change places */
            else if (j == 8u && a - 1u >= 6u && old - 1u < 6u && from[i] - 1u >= 6u) j = i;  /* an attack must stay somewhere */
        }
        if (j < 8u) m[j] = (k8)old;
        m[key_row] = (k8)a;
        return 1;
    }
    if (edge & MVC_PAUSE_MENU_UP) key_row = (key_row - 1u) & 7u;
    else if (edge & MVC_PAUSE_MENU_DOWN) key_row = (key_row + 1u) & 7u;
    else if (edge & MVC_PAUSE_MENU_ACCEPT) { for (i = 0; i < 8u; i++) m[i] = key_default[i]; }
    else return 0;
    whose = 2;
    return 1;
}
void keys_text(char *t, unsigned owner)
{
    static const char button[9] = "ABCLXYZR", act[K_COUNT][8] = {"-", "LP", "MP", "HP", "LK", "MK", "HK", "TAG", "PARTNER", "2 PUNCH", "3 PUNCH"};
    static const char head[] = "CONTROLS P1", foot[] = "</>SET A DEFAULT B BACK";
    unsigned i, r;
    for (i = 0; i < sizeof head; i++) t[i] = head[i];
    t[10] += owner;
    for (r = 0; r < 4u; r++) {
        char *d = t + 25u*(r + 1u);
        for (i = 0; i < 22u; i++) d[i] = ' ';
        d[22] = 0;
        for (i = r; i < 8u; i += 4u, d += 12) {
            const char *s = act[key_map[owner & 1u][i]];
            if (key_row == i) d[0] = '>';
            d[1] = button[i];
            for (unsigned k = 0; s[k]; k++) d[3u + k] = s[k];
        }
    }
    for (i = 0; i < sizeof foot; i++) t[125u + i] = foot[i];
}
