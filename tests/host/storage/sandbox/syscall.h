#pragma once
#include <sandbox/abi.h>
int32_t sbx_open(const char *,uint32_t,uint32_t,uint64_t *);
int32_t sbx_write(uint64_t,const void *,uint32_t,uint64_t *);
int32_t sbx_read(uint64_t,void *,uint32_t,uint64_t *);
int32_t sbx_close(uint64_t);
int32_t sbx_fsync(uint64_t);
int32_t sbx_rename(const char *,uint32_t,const char *,uint32_t);
int32_t sbx_cache_submit(uint64_t,const char *,uint32_t);
int32_t sbx_cache_status(sbx_cache_status_rec *);
