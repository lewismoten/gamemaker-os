/* SPDX-License-Identifier: MIT; Copyright (c) 2026 Lewis Moten. Claude Sonnet 5.5.
 * savefile.h's ops over the kernel's calls. Board build only; the logic is in
 * savefile.c; this transport is also exercised with a host fake kernel. */
#include "savefile.h"
#include <sandbox/syscall.h>
#include <string.h>
/* Three snapshots cover SAVNAMES + GAME + a high score. Queue exhaustion is
 * reported to the caller. Never borrow the session's reusable wire buffer. */
static int asynchronous, staging = -1;
static struct {uint8_t data[SAVE_GAME_MAX_BYTES];char tmp[40],dst[40];uint32_t n,at;int sealed;} jobs[3];
static unsigned head, tail, count;
static uint64_t writer, retry_at;
static int writing, pending;
void save_sbx_config(uint32_t major,uint32_t minor) {asynchronous=major==1&&minor>=11;}
int save_sbx_busy(void) {return count!=0;}
int save_sbx_frame(uint64_t now) {
 if(!count||now<retry_at)return 0;
 unsigned j=head;int e=0;
 if(pending){
  sbx_cache_status_rec r;e=sbx_cache_status(&r);
  if(!e&&r.state==SBX_COMMIT_PENDING)return 0;
  pending=0;
  if(!e&&r.state==SBX_COMMIT_DONE){head=(head+1)%3;count--;return 0;}
  if(!e)e=r.error?(int)r.error:-SBX_EIO;
 } else {
  if(!writing){e=sbx_open(jobs[j].tmp,(uint32_t)strlen(jobs[j].tmp),SBX_O_WRONLY|SBX_O_CREAT|SBX_O_TRUNC,&writer);
   if(!e){writing=1;jobs[j].at=0;}}
  if(!e&&jobs[j].at<jobs[j].n){
   uint32_t n=jobs[j].n-jobs[j].at;if(n>4096)n=4096;uint64_t got=0;
   e=sbx_write(writer,jobs[j].data+jobs[j].at,n,&got);
   if(!e&&got!=n)e=-SBX_EIO;
   if(!e){jobs[j].at+=n;return 0;}
  }
  if(!e){e=sbx_cache_submit(writer,jobs[j].dst,(uint32_t)strlen(jobs[j].dst));
   if(!e){writing=0;pending=1;return 0;}}
 }
 if(writing){sbx_close(writer);writing=0;}
 retry_at=now+(e==-SBX_EBUSY?16666667ull:60000000000ull);
 return e;
}
static uint32_t plen(const char *s) {uint32_t n = 0; while (s[n]) n++; return n;}
static int s_open_write(void *c, const char *p, uint64_t *fd) {(void)c;
 if(asynchronous){if(count==3||staging>=0)return -SBX_EBUSY;staging=(int)tail;
  jobs[tail].n=0;jobs[tail].sealed=0;memcpy(jobs[tail].tmp,p,plen(p)+1);*fd=tail;return 0;}
 return sbx_open(p, plen(p), SBX_O_WRONLY | SBX_O_CREAT | SBX_O_TRUNC, fd);}
static int s_write(void *c, uint64_t fd, const void *p, uint32_t n, uint32_t *done) {(void)c;
 if(asynchronous){if(staging<0||fd!=(uint64_t)staging)return -SBX_EBADF;
  if(n>sizeof jobs[fd].data-jobs[fd].n)return -SBX_ENOSPC;
  memcpy(jobs[fd].data+jobs[fd].n,p,n);jobs[fd].n+=n;*done=n;return 0;}
 uint64_t d = 0; int e = sbx_write(fd, p, n, &d); *done = (uint32_t)d; return e;}
static int s_sync(void *c, uint64_t fd) {(void)c; if(asynchronous){jobs[fd].sealed=1;return 0;}return sbx_fsync(fd);}
static int s_close(void *c, uint64_t fd) {(void)c; if(asynchronous&&staging>=0&&fd==(uint64_t)staging){if(!jobs[fd].sealed)staging=-1;return 0;}return sbx_close(fd);}
static int s_rename(void *c, const char *a, const char *b) {(void)c;
 if(asynchronous){if(staging<0||strcmp(a,jobs[staging].tmp))return -SBX_EINVAL;
  memcpy(jobs[staging].dst,b,plen(b)+1);staging=-1;tail=(tail+1)%3;count++;return 0;}
 return sbx_rename(a, plen(a), b, plen(b));}
static int s_open_read(void *c, const char *p, uint64_t *fd) {(void)c; return sbx_open(p, plen(p), SBX_O_RDONLY, fd);}
static int s_read(void *c, uint64_t fd, void *p, uint32_t n, uint32_t *got) {(void)c; uint64_t d = 0; int e = sbx_read(fd, p, n, &d); *got = (uint32_t)d; return e;}
const struct save_ops save_sbx_ops = {0, s_open_write, s_write, s_sync, s_close, s_rename, s_open_read, s_read};
