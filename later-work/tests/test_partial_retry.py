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
#include <stdbool.h>
#include <stdlib.h>
#include <assert.h>
struct work_struct { int x; }; struct delayed_work { struct work_struct work; };
struct mhi_device { int unused; }; struct sk_buff { int x; };
struct mhi_mbim_context { struct delayed_work rx_refill; struct mhi_device *mdev; int mru, rx_queue_sz, stopping; bool rx_retry_pending; long rx_posts, rx_alloc_failures, rx_queue_failures; };
#define atomic64_inc(v) (++*(v))
#define READ_ONCE(v) (v)
static int queued, capacity, fail_alloc, fail_queue, scheduled, freed, warnings, infos;
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define DMA_FROM_DEVICE 0
#define GFP_KERNEL 0
#define MHI_EOT 0
#define HZ 100
#define unlikely(x) (x)
#define dev_warn_ratelimited(...) (warnings++)
#define dev_info_ratelimited(...) (infos++)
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
 c.rx_retry_pending=0; warnings=0; infos=0;
 queued=0; run(&c,3,-1); assert(queued==3 && scheduled==1 && c.rx_retry_pending && warnings>0 && infos==0);
 run(&c,-1,0); assert(queued==3 && c.rx_retry_pending && infos==0);
 run(&c,-1,-1); assert(queued==8 && scheduled==0 && !c.rx_retry_pending && infos==1);
 queued=0; freed=0; run(&c,-1,3); assert(queued==3 && scheduled==0 && freed==1);
 queued=0; run(&c,-1,-1); assert(queued==8 && scheduled==0);
 /* No completion means no callback and no subsequent refill is scheduled. */
 assert(queued==8 && scheduled==0);
 /* Model a completion and the callback's half-empty scheduling threshold. */
 queued-=3; if (capacity-queued >= c.rx_queue_sz/2) scheduled++; assert(scheduled==0);
 queued--; if (capacity-queued >= c.rx_queue_sz/2) scheduled++;
 assert(scheduled==1); run(&c,-1,-1); assert(queued==8 && scheduled==0);
 c.stopping=1; c.rx_retry_pending=1; queued=0; infos=0; run(&c,-1,-1); assert(queued==0 && scheduled==0 && infos==0);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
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
 context.stopping=1; r.transaction_status=0; mhi_mbim_dl_callback(&dev,&r); assert(scheduled==1);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'callback.c').write_text(callback_prefix + callback + callback_suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'callback.c'), '-o', str(path / 'callback')], check=True)
    subprocess.run([str(path / 'callback')], check=True)
print('PASS: actual callback schedules at half-free threshold and returns on ENOTCONN')

helper_start = source.index('static void mhi_mbim_schedule_refill(')
opening = source.index('{', helper_start)
level = 1
end = opening + 1
while level:
    level += (source[end] == '{') - (source[end] == '}')
    end += 1
helper = source[helper_start:end]
helper_prefix = r'''
#include <assert.h>
struct delayed_work { int x; };
struct mhi_mbim_context { struct delayed_work rx_refill; int rx_refill_lock, stopping; };
static int scheduled, held;
#define spin_lock_irqsave(lock, flags) do { assert(!held); held=1; flags=0; } while (0)
#define spin_unlock_irqrestore(lock, flags) do { assert(held); held=0; (void)(flags); } while (0)
static void schedule_delayed_work(struct delayed_work *w, unsigned long delay) { assert(held); scheduled++; }
'''
helper_suffix = r'''
int main(void) {
 struct mhi_mbim_context c={0};
 mhi_mbim_schedule_refill(&c,0); assert(scheduled==1 && !held);
 c.stopping=1;
 mhi_mbim_schedule_refill(&c,0); assert(scheduled==1 && !held);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'helper.c').write_text(helper_prefix + helper + helper_suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'helper.c'), '-o', str(path / 'helper')], check=True)
    subprocess.run([str(path / 'helper')], check=True)
open_start = source.index('static int mhi_mbim_ndo_open(')
open_end = source.index('static int mhi_mbim_ndo_stop(', open_start)
assert 'mhi_mbim_schedule_refill(' in source[open_start:open_end]
assert 'mhi_mbim_schedule_refill(' in worker
assert 'mhi_mbim_schedule_refill(' in callback
open_prefix = r'''
#include <assert.h>
#include <errno.h>
struct mhi_mbim_context { int stopping; }; struct mhi_mbim_link { struct mhi_mbim_context *mbim; };
struct net_device { struct mhi_mbim_link *link; }; static int scheduled;
#define READ_ONCE(v) (v)
#define wwan_netdev_drvpriv(n) ((n)->link)
#define netif_carrier_on(n) ((void)0)
#define netif_start_queue(n) ((void)0)
static void mhi_mbim_schedule_refill(struct mhi_mbim_context *c, unsigned long delay) { if (!c->stopping) scheduled++; }
'''
open_suffix = r'''
int main(void) {
 struct mhi_mbim_context c={0}; struct mhi_mbim_link l={&c}; struct net_device n={&l};
 assert(mhi_mbim_ndo_open(&n)==0); assert(scheduled==1);
 c.stopping=1; assert(mhi_mbim_ndo_open(&n)==-ENODEV); assert(scheduled==1);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'open.c').write_text(open_prefix + source[open_start:open_end] + open_suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'open.c'), '-o', str(path / 'open')], check=True)
    subprocess.run([str(path / 'open')], check=True)
print('PASS: actual scheduling helper and worker, callback and open reject refill scheduling after stop')

remove_start = source.index('static void mhi_mbim_remove(')
remove_end = source.index('static const struct mhi_device_id ', remove_start)
remove_prefix = r'''
#include <stddef.h>
#include <stdbool.h>
#include <assert.h>
struct delayed_work { int x; }; struct device { int x; };
struct mhi_mbim_context { int tx_lock, rx_refill_lock; bool tx_stopping, stopping; struct delayed_work rx_refill; void *skbagg_head; };
struct mhi_controller { struct mhi_device *mhi_dev; };
struct mhi_device { struct device dev; struct mhi_controller *mhi_cntrl; };
static struct mhi_mbim_context context; static int stage,held;
#define dev_get_drvdata(dev) (&context)
#define spin_lock_irqsave(lock,flags) do { assert(!held); held=1; flags=0; } while (0)
#define spin_unlock_irqrestore(lock,flags) do { assert(held); held=0; (void)(flags); } while (0)
#define WRITE_ONCE(dst,value) do { assert(held); (dst)=(value); } while (0)
#define dev_info(...) do { assert(context.stopping && context.tx_stopping && !held); } while (0)
static void cancel_delayed_work_sync(struct delayed_work *w) { assert(!held && context.stopping && context.tx_stopping && stage==0); stage=1; }
static void mhi_unprepare_from_transfer(struct mhi_device *d) { assert(stage==1); stage=2; }
static void wwan_unregister_ops(struct device *d) { assert(stage==2); stage=3; }
static void kfree_skb(void *skb) { assert(stage==3); stage=4; }
static void dev_set_drvdata(struct device *d, void *data) { assert(stage==4 && !data); stage=5; }
'''
remove_suffix = r'''
int main(void) {
 struct mhi_device controller={0}; struct mhi_controller c={&controller}; struct mhi_device device={.mhi_cntrl=&c};
 mhi_mbim_remove(&device); assert(stage==5 && context.stopping && context.tx_stopping && !held);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'remove.c').write_text(remove_prefix + source[remove_start:remove_end] + remove_suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'remove.c'), '-o', str(path / 'remove')], check=True)
    subprocess.run([str(path / 'remove')], check=True)
print('PASS: actual remove sets both stop gates before cancel and transfer teardown')

tx_start = source.index('static netdev_tx_t mhi_mbim_ndo_xmit(')
tx_end = source.index('static int mbim_rx_verify_nth16(', tx_start)
tx_prefix = r'''
#include <errno.h>
#include <assert.h>
#include <stdbool.h>
typedef int netdev_tx_t;
struct device { int x; }; struct mhi_device { struct device dev; };
struct sk_buff { int len; }; struct net_device { char name[16]; void *link; };
struct mhi_mbim_context { int tx_lock, tx_stopping, tx_seq; bool tx_drop_logged; struct mhi_device *mdev; };
struct mhi_mbim_link { struct mhi_mbim_context *mbim; int session, tx_syncp, tx_dropped; };
static int held, fixed, queued, freed, info, stopped;
#define NETDEV_TX_OK 0
#define DMA_TO_DEVICE 0
#define MHI_EOT 0
#define unlikely(x) (x)
#define wwan_netdev_drvpriv(n) ((struct mhi_mbim_link *)(n)->link)
#define spin_lock_irqsave(lock, flags) do { assert(!held); held=1; flags=0; } while (0)
#define spin_unlock_irqrestore(lock, flags) do { assert(held); held=0; (void)(flags); } while (0)
#define dev_info_ratelimited(...) do { assert(!held); info++; } while (0)
#define dev_info(...) do { assert(!held); info++; } while (0)
#define net_err_ratelimited(...) ((void)0)
#define u64_stats_update_begin(p) ((void)0)
#define u64_stats_update_end(p) ((void)0)
#define u64_stats_inc(p) (++*(p))
static void dev_kfree_skb_any(struct sk_buff *s) { assert(!held); freed++; }
static struct sk_buff *mbim_tx_fixup(struct sk_buff *s, int session, int seq) { assert(held); fixed++; return s; }
static int mhi_queue_skb(struct mhi_device *d, int dir, struct sk_buff *s, int len, int flags) { assert(held); queued++; return 0; }
static int mhi_queue_is_full(struct mhi_device *d, int dir) { return 0; }
static void netif_stop_queue(struct net_device *n) { stopped++; }
'''
tx_suffix = r'''
int main(void) {
 struct mhi_device d={0}; struct mhi_mbim_context c={.mdev=&d,.tx_stopping=1};
 struct mhi_mbim_link l={.mbim=&c}; struct net_device n={.link=&l}; struct sk_buff skb1={.len=16}, skb2={.len=16}, skb3={.len=16};
 assert(mhi_mbim_ndo_xmit(&skb1,&n)==NETDEV_TX_OK);
 assert(!held && fixed==0 && queued==0 && freed==1 && info==1 && l.tx_dropped==1 && c.tx_seq==0);
 assert(mhi_mbim_ndo_xmit(&skb2,&n)==NETDEV_TX_OK);
 assert(!held && fixed==0 && queued==0 && freed==2 && info==1 && l.tx_dropped==2 && c.tx_seq==0);
 c.tx_stopping=0;
 assert(mhi_mbim_ndo_xmit(&skb3,&n)==NETDEV_TX_OK);
 assert(!held && fixed==1 && queued==1 && freed==2 && info==1 && l.tx_dropped==2 && c.tx_seq==1 && stopped==0);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    path = pathlib.Path(temp)
    (path / 'tx.c').write_text(tx_prefix + source[tx_start:tx_end] + tx_suffix)
    subprocess.run(['gcc', '-Werror', str(path / 'tx.c'), '-o', str(path / 'tx')], check=True)
    subprocess.run([str(path / 'tx')], check=True)
print('PASS: actual TX stop drops both packets, logs once and never submits them')
