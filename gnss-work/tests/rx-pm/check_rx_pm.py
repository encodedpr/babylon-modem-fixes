"""Captured-function RX/PM models; no modules, devices or network operations."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys


def function(source, name):
    start = source.index('static void ' + name + '(')
    opening = source.index('{', start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


RX_PREFIX = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct work_struct { int unused; };
struct delayed_work { struct work_struct work; };
struct mhi_device { int unused; };
struct sk_buff { int owned; };
struct mhi_mbim_context {
 struct delayed_work rx_refill; struct mhi_device *mdev;
 int mru, rx_queue_sz, stopping, rx_refill_lock; bool rx_retry_pending;
 long rx_posts, rx_alloc_failures, rx_queue_failures;
};
static struct sk_buff buffers[32];
static int queued, allocated, capacity=8, alloc_after=-1, queue_after=-1;
static int queue_error, scheduled, freed, held, stop_at_failure;
static struct mhi_mbim_context *current;
#define container_of(ptr,type,member) ((type *)((char *)(ptr)-offsetof(type,member)))
#define DMA_FROM_DEVICE 0
#define GFP_KERNEL 0
#define MHI_EOT 0
#define HZ 100
#define unlikely(v) (v)
#define READ_ONCE(v) (v)
#define atomic64_inc(v) (++*(v))
#define dev_warn_ratelimited(...) ((void)0)
#define dev_info_ratelimited(...) ((void)0)
#define spin_lock_irqsave(lock,flags) do { assert(!held); held=1; flags=0; } while(0)
#define spin_unlock_irqrestore(lock,flags) do { assert(held); held=0; (void)flags; } while(0)
static int mhi_queue_is_full(struct mhi_device *d,int dir) { return queued==capacity; }
static int mhi_get_free_desc_count(struct mhi_device *d,int dir) { return capacity-queued; }
static struct sk_buff *alloc_skb(int len,int flags) {
 if(alloc_after==0) return NULL;
 if(alloc_after>0) alloc_after--;
 assert(allocated<32); buffers[allocated].owned=1; return &buffers[allocated++];
}
static int mhi_queue_skb(struct mhi_device *d,int dir,struct sk_buff *skb,int len,int flags) {
 if(queue_after==0) { if(stop_at_failure) current->stopping=1; return queue_error; }
 if(queue_after>0) queue_after--;
 assert(skb->owned); skb->owned=0; queued++; return 0;
}
static void kfree_skb(struct sk_buff *skb) { assert(skb->owned); skb->owned=0; freed++; }
static void cond_resched(void) {}
static void schedule_delayed_work(struct delayed_work *w,unsigned long delay) {
 assert(held && !current->stopping && delay==HZ/2); scheduled++;
}
'''

RX_MAIN = r'''
#define CHECK(v) do { if(!(v)) { fprintf(stderr,"ASSERTION: %s\n",#v); return 1; } } while(0)
int main(int argc,char **argv) {
 static struct mhi_device device;
 static struct mhi_mbim_context ctx={.mdev=&device,.mru=1024,.rx_queue_sz=8};
 current=&ctx; assert(argc==2);
 if(!strcmp(argv[1],"partial_enomem")) { queue_after=3; queue_error=-ENOMEM; }
 else if(!strcmp(argv[1],"empty_enomem")) { queue_after=0; queue_error=-ENOMEM; }
 else if(!strcmp(argv[1],"partial_enodev")) { queue_after=3; queue_error=-ENODEV; }
 else if(!strcmp(argv[1],"partial_eio")) { queue_after=3; queue_error=-EIO; }
 else if(!strcmp(argv[1],"partial_eagain")) { queue_after=3; queue_error=-EAGAIN; }
 else if(!strcmp(argv[1],"legacy_empty_eio")) { queue_after=0; queue_error=-EIO; }
 else if(!strcmp(argv[1],"allocation_empty")) alloc_after=0;
 else if(!strcmp(argv[1],"allocation_partial")) alloc_after=3;
 else if(!strcmp(argv[1],"full")) queued=8;
 else if(!strcmp(argv[1],"fill")) {}
 else if(!strcmp(argv[1],"stop_before_worker")) ctx.stopping=1;
 else if(!strcmp(argv[1],"stop_at_enomem")) { queue_after=3; queue_error=-ENOMEM; stop_at_failure=1; }
 else return 2;
 mhi_net_rx_refill_work(&ctx.rx_refill.work);
 CHECK(!held);
 if(!strcmp(argv[1],"partial_enomem")) {
  CHECK(queued==3 && freed==1 && allocated==4 && ctx.rx_posts==3 && ctx.rx_queue_failures==1);
  CHECK(scheduled==1);
  /* The scheduled follow-up runs with no callback and a recovered DMA allocator. */
  queue_after=-1; scheduled=0;
  mhi_net_rx_refill_work(&ctx.rx_refill.work);
  CHECK(queued==8 && scheduled==0 && freed==1 && ctx.rx_posts==8);
 } else if(!strcmp(argv[1],"empty_enomem") || !strcmp(argv[1],"legacy_empty_eio")) {
  CHECK(queued==0 && freed==1 && allocated==1 && scheduled==1 && ctx.rx_queue_failures==1);
 } else if(!strncmp(argv[1],"partial_",8) || !strcmp(argv[1],"stop_at_enomem")) {
  CHECK(queued==3 && freed==1 && allocated==4 && scheduled==0 && ctx.rx_queue_failures==1);
 } else if(!strcmp(argv[1],"allocation_empty")) {
  CHECK(queued==0 && allocated==0 && freed==0 && scheduled==1 && ctx.rx_alloc_failures==1);
 } else if(!strcmp(argv[1],"allocation_partial")) {
  CHECK(queued==3 && allocated==3 && freed==0 && scheduled==1 && ctx.rx_alloc_failures==1);
 } else if(!strcmp(argv[1],"full")) CHECK(queued==8 && allocated==0 && scheduled==0 && freed==0);
 else if(!strcmp(argv[1],"fill")) CHECK(queued==8 && allocated==8 && scheduled==0 && freed==0);
 else CHECK(queued==0 && allocated==0 && scheduled==0 && freed==0);
 return 0;
}
'''

PM_PREFIX = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
struct device { bool runtime_auto; int usage; };
struct mhi_controller { int unused; };
struct mhi_pci_device { struct mhi_controller mhi_cntrl; int health_check_timer,recovery_work; unsigned long status; };
struct pci_dev { struct device dev; struct mhi_pci_device *data; };
enum { FORBID=1,TIMER,WORK,DOWN,UNPREP,GET,UNREG,D3 };
static int events[20],count,unsafe,pme=1;
static struct pci_dev *current;
#define MHI_PCI_DEV_STARTED 0
#define PCI_D3hot 3
static void record(int event) { assert(count<20); events[count++]=event; }
static void pm_runtime_forbid(struct device *d) {
 record(FORBID); if(d->runtime_auto) { d->runtime_auto=false; d->usage++; }
}
static void *pci_get_drvdata(struct pci_dev *d) { return d->data; }
static void del_timer_sync(int *timer) { unsafe+=current->dev.runtime_auto; record(TIMER); }
static void cancel_work_sync(int *work) { unsafe+=current->dev.runtime_auto; record(WORK); }
static int test_and_clear_bit(int bit,unsigned long *status) { int old=*status&1; *status&=~1UL; return old; }
static void mhi_power_down(struct mhi_controller *c,bool graceful) { assert(graceful); record(DOWN); }
static void mhi_unprepare_after_power_down(struct mhi_controller *c) { record(UNPREP); }
static int pci_pme_capable(struct pci_dev *d,int state) { assert(state==PCI_D3hot); return pme; }
static void pm_runtime_get_noresume(struct device *d) { d->usage++; record(GET); }
static void mhi_unregister_controller(struct mhi_controller *c) { record(UNREG); }
static void pci_set_power_state(struct pci_dev *d,int state) { assert(state==PCI_D3hot); record(D3); }
'''

PM_MAIN = r'''
#define CHECK(v) do { if(!(v)) { fprintf(stderr,"ASSERTION: %s\n",#v); return 1; } } while(0)
int main(int argc,char **argv) {
 static struct mhi_pci_device ctx={.status=1}; static struct pci_dev dev={.dev={true,0},.data=&ctx};
 int want[10],n=0,initial_forbidden=0,shutdown=0;
 current=&dev; assert(argc==2);
 if(!strcmp(argv[1],"allowed_remove")) {}
 else if(!strcmp(argv[1],"allowed_shutdown")) shutdown=1;
 else if(!strcmp(argv[1],"already_forbidden")) { dev.dev.runtime_auto=false; dev.dev.usage=1; initial_forbidden=1; }
 else if(!strcmp(argv[1],"recovery_then_remove")) { pm_runtime_forbid(&dev.dev); count=0; initial_forbidden=1; }
 else if(!strcmp(argv[1],"repeat_forbid_then_remove")) { pm_runtime_forbid(&dev.dev); pm_runtime_forbid(&dev.dev); CHECK(dev.dev.usage==1); count=0; initial_forbidden=1; }
 else if(!strcmp(argv[1],"no_pme_remove")) pme=0;
 else if(!strcmp(argv[1],"not_started_remove")) ctx.status=0;
 else return 2;
 if(shutdown) mhi_pci_shutdown(&dev); else mhi_pci_remove(&dev);
 CHECK(!unsafe && !dev.dev.runtime_auto);
 CHECK(dev.dev.usage==1+pme);
 if(!initial_forbidden) CHECK(events[0]==FORBID);
 if(events[0]==FORBID) want[n++]=FORBID;
 want[n++]=TIMER; want[n++]=WORK;
 if(strcmp(argv[1],"not_started_remove")) { want[n++]=DOWN; want[n++]=UNPREP; }
 if(pme) want[n++]=GET;
 want[n++]=UNREG; if(shutdown) want[n++]=D3;
 CHECK(count==n);
 for(int i=0;i<n;i++) CHECK(events[i]==want[i]);
 CHECK(ctx.status==0);
 return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mbim', required=True, type=Path)
    parser.add_argument('--pci', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    assert sys.platform == 'linux' and __debug__
    assert subprocess.check_output(['findmnt', '-n', '-o', 'FSTYPE', '-T', str(args.output.parent)], text=True).strip() not in {'tmpfs','ramfs','devtmpfs'}
    args.output.mkdir(exist_ok=False)
    temp = args.output / 'tmp'; temp.mkdir()
    env = dict(os.environ, TMPDIR=str(temp), TMP=str(temp), TEMP=str(temp))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    mbim = args.mbim.read_text(encoding='utf-8-sig')
    pci = args.pci.read_text(encoding='utf-8-sig')
    rx_cases = ['partial_enomem','empty_enomem','partial_enodev','partial_eio','partial_eagain',
                'legacy_empty_eio','allocation_empty','allocation_partial','full','fill','stop_before_worker','stop_at_enomem']
    pm_cases = ['allowed_remove','allowed_shutdown','already_forbidden','recovery_then_remove',
                'repeat_forbid_then_remove','no_pme_remove','not_started_remove']
    suites = [('rx', RX_PREFIX + function(mbim,'mhi_mbim_schedule_refill') + '\n' + function(mbim,'mhi_net_rx_refill_work') + RX_MAIN, rx_cases),
              ('pm', PM_PREFIX + function(pci,'mhi_pci_remove') + '\n' + function(pci,'mhi_pci_shutdown') + PM_MAIN, pm_cases)]
    record = {'source_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [args.mbim,args.pci]},
              'helper_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'compiler': subprocess.check_output(['gcc','--version'],text=True).splitlines()[0], 'runs': []}
    for name, captured, cases in suites:
        source = args.output / (name+'.c'); source.write_text(captured)
        binary = args.output / name
        compile_result = subprocess.run(['gcc','-std=c11','-Wall','-Wextra','-Wno-unused-parameter','-Werror',str(source),'-o',str(binary)],capture_output=True,text=True,env=env,timeout=30)
        (args.output / (name+'-compile.log')).write_text(compile_result.stdout+compile_result.stderr)
        if compile_result.returncode:
            raise SystemExit('setup failure: '+name+' compile; inspect retained log')
        for case in cases:
            result = subprocess.run([str(binary),case],capture_output=True,text=True,env=env,timeout=10)
            entry = {'suite': name,'case':case,'exit':result.returncode,'output':result.stdout+result.stderr,
                     'classification':'pass' if result.returncode==0 else 'behavioral assertion' if result.returncode==1 and 'ASSERTION:' in result.stderr else 'invalid termination'}
            record['runs'].append(entry); print(json.dumps(entry),flush=True)
    record['passed'] = sum(run['exit']==0 for run in record['runs'])
    record['failed'] = len(record['runs']) - record['passed']
    (args.output / 'RESULTS.json').write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps({'passed':record['passed'],'failed':record['failed']}))
    return int(bool(record['failed']))


if __name__ == '__main__':
    raise SystemExit(main())
