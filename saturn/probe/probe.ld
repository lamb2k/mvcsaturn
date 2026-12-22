/* Link script of the timing probe. One flat image at 0x06004000 in high work RAM; results block at a fixed address. */
SECTIONS {
    .text 0x06004000 : { *(.text.start) *(.text) *(.text.*) *(.kern) *(.rodata*) *(.data*) }
    .bss ALIGN(16) (NOLOAD) : { __bstart = .; *(.bss) *(COMMON) __bend = .; }
    .results 0x060F0000 (NOLOAD) : { *(.results) }
    /DISCARD/ : { *(.eh_frame*) *(.comment) }
}
