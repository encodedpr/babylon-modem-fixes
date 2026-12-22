"""Exercise the retained refill worker with a simulated MHI receive queue."""
import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(__file__).resolve().parent
source_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else root.parent / 'mbim-baseline.c'
source = source_path.read_text(encoding='utf-8-sig')
start = source.index('static void mhi_net_rx_refill_work(')
end = source.index('static void mhi_mbim_dl_callback(', start)
worker = source[start:end]
prefix = r'''
#include <stddef.h>
#include <stdlib.h>
#include <assert.h>
#include <stdbool.h>
struct work_struct { int x; }; struct delayed_work { struct work_struct work; };
struct mhi_device { int unused; }; struct sk_buff { int x; };
struct mhi_mbim_context { struct delayed_work rx_refill; struct mhi_device *mdev; int mru, rx_queue_sz, stopping, rx_retry_pending; long rx_posts, rx_alloc_failures, rx_queue_failures; };
#define atomic64_inc(v) (++*(v))
#define READ_ONCE(v) (v)
static int queued, capacity, fail_alloc, fail_queue, scheduled, freed;
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define DMA_FROM_DEVICE 0
#define GFP_KERNEL 0
#define MHI_EOT 0
#define HZ 100
#define unlikely(x) (x)
#define dev_warn_ratelimited(...) ((void)0)
#define dev_info_ratelimited(...) ((void)0)
static int mhi_queue_is_full(struct mhi_device *d, int dir) { return queued == capacity; }
static struct sk_buff *alloc_skb(int n, int flags) { if (fail_alloc == 0) return NULL; if (fail_alloc > 0) fail_alloc--; return malloc(sizeof(struct sk_buff)); }
static int mhi_queue_skb(struct mhi_device *d, int dir, struct sk_buff *skb, int n, int flags) { if (fail_queue == 0) return -1; if (fail_queue > 0) fail_queue--; queued++; free(skb); return 0; }
static void kfree_skb(struct sk_buff *skb) { freed++; free(skb); }
static void cond_resched(void) {}
static int mhi_get_free_desc_count(struct mhi_device *d, int dir) { return capacity - queued; }
static void schedule_delayed_work(struct delayed_work *w, int delay) { scheduled++; }
static void mhi_mbim_schedule_refill(struct mhi_mbim_context *c, unsigned long delay) { if (!c->stopping) schedule_delayed_work(&c->rx_refill, delay); }
'''
suffix = r'''
static void run(struct mhi_mbim_context *c, int alloc, int queue) { fail_alloc=alloc; fail_queue=queue; scheduled=0; mhi_net_rx_refill_work(&c->rx_refill.work); }
int main(void) {
 struct mhi_device d={0}; struct mhi_mbim_context c={.mdev=&d,.mru=1024,.rx_queue_sz=8}; capacity=8;
 queued=0; run(&c,0,-1); assert(queued==0 && scheduled==1);
 queued=0; freed=0; run(&c,-1,0); assert(queued==0 && scheduled==1 && freed==1);
 queued=0; run(&c,3,-1); assert(queued==3 && scheduled==1);
 queued=0; freed=0; run(&c,-1,3); assert(queued==3 && scheduled==0 && freed==1);
 queued=0; run(&c,-1,-1); assert(queued==8 && scheduled==0);
 /* No completion means no callback and no subsequent refill is scheduled. */
 assert(queued==8 && scheduled==0);
 /* Model a completion and the callback's half-empty scheduling threshold. */
 queued-=3; if (capacity-queued >= c.rx_queue_sz/2) scheduled++; assert(scheduled==0);
 queued--; if (capacity-queued >= c.rx_queue_sz/2) scheduled++;
 assert(scheduled==1); run(&c,-1,-1); assert(queued==8 && scheduled==0);
 return 0;
}
'''
with tempfile.TemporaryDirectory(dir=root) as temp:
    path = pathlib.Path(temp)
    (path / 'test.c').write_text(prefix + worker + suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'test.c'), '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test')], check=True)
print('PASS: empty and partial allocation/queue failures, no completion, and modeled callback refill')

callback_start = source.index('static void mhi_mbim_dl_callback(')
callback_end = source.index('static void mhi_mbim_ndo_get_stats64(', callback_start)
callback = source[callback_start:callback_end]
callback_prefix = r'''
#include <errno.h>
#include <stdlib.h>
#include <assert.h>
struct delayed_work { int x; }; struct sk_buff { int x; };
struct mhi_mbim_context { struct delayed_work rx_refill; int rx_queue_sz, stopping; struct sk_buff *skbagg_head; long rx_completions, rx_completion_errors; };
#define atomic64_inc(v) (++*(v))
struct mhi_device { int dev; }; struct mhi_result { void *buf_addr; int transaction_status, bytes_xferd; };
static struct mhi_mbim_context context; static int free_desc, scheduled, freed, received;
#define DMA_FROM_DEVICE 0
#define unlikely(x) (x)
#define dev_warn_ratelimited(...) ((void)0)
#define dev_get_drvdata(...) (&context)
#define mhi_get_free_desc_count(...) (free_desc)
#define dev_kfree_skb_any(skb) (freed++)
#define skb_put(skb,n) ((void)0)
#define mhi_net_skb_agg(c,skb) (skb)
#define mhi_mbim_rx(c,skb) (received++)
#define schedule_delayed_work(w,delay) (scheduled++)
static void mhi_mbim_schedule_refill(struct mhi_mbim_context *c, unsigned long delay) { if (!c->stopping) schedule_delayed_work(&c->rx_refill, delay); }
'''
callback_suffix = r'''
int main(void) {
 struct mhi_device dev={0}; struct sk_buff skb={0}; struct mhi_result r={.buf_addr=&skb}; context.rx_queue_sz=8;
 free_desc=3; mhi_mbim_dl_callback(&dev,&r); assert(scheduled==0 && received==1);
 free_desc=4; mhi_mbim_dl_callback(&dev,&r); assert(scheduled==1 && received==2);
 r.transaction_status=-ENOTCONN; mhi_mbim_dl_callback(&dev,&r); assert(scheduled==1 && freed==1);
 return 0;
}
'''
with tempfile.TemporaryDirectory(dir=root) as temp:
    path = pathlib.Path(temp)
    (path / 'callback.c').write_text(callback_prefix + callback + callback_suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'callback.c'), '-o', str(path / 'callback')], check=True)
    subprocess.run([str(path / 'callback')], check=True)
print('PASS: actual callback schedules at half-free threshold and returns on ENOTCONN')
