"""Test actual MBIM RX functions: python3 test_rx_counters.py /path/to/source.c."""
import pathlib
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    raise SystemExit('usage: test_rx_counters.py /path/to/mhi_wwan_mbim.c')
source = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8-sig')
start = source.index('static void mhi_net_rx_refill_work(')
end = source.index('static void mhi_mbim_ndo_get_stats64(', start)
functions = source[start:end]
prefix = r'''
#include <stddef.h>
#include <stdlib.h>
#include <errno.h>
#include <assert.h>
#include <stdbool.h>
typedef long atomic64_t;
#define atomic64_inc(v) (++*(v))
#define atomic64_read(v) (*(v))
struct work_struct { int x; }; struct delayed_work { struct work_struct work; };
struct sk_buff { int x; }; struct mhi_device { int dev; };
struct mhi_result { void *buf_addr; int transaction_status, bytes_xferd; };
struct mhi_mbim_context { struct delayed_work rx_refill; struct mhi_device *mdev; int mru, rx_queue_sz, stopping, rx_retry_pending; struct sk_buff *skbagg_head;
 atomic64_t rx_posts, rx_alloc_failures, rx_queue_failures, rx_completions, rx_completion_errors; };
static struct mhi_mbim_context *context;
static int queued, capacity, fail_alloc, fail_queue, scheduled, freed, received;
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define DMA_FROM_DEVICE 0
#define GFP_KERNEL 0
#define MHI_EOT 0
#define HZ 100
#define unlikely(x) (x)
#define READ_ONCE(x) (x)
#define dev_warn_ratelimited(...) ((void)0)
#define dev_info_ratelimited(...) ((void)0)
#define dev_get_drvdata(...) (context)
static int mhi_queue_is_full(struct mhi_device *d, int dir) { return queued == capacity; }
static struct sk_buff *alloc_skb(int n, int flags) { if (fail_alloc == 0) return NULL; if (fail_alloc > 0) fail_alloc--; return malloc(sizeof(struct sk_buff)); }
static int mhi_queue_skb(struct mhi_device *d, int dir, struct sk_buff *skb, int n, int flags) { if (fail_queue == 0) return -1; if (fail_queue > 0) fail_queue--; queued++; free(skb); return 0; }
static void kfree_skb(struct sk_buff *skb) { freed++; free(skb); }
static void cond_resched(void) {}
static int mhi_get_free_desc_count(struct mhi_device *d, int dir) { return capacity - queued; }
static void schedule_delayed_work(struct delayed_work *w, int delay) { scheduled++; }
static void mhi_mbim_schedule_refill(struct mhi_mbim_context *c, unsigned long delay) { if (!c->stopping) schedule_delayed_work(&c->rx_refill, delay); }
#define dev_kfree_skb_any(skb) (freed++)
#define skb_put(skb,n) ((void)0)
#define mhi_net_skb_agg(c,skb) (skb)
#define mhi_mbim_rx(c,skb) (received++)
'''
suffix = r'''
int main(void) {
 struct mhi_device dev={0}; struct mhi_mbim_context c={.mdev=&dev,.mru=1024,.rx_queue_sz=8};
 struct sk_buff skb={0}; struct mhi_result result={.buf_addr=&skb}; context=&c; capacity=8;
 fail_alloc=-1; fail_queue=-1; mhi_net_rx_refill_work(&c.rx_refill.work);
 assert(queued==8 && c.rx_posts==8 && c.rx_alloc_failures==0 && c.rx_queue_failures==0);
 assert(c.rx_completions==0 && c.rx_completion_errors==0 && scheduled==0);
 queued=0; fail_alloc=0; mhi_net_rx_refill_work(&c.rx_refill.work);
 assert(c.rx_posts==8 && c.rx_alloc_failures==1 && queued==0 && scheduled==1);
 fail_alloc=-1; fail_queue=0; mhi_net_rx_refill_work(&c.rx_refill.work);
 assert(c.rx_posts==8 && c.rx_queue_failures==1 && queued==0 && freed==1);
 queued=5; result.transaction_status=0; mhi_mbim_dl_callback(&dev,&result);
 assert(c.rx_completions==1 && c.rx_completion_errors==0 && received==1);
 result.transaction_status=-EIO; mhi_mbim_dl_callback(&dev,&result);
 assert(c.rx_completions==2 && c.rx_completion_errors==1 && freed==2);
 result.transaction_status=-ENOTCONN; mhi_mbim_dl_callback(&dev,&result);
 assert(c.rx_completions==3 && c.rx_completion_errors==2 && freed==3);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'test.c').write_text(prefix + functions + suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'test.c'), '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test')], check=True)
print('PASS: actual RX posting, failure and completion counters')

start = source.index('static ssize_t rx_diagnostics_show(')
end = source.index('static DEVICE_ATTR_RO(rx_diagnostics);', start)
show = source[start:end]
show_prefix = r'''
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <assert.h>
typedef long long atomic64_t;
struct mhi_mbim_context { atomic64_t rx_posts, rx_alloc_failures, rx_queue_failures, rx_completions, rx_completion_errors; };
struct device { struct mhi_mbim_context *context; }; struct device_attribute { int x; };
#define dev_get_drvdata(d) ((d)->context)
#define atomic64_read(v) (*(v))
static int sysfs_emit(char *buf, const char *format, ...) {
 va_list ap; va_start(ap,format); int n=vsnprintf(buf,4096,format,ap); va_end(ap); return n;
}
'''
show_suffix = r'''
int main(void) {
 struct mhi_mbim_context c={8,1,2,3,4}; struct device d={&c}; struct device_attribute a={0}; char buf[4096];
 ssize_t n=rx_diagnostics_show(&d,&a,buf);
 assert(n==(ssize_t)strlen(buf));
 assert(!strcmp(buf,"posts 8\nalloc_failures 1\nqueue_failures 2\ncompletions 3\ncompletion_errors 4\n"));
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'show.c').write_text(show_prefix + show + show_suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'show.c'), '-o', str(path / 'show')], check=True)
    subprocess.run([str(path / 'show')], check=True)
print('PASS: actual read-only RX diagnostic output')
