/* SPDX-License-Identifier: MIT; exercise the thumbnail reader with a truncated FLI. */
#include <stdint.h>
#include <stdio.h>
#include "fli.h"

static unsigned calls;
static int counted_frame(struct gp_fli *f, uint8_t *px, uint8_t *pal) {
  calls++;
  return gp_fli_frame(f, px, pal);
}
#define gp_fli_frame counted_frame
#include "thumb.c"
#undef gp_fli_frame

uint8_t gp_file_buf[1024 * 1024];
int gp_open(gp_read_fn read, void *user, const char *name) {(void)read; (void)user; (void)name; return -1;}
const char *gp_graphic(int slot, int level) {(void)slot; (void)level; return "";}
int gp_gif_draw(const uint8_t *d, uint32_t n, int32_t x, int32_t y, uint8_t *pal, uint8_t *px) {
  (void)d; (void)n; (void)x; (void)y; (void)pal; (void)px; return -1;
}
int main(void) {
  /* 1000 claimed frames, one 2-pixel COPY frame, then end of file. */
  static const uint8_t record[] = {24,0,0,0, 0xfa,0xf1, 1,0, 0,0,0,0,0,0,0,0,
                                   8,0,0,0, 16,0, 7,9};
  static uint8_t px[64000], pal[768];
  gp_file_buf[4] = 0x11; gp_file_buf[5] = 0xaf;
  gp_file_buf[6] = 0xe8; gp_file_buf[7] = 3;
  gp_file_buf[8] = 2; gp_file_buf[10] = 1;
  for (unsigned i = 0; i < sizeof record; i++) gp_file_buf[128 + i] = record[i];
  /* A second record in the backing buffer is outside the declared file. */
  for (unsigned i = 0; i < sizeof record; i++) gp_file_buf[152 + i] = record[i];
  gp_file_buf[174] = 42;
  int result = fli_pic(152, px, pal);
  if (result || calls != 2 || px[0] != 7 || px[1] != 9) {
    fprintf(stderr, "result=%d calls=%u pixels=%u,%u\n", result, calls, px[0], px[1]);
    return 1;
  }
  return 0;
}
