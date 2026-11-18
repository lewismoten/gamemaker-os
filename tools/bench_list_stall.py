#!/usr/bin/env python3
"""Host list/cache benchmark. Injected commit latencies are a model, not Pi timings.
Usage: python3 tools/bench_list_stall.py [--repo PATH] [--out PATH]
Use --repo with an unmodified shipped checkout for the before measurement.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def run(repo, out, abi=10):
    out.mkdir(parents=True, exist_ok=True)
    card = out / 'card'
    (card / 'GAMES').mkdir(parents=True, exist_ok=True)
    (card / 'OS').mkdir(exist_ok=True)
    gam = (repo / 'tests/games/DICE/DICE.GAM').read_bytes()
    records = []
    for i in range(135):
        name = f'G{i:07}'
        folder = card / 'GAMES' / name
        folder.mkdir(exist_ok=True)
        data = bytearray(gam)
        data[-1] ^= i
        (folder / 'DICE.GAM').write_bytes(data)
        records.append(json.dumps(dict(schema='gmp-library', locator=name, title=f'Synthetic game {i:03}',
                                       category=['sandbox'])))
    (card / 'GAMES/LIBRARY.JSL').write_text('\n'.join(records) + '\n')
    if 'static int cache_checkpoint(' in (repo / 'src/scan_store.h').read_text():
        (card / 'ARCHIVE').mkdir(exist_ok=True)
        for i in range(80):
            data = bytearray(gam)
            data[-1] ^= 135 + i
            with zipfile.ZipFile(card / 'ARCHIVE' / f'A{i:07}.ZIP', 'w') as archive:
                archive.writestr('DICE.GAM', data)
    probe = out / 'probe' 
    env = dict(os.environ, GMOS_SCAN_CACHE='1', GMOS_SCAN_CFLAGS='')
    subprocess.run([sys.executable, str(repo / 'tools/profile_scan.py'), str(repo),
                    str(card), str(probe), '1'], env=env, check=True,
                   stdout=subprocess.DEVNULL)
    metadata = json.loads((probe / 'results.json').read_text())
    source = (probe / 'probe.c').read_text()
    source = source.replace('static uint64_t ns(void)',
                            'static uint64_t model_ns, commit_ns, commits, last_health, max_health_gap;\nstatic uint64_t ns(void)', 1)
    source = source.replace('*t=ns();return 0;', '*t=model_ns;return 0;')
    source = source.replace('int32_t sbx_fsync(uint64_t h){', 'int32_t sbx_fsync(uint64_t h){model_ns+=423000000ull;')
    source = source.replace('return rename(ap,bp)?-5:0;',
                            'model_ns+=commit_ns;commits++;return rename(ap,bp)?-5:0;')
    source = source.replace('healths++;return 0;', 'healths++;if(model_ns-last_health>max_health_gap)max_health_gap=model_ns-last_health;last_health=model_ns;return 0;')
    if 'static void host_cache_worker(void)' in source:
        source = source.replace('static void host_cache_worker(void)', 'static void host_cache_worker_impl(void)', 1)
        at = source.index('int main(int argc,char**argv)')
        source = source[:at] + r'''static uint64_t worker_left;
static void host_cache_worker(void) {
 if(job_state!=SBX_COMMIT_PENDING)return;
 if(!worker_left)worker_left=423000000ull+commit_ns;
 uint64_t slice=worker_left<1000000?worker_left:1000000;
 model_ns+=slice;worker_left-=slice;
 if(!worker_left){host_cache_worker_impl();if(job_state==SBX_COMMIT_DONE)commits++;}
}
''' + source[at:]
    source = source[:source.index('int main(int argc,char**argv)')] + r'''
#include "view.h"
static uint16_t pixels[GM_W * GM_H];
int main(int argc,char **argv) {
 if(argc!=4)return 2;
 root=argv[1];commit_ns=strtoull(argv[2],0,10);
 for(unsigned i=0;i<64;i++)handles[i].f=-1;
 abi_minor=BENCH_ABI;sp_set_abi(1,abi_minor);find_games();
 if(!strcmp(argv[3],"restart")) {
  DRAIN
  fprintf(stderr,"{\"cache_valid\":%u,\"rescan_count\":%u,\"cache_hits\":%u,\"games\":%u}\n",scan_cache.valid,cache_misses,cache_hits,menu.count);
  return 0;
 }
 CHECKS
 POLICY
 uint64_t max_model=0,max_cpu=0,total_cpu=0,max_total=0;unsigned stalls=0;
 puts("frame,scheduled_ms,modeled_work_ms,host_frame_us");
 for(unsigned frame=0;frame<=4200;frame++) {
  uint64_t scheduled=(uint64_t)frame*1000000000ull/60;
  if(model_ns<scheduled)model_ns=scheduled;heartbeat();
  uint64_t start=model_ns;
  uint64_t cpu=ns();gm_draw(pixels,GM_W,&menu,0,0);
  /* Model continuing archive discovery: one newly parsed ZIP every half second (complete within 70 s).
   * Use the shipped checkpoint scheduler where present. The older develop
   * baseline has only a one-shot flush after its synchronous discovery. */
  if(frame%30==0) {
   CHECKPOINT
  }
  IDLE
  WORKER
  heartbeat();
  cpu=ns()-cpu;total_cpu+=cpu;if(cpu>max_cpu)max_cpu=cpu;
  uint64_t cost=model_ns-start;
  if(cost+cpu>max_total)max_total=cost+cpu;
  if(cost>max_model)max_model=cost;if(cost>16666667)stalls++;
  printf("%u,%llu,%.3f,%.3f\n",frame,(unsigned long long)(scheduled/1000000),cost/1e6,cpu/1e3);
 }
 fprintf(stderr,"{\"frame_crc\":%u,\"games\":%u,\"frames\":4201,\"simulated_seconds\":70,\"commits\":%llu,\"stall_frames\":%u,\"max_modeled_work_ms\":%.3f,\"max_frame_ms\":%.3f,\"max_heartbeat_gap_ms\":%.3f,\"max_host_frame_us\":%.3f,\"mean_host_frame_us\":%.3f}\n",__real_gm_crc32(0,(const uint8_t *)pixels,sizeof pixels),menu.count,(unsigned long long)commits,stalls,max_model/1e6,max_total/1e6,max_health_gap/1e6,max_cpu/1e3,total_cpu/4201.0/1e3);
 return 0;
}
'''
    shipped = 'static int cache_checkpoint(' in (repo / 'src/scan_store.h').read_text()
    if shipped:
        checkpoint = 'if(arch_next<arch_n){arch_step();cache_checkpoint(model_ns,arch_zip_reads);}'
        # Both policies publish a complete scan. The fixed policy defers it to
        # the no-input idle branch; publication latency is still counted here.
        idle = ('cache_publish_idle(model_ns,0,arch_next>=arch_n);'
                if 'static int cache_publish_idle(' in (repo / 'src/scan_store.h').read_text()
                else 'if(arch_next>=arch_n && cache_pending)cache_flush();')
        drain = 'while(arch_next<arch_n)arch_step();'
    else:
        checkpoint = ''
        idle = 'cache_publish_idle(model_ns,0,1);'
        drain = ''
    policy = ''
    if 'static int cache_publish_idle(' in (repo / 'src/scan_store.h').read_text():
        policy = '''uint32_t saved=cache_pending;cache_pending=16;
 if(cache_publish_idle(1000000000ull,0,1)||
    cache_publish_idle(3000000000ull,0,0)||
    cache_publish_idle(3000000000ull,2000000000ull,1)||commits)return 10;
 cache_pending=saved;'''
    checks = r'''if(!strcmp(argv[3],"checks")) {
 if(abi_minor<11){
  unsetenv("GMOS_SCAN_CACHE");
  return cache_quit_step()||!cache_pending?20:0; /* legacy Quit exits even on error */
 }
 uint32_t dirty=cache_pending;uint64_t asset,dir,got,pos;
 if(sbx_open("/sd/GAMES/LIBRARY.JSL",21,0,&asset)||sbx_open("/sd/GAMES",9,0,&dir))return 21;
 setenv("GMOS_SUBMIT_ERROR","1",1);cache_flush();
 if(cache_inflight||cache_pending!=dirty||writer_open)return 22;
 cache_quit_begin();uint64_t failed_submits=submit_calls;
 if(cache_quit_step()!=0||submit_calls!=failed_submits+1||cache_pending!=dirty||writer_open)return 35;
 unsetenv("GMOS_SUBMIT_ERROR");cache_quit_begin();cache_flush();
 if(!cache_inflight||cache_pending!=dirty||writer_open||job_state!=SBX_COMMIT_PENDING)return 23;
 uint64_t calls=status_calls;cache_poll();
 if(status_calls!=calls+1||job_state!=SBX_COMMIT_PENDING||cache_pending!=dirty)return 24;
 uint8_t b[512];
 if(sbx_open("/sd/GAMES",9,0,&got)!=-16||sbx_open("/sd/OS/CACHE/OTHER.TMP",22,0x601,&got)!=-16||
    sbx_read(asset,b,1,&got)!=-16||sbx_seek(asset,0,&pos)!=-16||sbx_getdents_meta(dir,b,sizeof b,&got)!=-16)return 25;
 setenv("GMOS_ASYNC_ERROR","1",1);
 while(job_state==SBX_COMMIT_PENDING){heartbeat();host_cache_worker();cache_poll();}
 if(cache_inflight||!cache_failed||cache_pending!=dirty)return 26;
 /* This failure preceded Quit: allow one final attempt, then EXIT on ERROR. */
 cache_quit_begin();
 if(cache_quit_step()!=1)return 33;
 while(job_state==SBX_COMMIT_PENDING){heartbeat();host_cache_worker();cache_poll();}
 if(cache_quit_step()!=0||!cache_pending)return 34;
 unsetenv("GMOS_ASYNC_ERROR");sbx_close(asset);sbx_close(dir);
 cache_quit_begin();cache_try_ns=0;
 if(cache_quit_step()!=1||!cache_pending)return 27;
 /* A later discovery must survive the older snapshot's DONE. */
 cache_revision++;
 while(cache_inflight){heartbeat();host_cache_worker();cache_poll();}
 if(!cache_pending)return 28;
 if(cache_quit_step()!=1)return 29;
 /* Publication may succeed before cleanup reports ERROR. Retain and retry. */
 while(job_state==SBX_COMMIT_PENDING){heartbeat();host_cache_worker();}
 job_state=SBX_COMMIT_ERROR;job_error=-5;cache_poll();
 if(!cache_pending||cache_quit_step()!=0)return 30;
 cache_quit_begin();
 if(cache_quit_step()!=1)return 31;
 while(cache_inflight){heartbeat();host_cache_worker();cache_poll();}
 if(cache_pending||cache_quit_step()||submit_calls<4)return 32;
 return 0;
}''' if 'static int cache_quit_step(' in (repo / 'src/scan_store.h').read_text() else ''
    source = source.replace('CHECKS', checks)
    source = source.replace('BENCH_ABI', str(abi)).replace('WORKER', 'host_cache_worker();cache_poll();' if 'static void cache_poll(' in (repo / 'src/scan_store.h').read_text() else '')
    source = source.replace('POLICY', policy)
    source = source.replace('CHECKPOINT', checkpoint).replace('IDLE', idle).replace('DRAIN', drain)
    # The profile probe provides a no-op drop hook. The real thumbnail module
    # supplies it when linked for rendering.
    source = source.replace('void gm_thumb_drop_from(unsigned f){(void)f;}', '')
    (probe / 'probe.c').write_text(source)
    commands = metadata['commands']
    subprocess.run(commands[0], cwd=probe, check=True)
    link = commands[-1]
    units = ['view', 'thumb', 'text', 'font_data', 'font8_data', 'headart_data', 'bootart', 'bootart_data']
    if (repo / 'src/collections.c').exists():
        units.append('collections')
    for unit in units:
        obj = str(probe / f'bench_{unit}.o')
        subprocess.run(['cc', '-O2', '-ffunction-sections', '-fdata-sections',
                        '-I' + str(repo / 'src'), '-c', str(repo / f'src/{unit}.c'),
                        '-o', obj], check=True)
        link.insert(-2, obj)
    subprocess.run(link, check=True)
    results = []
    for rename_ms in (809, 2100):
        for name in ('GAMES.IDX', 'GAMES.TMP'):
            (card / 'OS/CACHE' / name).unlink(missing_ok=True)
        with (out / f'frames-{rename_ms}.csv').open('w') as csv:
            result = subprocess.run([str(probe / 'scan-probe'), str(card), str(rename_ms * 1000000), 'frames'],
                                    env=env, stdout=csv, stderr=subprocess.PIPE,
                                    text=True, check=True)
        row = json.loads(result.stderr)
        row['abi_minor'] = abi
        row['rename_ms'] = rename_ms
        # New process, same files and metadata: no fixture regeneration.
        def restart():
            result = subprocess.run([str(probe / 'scan-probe'), str(card), '0', 'restart'],
                                    env=env, capture_output=True, text=True, check=True)
            return json.loads(result.stderr)
        row['restart'] = restart()
        idx = card / 'OS/CACHE/GAMES.IDX'
        tmp = card / 'OS/CACHE/GAMES.TMP'
        original = idx.read_bytes()
        tmp.write_bytes(original[:len(original)//2])
        row['restart_with_partial_temp'] = restart()
        # A truncated published index must also fail validation and rescan.
        idx.write_bytes(original[:len(original)//2])
        row['restart_with_invalid_index'] = restart()
        idx.unlink()
        row['restart_with_only_partial_temp'] = restart()
        idx.write_bytes(original)
        results.append(row)
    (out / 'summary.json').write_text(json.dumps(results, indent=2) + '\n')
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--out', type=Path)
    parser.add_argument('--abi', type=int, default=10, choices=(10,11))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='gmos-list-stall-') as tmp:
        print(json.dumps(run(args.repo.resolve(), (args.out or Path(tmp)).resolve(), args.abi), indent=2))
