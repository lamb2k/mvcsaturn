OUTPUT_FORMAT("elf32-sh")
ENTRY(_start)
SECTIONS {
  .text 0x06004000 : { *(.text.start) *(.text) *(.text.*) *("SEGA_P") *(SLPROG) *(.strings) *(.rodata*) *(.data*) }
  .bss ALIGN(16) (NOLOAD) : { ___bss_start = .; *(.bss) *(COMMON) ___bss_end = .; }
  /DISCARD/ : { *(.eh_frame*) *(.comment) }
}
