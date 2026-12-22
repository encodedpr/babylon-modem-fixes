"""Actual MHI callbacks and WWAN RX, with bounded inline DL during start."""
import pathlib,re,subprocess,sys,tempfile
ctrl=pathlib.Path(sys.argv[1]).read_text(); core=pathlib.Path(sys.argv[2]).read_text()
def fn(source,name):
    m=re.search(r'^(?:static )?(?:int|void)\s+'+name+r'\([^;]*?\)\n\{',source,re.M);assert m,name
    pos=m.end();depth=1
    while depth:depth+=(source[pos]=='{')-(source[pos]=='}');pos+=1
    return source[m.start():pos]+'\n'
prefix=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
struct device {void *priv;}; struct gnss_device {int x;};
struct sk_buff {int len,id;}; struct wwan_port {int type,rxq,waitqueue;struct gnss_device *gnss;};
struct mhi_controller;
struct mhi_device {struct device dev;struct mhi_controller *mhi_cntrl;int dl_chan,ul_chan;}; struct mhi_result {void *buf_addr;int transaction_status,bytes_xferd;};
struct mhi_controller {struct mhi_device *mhi_dev;};struct mhi_device_id {int driver_data;};
struct mhi_wwan_dev {struct wwan_port *wwan_port;struct mhi_device *mhi_dev;unsigned long flags;int rx_budget,rx_refill,tx_lock,rx_lock,mtu;};
enum {WWAN_PORT_AT,WWAN_PORT_NMEA};
static struct mhi_wwan_dev context;static int consumed[16],freed[16],gnss_bytes,regular_bytes,tx_enabled,locked,full,prepare_error,inline_dl;
static int probe_alloc_fail,probe_port_fail,probe_freed,probe_opened,wwan_pops;
static struct gnss_device probe_gnss;static struct wwan_port probe_port;
#define READ_ONCE(v) (v)
#define cmpxchg(p,o,n) __sync_val_compare_and_swap(p,o,n)
#define IS_ENABLED(v) 1
#define MHI_WWAN_DL_CAP 0
#define MHI_WWAN_RX_REFILL 1
#define MHI_WWAN_UL_CAP 2
#define MHI_WWAN_MAX_MTU 1500
#define GFP_KERNEL 0
#define INIT_WORK(p,f) ((void)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define DMA_FROM_DEVICE 0
#define DMA_TO_DEVICE 1
#define dev_dbg(...) ((void)0)
static void *dev_get_drvdata(struct device *d){return d->priv;}
static void dev_set_drvdata(struct device *d,void *p){d->priv=p;}
static void *kzalloc(size_t n,int flags){if(probe_alloc_fail)return NULL;assert(n==sizeof(context));memset(&context,0,sizeof(context));return &context;}
static void kfree(void *p){assert(p==&context);probe_freed++;}
static void spin_lock_init(int *p){*p=0;}
static int mhi_wwan_ctrl_start(struct wwan_port *port);
static struct wwan_port *wwan_create_port(struct device *parent,int type,const void *ops,void *caps,void *data){
 if(probe_port_fail)return (void *)(intptr_t)-EIO;
 assert(data==&context&&context.mhi_dev->dev.priv==&context);
 probe_port.type=type;probe_port.gnss=&probe_gnss;
 assert(!context.wwan_port);probe_opened++;assert(!mhi_wwan_ctrl_start(&probe_port));return &probe_port;
}
static void *wwan_port_get_drvdata(struct wwan_port *p){return &context;}
static void consume_skb(struct sk_buff *s){assert(!consumed[s->id]&&!freed[s->id]);consumed[s->id]++;}
static void kfree_skb(struct sk_buff *s){assert(!consumed[s->id]&&!freed[s->id]);freed[s->id]++;}
static void skb_put(struct sk_buff *s,int n){s->len+=n;}
static void gnss_insert_raw(struct gnss_device *g,void *data,int n){assert(g);gnss_bytes+=n;}
static void skb_queue_tail(int *q,struct sk_buff *s){regular_bytes+=s->len;consume_skb(s);}
static void wake_up_interruptible(int *w){(void)w;}
static void spin_lock_bh(int *l){assert(!locked);locked=1;}
static void spin_unlock_bh(int *l){assert(locked);locked=0;}
static int mhi_queue_is_full(struct mhi_device *d,int dir){return full;}
static void wwan_port_txon(struct wwan_port *p){assert(p==context.wwan_port&&p);tx_enabled++;}
static int mhi_prepare_for_transfer(struct mhi_device *d){return prepare_error;}
static int mhi_get_free_desc_count(struct mhi_device *d,int dir){return 8;}
static int test_bit(int b,unsigned long *f){return *f&(1UL<<b);}
static void set_bit(int b,unsigned long *f){*f|=1UL<<b;}
static void mhi_wwan_ctrl_refill_work(int *work);
'''
# data is an inline stub only; its bytes are irrelevant to the transport count.
prefix=prefix.replace('struct sk_buff {int len,id;}', 'struct sk_buff {int len,id;char data[16];}')
code=fn(core,'wwan_port_rx')+fn(ctrl,'mhi_ul_xfer_cb')+fn(ctrl,'mhi_dl_xfer_cb')+fn(ctrl,'mhi_wwan_ctrl_start')+fn(ctrl,'mhi_wwan_ctrl_probe')
suffix=r'''
static void mhi_wwan_ctrl_refill_work(int *work){
 if(inline_dl){inline_dl=0;struct sk_buff s={.id=1};struct mhi_result r={.buf_addr=&s,.bytes_xferd=3};
 mhi_dl_xfer_cb(context.mhi_dev,&r);assert(consumed[1]==1&&!freed[1]);}
}
int main(void){
 struct mhi_device d={.dev={&context}};struct gnss_device g={0};struct wwan_port p={.type=WWAN_PORT_NMEA,.gnss=&g};
 context.mhi_dev=&d;context.flags=1;inline_dl=1;
 assert(!mhi_wwan_ctrl_start(&p));assert(context.wwan_port==&p&&gnss_bytes==3&&consumed[1]==1);
 puts("PASS early start publishes before bounded inline actual DL and actual GNSS RX");
 struct sk_buff s2={.id=2};struct mhi_result r={.buf_addr=&s2,.bytes_xferd=4,.transaction_status=-EOVERFLOW};
 mhi_dl_xfer_cb(&d,&r);assert(consumed[2]==1&&gnss_bytes==7);
 struct sk_buff s3={.id=3};r.buf_addr=&s3;r.transaction_status=-ENOTCONN;mhi_dl_xfer_cb(&d,&r);
 assert(freed[3]==1&&!consumed[3]&&gnss_bytes==7);
 p.type=WWAN_PORT_AT;struct sk_buff s4={.id=4};r.buf_addr=&s4;r.transaction_status=0;r.bytes_xferd=5;
 mhi_dl_xfer_cb(&d,&r);assert(consumed[4]==1&&regular_bytes==5&&gnss_bytes==7);
 puts("PASS overflow delivery, terminal error freeing and unchanged regular RX route");
 struct sk_buff s5={.id=5};r.buf_addr=&s5;assert(!locked);mhi_ul_xfer_cb(&d,&r);
 assert(consumed[5]==1&&tx_enabled==1&&!locked);
 full=1;struct sk_buff s6={.id=6};r.buf_addr=&s6;mhi_ul_xfer_cb(&d,&r);
 assert(consumed[6]==1&&tx_enabled==1&&!locked);
 puts("PASS actual UL callback after submission lock release consumes once and obeys queue fullness");
 memset(consumed,0,sizeof(consumed));memset(freed,0,sizeof(freed));gnss_bytes=0;
 struct mhi_controller cntrl={.mhi_dev=&d};d.mhi_cntrl=&cntrl;d.dl_chan=d.ul_chan=1;
 struct mhi_device_id id={.driver_data=WWAN_PORT_NMEA};inline_dl=1;
 assert(!mhi_wwan_ctrl_probe(&d,&id));assert(probe_opened==1&&context.wwan_port==&probe_port&&gnss_bytes==3&&consumed[1]==1);
 puts("PASS actual probe paused inside port publication permits early open and actual DL/WWAN/GNSS delivery");
 probe_alloc_fail=1;assert(mhi_wwan_ctrl_probe(&d,&id)==-ENOMEM&&probe_opened==1&&!probe_freed);
 probe_alloc_fail=0;probe_port_fail=1;assert(mhi_wwan_ctrl_probe(&d,&id)==-EIO&&probe_freed==1&&probe_opened==1);
 puts("PASS actual probe allocation and ordinary port-creation failure unwind");
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    p=pathlib.Path(tmp);(p/'cb.c').write_text(prefix+code+suffix)
    subprocess.run(['gcc','-Werror',str(p/'cb.c'),'-o',str(p/'cb')],check=True)
    subprocess.run([str(p/'cb')],check=True)
