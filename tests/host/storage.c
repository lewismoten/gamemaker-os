/* Production board save transport against a cooperative fake kernel. */
#include <assert.h>
#include <string.h>
#include <sandbox/syscall.h>
#include "savefile.h"
static uint8_t ram[SAVE_GAME_MAX_BYTES], snapshot[SAVE_GAME_MAX_BYTES];
static uint32_t bytes, published_bytes;
static int opened, syncs, renames, submits, polls, fail_submit;
static uint64_t state;
static char destination[40];
int32_t sbx_open(const char *p,uint32_t n,uint32_t flags,uint64_t *fd) {
 (void)p;(void)n;if(state==SBX_COMMIT_PENDING||opened)return -SBX_EBUSY;
 if(!flags)return -SBX_ENOENT;
 opened=1;bytes=0;*fd=100;return 0;
}
int32_t sbx_write(uint64_t fd,const void *p,uint32_t n,uint64_t *done) {
 assert(fd==100&&opened&&bytes+n<=sizeof ram);memcpy(ram+bytes,p,n);bytes+=n;*done=n;return 0;
}
int32_t sbx_read(uint64_t fd,void *p,uint32_t n,uint64_t *got) {(void)fd;(void)p;(void)n;(void)got;return state==SBX_COMMIT_PENDING?-SBX_EBUSY:-SBX_ENOENT;}
int32_t sbx_close(uint64_t fd) {assert(fd==100&&opened);opened=0;return 0;}
int32_t sbx_fsync(uint64_t fd) {assert(fd==100&&opened);syncs++;return 0;}
int32_t sbx_rename(const char *a,uint32_t an,const char *b,uint32_t bn) {(void)a;(void)an;(void)b;(void)bn;assert(!opened);renames++;return 0;}
int32_t sbx_cache_submit(uint64_t fd,const char *p,uint32_t n) {
 assert(fd==100&&opened&&state!=SBX_COMMIT_PENDING);
 if(fail_submit){fail_submit=0;return -SBX_EIO;}
 assert(n<sizeof destination);memcpy(destination,p,n);destination[n]=0;
 memcpy(snapshot,ram,bytes);published_bytes=bytes;submits++;opened=0;state=SBX_COMMIT_PENDING;return 0;
}
int32_t sbx_cache_status(sbx_cache_status_rec *r) {polls++;r->state=state;r->error=state==SBX_COMMIT_ERROR?-SBX_EIO:0;return 0;}
int main(int argc,char **argv) {
 (void)argc;int minor=argv[1][0]=='1'?11:10;save_sbx_config(1,(uint32_t)minor);
 static uint8_t data[SAVE_GAME_MAX_BYTES];memset(data,0x45,sizeof data);
 assert(!save_put(&save_sbx_ops,"DICE","GAME0.SAV",data,sizeof data));
 if(minor==10){assert(syncs==1&&renames==1&&!submits&&!save_sbx_busy());return 0;}
 assert(!submits&&save_sbx_busy());
 data[0]=0x77; /* the caller reuses its wire buffer immediately */
 assert(!save_put(&save_sbx_ops,"DICE","SAVNAMES.DAT",data,210));
 assert(!save_put(&save_sbx_ops,"DICE","DICE.HIS",data,100));
 assert(save_put(&save_sbx_ops,"DICE","GAME1.SAV",data,1)==-SBX_EBUSY);
 uint64_t now=0;
 fail_submit=1;int error=0;
 for(unsigned i=0;i<20&&!error;i++){error=save_sbx_frame(now);now+=10000000;}
 assert(error==-SBX_EIO&&save_sbx_busy()&&!opened&&!submits);
 assert(!save_sbx_frame(now)&&!submits); /* minute backoff */
 now+=60000000000ull;
 while(!submits){assert(!save_sbx_frame(now));now+=10000000;}
 assert(snapshot[0]==0x45&&published_bytes==sizeof data&&!strcmp(destination,"/sd/OS/SAVES/DICE/GAME0.SAV"));
 int old=polls;assert(!save_sbx_frame(now));assert(polls==old+1&&save_sbx_busy());
 assert(state==SBX_COMMIT_PENDING); /* status never does work */
 state=SBX_COMMIT_ERROR;assert(save_sbx_frame(now)==-SBX_EIO&&save_sbx_busy());
 now+=60000000000ull;
 while(submits<2){assert(!save_sbx_frame(now));now+=10000000;}
 assert(snapshot[0]==0x45);state=SBX_COMMIT_DONE;assert(!save_sbx_frame(now)&&save_sbx_busy());
 for(int target=3;target<=4;target++){
  while(submits<target){assert(!save_sbx_frame(now));now+=10000000;}
  assert(snapshot[0]==0x77);state=SBX_COMMIT_DONE;assert(!save_sbx_frame(now));
 }
 assert(!save_sbx_busy()&&!syncs&&!renames&&!opened);
 /* Empty saves are publications too. */
 assert(!save_put(&save_sbx_ops,"DICE","EMPTY.DAT",data,0));
 while(submits<5){assert(!save_sbx_frame(now));now+=10000000;}
 assert(!published_bytes);state=SBX_COMMIT_DONE;assert(!save_sbx_frame(now)&&!save_sbx_busy());
 return 0;
}
