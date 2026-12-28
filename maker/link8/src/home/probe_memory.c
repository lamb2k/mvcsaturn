/* Freestanding link probe only. GCC emits these for aggregate operations.
 * Private to the HOME link, with no hardware, heap or libc dependency. */
#include <stddef.h>

void *memcpy(void *restrict dest, const void *restrict src, size_t n)
{
    unsigned char *d = dest;
    const unsigned char *s = src;
    while (n--) *d++ = *s++;
    return dest;
}

void *memset(void *dest, int value, size_t n)
{
    unsigned char *d = dest;
    while (n--) *d++ = (unsigned char)value;
    return dest;
}
