/* SPDX-License-Identifier: MIT
 * Production-bound Quit policy fixture. test_quit_bounded.py extracts only the
 * cache transport tail and the two exact main.c Quit blocks. Syscalls below are
 * deterministic storage boundaries, NOT the kernel or the save transport.
 * No scanner, save/high-score body, framebuffer or device code is compiled. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sandbox/abi.h>
#include "scan_cache.h"
#include "menu.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
static uint32_t abi_minor;
static uint8_t cache_new[GC_CAPACITY];
static unsigned opens, writes, closes, submits, polls, beats, quit_logs, deferred_logs;
static int submit_error, open_error, write_error, short_write, sync_error, rename_error, status_error, writer;
static uint64_t job_state;
static uint8_t staged[GC_CAPACITY], submitted[GC_CAPACITY], published[GC_CAPACITY];
static uint32_t staged_n, submitted_n, published_n;
static unsigned length(const char *s) { return (unsigned)strlen(s); }
static char *put(char *p,const char *s) { while (*s) *p++=*s++; *p=0; return p; }
static char *num(char *p,uint32_t n) { int k=sprintf(p,"%u",n); CHECK(k>0); return p+k; }
static void heartbeat(void) { beats++; }
static void say(const char *s) {
 if (!strcmp(s,"GMOS quit")) quit_logs++;
 if (strstr(s,"quit deferred")) deferred_logs++;
}
static int32_t sbx_clock_ns(uint64_t *t) { *t=123000000; return 0; }
static int32_t sbx_open(const char *p,uint32_t n,uint32_t flags,uint64_t *fd) {
 CHECK(n==length(p)); CHECK(!strcmp(p,"/sd/OS/CACHE/GAMES.TMP"));
 CHECK(flags==(SBX_O_WRONLY|SBX_O_CREAT|SBX_O_TRUNC));
 CHECK(!writer && job_state!=SBX_COMMIT_PENDING); opens++;
 if(open_error) return -30;
 writer=1; staged_n=0; *fd=7; return 0;
}
static int32_t sbx_write(uint64_t fd,const void *b,uint32_t n,uint64_t *got) {
 CHECK(fd==7 && writer); CHECK(n<=sizeof staged-staged_n); writes++;
 if(write_error) return -5;
 if(short_write) n--;
 memcpy(staged+staged_n,b,n); staged_n+=n; *got=n; return 0;
}
static int32_t sbx_close(uint64_t fd) { CHECK(fd==7 && writer); closes++; writer=0; return 0; }
static int32_t sbx_cache_submit(uint64_t fd,const char *p,uint32_t n) {
 CHECK(fd==7 && writer); CHECK(n==length(p)); CHECK(!strcmp(p,"/sd/OS/CACHE/GAMES.IDX"));
 submits++; if(submit_error) return -5;
 memcpy(submitted,staged,staged_n); submitted_n=staged_n;
 writer=0; job_state=SBX_COMMIT_PENDING; return 0;
}
static int32_t sbx_cache_status(sbx_cache_status_rec *s) {
 polls++; if(status_error) return -5;
 s->state=job_state; s->error=job_state==SBX_COMMIT_ERROR?-5:0; return 0;
}
static int32_t sbx_fsync(uint64_t fd) { CHECK(fd==7 && writer); return sync_error?-5:0; }
static int32_t sbx_rename(const char *a,uint32_t an,const char *b,uint32_t bn) {
 CHECK(an==length(a) && bn==length(b)); CHECK(!writer);
 if(rename_error) return -5;
 memcpy(published,staged,staged_n); published_n=staged_n; return 0;
}
#include "quit_production.inc"
static int quitting;
static void request_quit(void) {
 int a=GM_QUIT;
 do {
#include "quit_request.inc"
 } while (0);
 CHECK(quitting);
}
/* Executes the exact production decision inside one foreground pass. A WAIT
 * continues out of this one-iteration frame; MENU means quitting was cancelled.
 * storage_frame/save queues are deliberately NOT modelled or imported. */
static int frame(void) {
 for(unsigned i=0;i<1;i++) {
  heartbeat();
#include "quit_decision.inc"
  return 2;
 }
 return 1;
}
static void setup(void) {
 abi_minor=11; cache_pending=5000; cache_revision=1;
 for(unsigned i=0;i<cache_pending;i++) cache_new[i]=(uint8_t)(i*17u);
 memcpy(published,"OLD",3); published_n=3;
}
static void complete(int error) {
 CHECK(job_state==SBX_COMMIT_PENDING);
 if(!error) { memcpy(published,submitted,submitted_n); published_n=submitted_n; }
 job_state=error?SBX_COMMIT_ERROR:SBX_COMMIT_DONE;
}
static unsigned iterations;
/* Hold each real accepted job across three separate foreground frames. Each
 * frame gets at most one status read and one Quit call, never a busy-poll loop. */
static void drain(int async_error) {
 int result=1; unsigned waits=0;
 for(unsigned i=0;i<12 && result==1;i++) {
  unsigned before=polls, submits_before=submits, beats_before=beats;
  if(cache_inflight && waits++==3) { complete(async_error); waits=0; }
  cache_poll(); result=frame(); iterations++;
  CHECK(polls-before<=1 && submits-submits_before<=1);
  CHECK(beats>beats_before); CHECK(result!=2); CHECK(quitting);
 }
 CHECK(result==0); CHECK(!writer && !cache_inflight); CHECK(deferred_logs==0);
}
static void old_preserved(void) { CHECK(published_n==3 && !memcmp(published,"OLD",3)); }
static void new_published(void) { CHECK(published_n==5000 && !memcmp(published,cache_new,5000)); }
int main(int argc,char **argv) {
 CHECK(argc==3); const char *test=argv[1]; setup();
 if(!strcmp(test,"persistent-submit")) {
  submit_error=1; request_quit(); drain(0);
  CHECK(submits==1 && iterations==1 && cache_pending==5000 && cache_failed); old_preserved();
 } else if(!strcmp(test,"async-error")) {
  request_quit(); drain(1);
  CHECK(submits==1 && iterations==5 && cache_pending==5000 && cache_failed); old_preserved();
 } else if(!strcmp(test,"open-error") || !strcmp(test,"write-error") || !strcmp(test,"short-write")) {
  open_error=!strcmp(test,"open-error"); write_error=!strcmp(test,"write-error"); short_write=!strcmp(test,"short-write");
  request_quit(); drain(0); CHECK(iterations==1 && opens==1 && submits==0 && cache_pending==5000);
  CHECK(closes==(open_error?0u:1u)); old_preserved();
 } else if(!strcmp(test,"success")) {
  request_quit(); drain(0); CHECK(submits==1 && iterations==5 && !cache_pending); new_published();
 } else if(!strcmp(test,"preexisting-success") || !strcmp(test,"preexisting-error") || !strcmp(test,"preexisting-error-retry-success")) {
  cache_flush(); CHECK(submits==1 && cache_inflight); request_quit();
  unsigned before=opens;
  for(unsigned i=0;i<3;i++) { cache_poll(); CHECK(frame()==1); iterations++; }
  CHECK(opens==before && submits==1); /* never restage over inflight work */
  int error=strcmp(test,"preexisting-success")!=0;
  complete(error); cache_poll();
  if(!strcmp(test,"preexisting-error")) { submit_error=1; drain(0); CHECK(submits==2 && iterations==4); old_preserved(); }
  else { drain(0); CHECK(submits==(error?2u:1u)); CHECK(!cache_pending); new_published(); }
 } else if(!strcmp(test,"preexisting-error-retry-error")) {
  cache_flush(); request_quit(); complete(1); cache_poll(); drain(1);
  CHECK(submits==2 && iterations==5 && cache_pending==5000); old_preserved();
 } else if(!strcmp(test,"stale-error")) {
  cache_failed=1; submit_error=1; request_quit(); CHECK(!cache_failed);
  drain(0); CHECK(submits==1 && iterations==1); old_preserved();
 } else if(!strcmp(test,"repeated-quit")) {
  submit_error=1; request_quit(); drain(0); CHECK(submits==1);
  request_quit(); drain(0); CHECK(submits==2 && quit_logs==2);
  submit_error=0; request_quit(); drain(0); CHECK(submits==3 && quit_logs==3); new_published();
 } else if(!strcmp(test,"repeated-quit-inflight")) {
  submit_error=1; request_quit(); drain(0); CHECK(submits==1);
  /* An idle job can start between two independently requested Quits. Its
   * later ERROR must not inherit the previous Quit's exhausted attempt. */
  submit_error=0; cache_flush(); CHECK(submits==2 && cache_inflight);
  request_quit(); complete(1); cache_poll(); submit_error=1; drain(0);
  CHECK(submits==3 && quit_logs==2 && cache_pending==5000); old_preserved();
 } else if(!strcmp(test,"legacy-open") || !strcmp(test,"legacy-write") || !strcmp(test,"legacy-sync") || !strcmp(test,"legacy-rename") || !strcmp(test,"legacy-success")) {
  abi_minor=10; open_error=!strcmp(test,"legacy-open"); write_error=!strcmp(test,"legacy-write");
  sync_error=!strcmp(test,"legacy-sync"); rename_error=!strcmp(test,"legacy-rename");
  request_quit(); drain(0); CHECK(iterations==1 && submits==0 && polls==0);
  if(!strcmp(test,"legacy-success")) { CHECK(!cache_pending); new_published(); }
  else { CHECK(cache_pending==5000 && cache_failed); old_preserved(); }
 } else if(!strcmp(test,"clean")) {
  cache_pending=0; request_quit(); drain(0); CHECK(opens==0 && submits==0 && iterations==1); old_preserved();
 } else if(!strcmp(test,"revision-success")) {
  cache_flush(); cache_revision++; request_quit(); complete(0); cache_poll();
  CHECK(cache_pending==5000); drain(0); CHECK(submits==2 && !cache_pending); new_published();
 } else if(!strcmp(test,"status-error")) {
  request_quit(); CHECK(frame()==1); iterations++;
  /* Model a terminal completed job whose status syscall returns an error. */
  complete(1); status_error=1; drain(0);
  CHECK(submits==1 && iterations==2 && cache_pending==5000); old_preserved();
 } else { fprintf(stderr,"unknown case %s\n",test); return 2; }
 CHECK(quit_logs>=1 && beats>=iterations);
 FILE *f=fopen(argv[2],"wb"); CHECK(f); CHECK(fwrite(published,1,published_n,f)==published_n); CHECK(!fclose(f));
 printf("{\"case\":\"%s\",\"frames\":%u,\"opens\":%u,\"submits\":%u,\"polls\":%u,\"heartbeats\":%u,\"quit_logs\":%u,\"published_bytes\":%u}\n",test,iterations,opens,submits,polls,beats,quit_logs,published_n);
 return 0;
}
