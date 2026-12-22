"""Extract MHI start and observe publication at prepare; no real callbacks."""
import pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1]).read_text()
f=s[s.index('static int mhi_wwan_ctrl_start('):s.index('static void mhi_wwan_ctrl_stop(')]
prefix=r'''
#include <stdio.h>
#include <stdbool.h>
#include <errno.h>
struct wwan_port { int x; }; struct mhi_wwan_dev;
struct mhi_device { struct mhi_wwan_dev *context; };
struct mhi_wwan_dev { struct wwan_port *wwan_port; struct mhi_device *mhi_dev; int rx_budget,rx_refill; unsigned long flags; };
static struct mhi_wwan_dev *context;
static struct wwan_port *expected;
static int prepare_error, inline_null, refills;
#define DMA_FROM_DEVICE 0
#define MHI_WWAN_DL_CAP 0
#define MHI_WWAN_RX_REFILL 1
#define READ_ONCE(p) (p)
#define cmpxchg(p,old,n) __sync_val_compare_and_swap(p,old,n)
static void *wwan_port_get_drvdata(struct wwan_port *p) { (void)p; return context; }
static int mhi_prepare_for_transfer(struct mhi_device *d) { if(d->context->wwan_port!=expected) inline_null++; return prepare_error; }
static int mhi_get_free_desc_count(struct mhi_device *d,int dir) { return 8; }
static int test_bit(int b,unsigned long *f) { return *f & (1UL<<b); }
static void set_bit(int b,unsigned long *f) { *f|=1UL<<b; }
static void mhi_wwan_ctrl_refill_work(int *w) { refills++; }
'''
suffix=r'''
int main(void) {
 struct wwan_port p={0}; struct mhi_wwan_dev c={0}; struct mhi_device d={&c}; c.mhi_dev=&d; context=&c; expected=&p;
 int bad=0,ret; c.flags=1; ret=mhi_wwan_ctrl_start(&p);
 int fail=ret || inline_null || c.wwan_port!=&p; bad+=fail; printf("%s early open publishes before prepare observer\n",fail?"FAIL":"PASS");
 c.wwan_port=0; prepare_error=-EIO; inline_null=0; ret=mhi_wwan_ctrl_start(&p);
 fail=ret!=-EIO || inline_null || c.wwan_port!=&p; bad+=fail; printf("%s failed prepare retains published identity\n",fail?"FAIL":"PASS");
 prepare_error=0; inline_null=0; c.wwan_port=&p; ret=mhi_wwan_ctrl_start(&p);
 fail=ret || inline_null || c.wwan_port!=&p; bad+=fail; printf("%s published probe identity supports retry\n",fail?"FAIL":"PASS");
 return bad?1:0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    p=pathlib.Path(tmp); (p/'start.c').write_text(prefix+f+suffix)
    subprocess.run(['gcc','-Werror',str(p/'start.c'),'-o',str(p/'start')],check=True)
    raise SystemExit(subprocess.run([str(p/'start')]).returncode)
