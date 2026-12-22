"""Captured GNSS/WWAN operations with bounded ownership and failure fixtures."""
import pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1]).read_text()
def fn(name):
    import re
    match=re.search(r'^(?:static )?(?:int|void) '+name+r'\([^;]*?\)\n\{',s,re.M)
    assert match,name
    start=match.start(); pos=match.end(); depth=1
    while depth:
        depth+=(s[pos]=='{')-(s[pos]=='}');pos+=1
    return s[start:pos]+'\n'
prefix=r'''
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
typedef unsigned char u8;
struct device { int x; };
struct sk_buff { struct sk_buff *next,*frag_list; unsigned char data[256]; size_t len,data_len,truesize; };
struct wwan_port;
struct wwan_port_ops { int (*start)(struct wwan_port *); void (*stop)(struct wwan_port *); };
struct gnss_device { struct device dev; int type; void *priv; void *ops; };
struct gnss_operations { int (*open)(struct gnss_device *); void (*close)(struct gnss_device *); int (*write_raw)(struct gnss_device *,const unsigned char *,size_t); };
struct wwan_device { struct device dev; };
struct wwan_port { int type,start_count,ops_lock,rxq,waitqueue; const struct wwan_port_ops *ops; struct { struct device *parent; } dev; struct gnss_device *gnss; size_t frag_len,headroom_len; };
enum { WWAN_PORT_AT, WWAN_PORT_NMEA };
static struct wwan_device parent;
static int starts,stops,live,alloc_budget,tx_error,wait_error,rxbytes,consumed,regular,purges,removed,alloc_gnss_error,register_error,gnss_puts;
static struct gnss_device g;
#define GNSS_TYPE_NMEA 1
#define GFP_KERNEL 0
#define min(a,b) ((a)<(b)?(a):(b))
#define to_wwan_dev(d) (&parent)
#define gnss_get_drvdata(d) ((struct wwan_port *)(d)->priv)
#define gnss_set_drvdata(d,p) ((d)->priv=(p))
#define dev_info(...) ((void)0)
#define dev_name(...) "test"
#define skb_shinfo(s) (s)
static void mutex_lock(int *p) {(void)p;}
static void mutex_unlock(int *p) {(void)p;}
static struct sk_buff *alloc_skb(size_t n,int f) { if(!alloc_budget)return NULL; if(alloc_budget>0)alloc_budget--; live++; return calloc(1,sizeof(struct sk_buff)); }
static void skb_reserve(struct sk_buff *s,size_t n) {(void)s;(void)n;}
static void *skb_put(struct sk_buff *s,size_t n) {void *p=s->data+s->len;s->len+=n;return p;}
static void kfree_skb(struct sk_buff *s) {if(!s)return; kfree_skb(s->frag_list);kfree_skb(s->next);free(s);live--;}
static void consume_skb(struct sk_buff *s) {consumed++;kfree_skb(s);}
static int wwan_wait_tx(struct wwan_port *p,bool n) {return wait_error;}
static int wwan_port_op_tx(struct wwan_port *p,struct sk_buff *s,bool n) {if(!tx_error)kfree_skb(s);return tx_error;}
static void skb_queue_tail(int *q,struct sk_buff *s) {regular++;kfree_skb(s);}
static void wake_up_interruptible(int *q) {(void)q;}
static void skb_queue_purge(int *q) {purges++;}
static void gnss_insert_raw(struct gnss_device *d,void *buf,size_t n) {rxbytes+=n;}
static void dev_set_drvdata(void *d,void *p) {(void)d;(void)p;}
static void put_device(void *d) {(void)d;removed++;}
static void wwan_remove_dev(struct wwan_device *d) {(void)d;}
static void wwan_port_unregister_wwan(struct wwan_port *p) {(void)p;}
static struct gnss_device *gnss_allocate_device(struct device *d) {return alloc_gnss_error?NULL:&g;}
static int gnss_register_device(struct gnss_device *d) {return register_error;}
static void gnss_put_device(struct gnss_device *d) {gnss_puts++;}
static int wwan_port_op_start(struct wwan_port *p);
static void wwan_port_op_stop(struct wwan_port *p);
static void wwan_gnss_close(struct gnss_device *g);
static void gnss_deregister_device(struct gnss_device *d) {struct wwan_port *p=gnss_get_drvdata(d);if(p->start_count)wwan_gnss_close(d);}
static int start(struct wwan_port *p) {starts++;return 0;}
static void stop(struct wwan_port *p) {stops++;}
static const struct wwan_port_ops ops={start,stop};
'''
functions=''.join(fn(n) for n in ['wwan_port_op_start','wwan_port_op_stop','wwan_gnss_open','wwan_gnss_close','wwan_gnss_write'])
functions+=s[s.index('static struct gnss_operations wwan_gnss_ops'):s.index('#else',s.index('static struct gnss_operations wwan_gnss_ops'))]
functions+=fn('wwan_remove_port')+fn('wwan_port_rx')
suffix=r'''
int main(void) {
 struct wwan_port p={.type=WWAN_PORT_NMEA,.frag_len=4,.headroom_len=2,.ops=&ops}; p.dev.parent=&parent.dev; p.gnss=&g;g.priv=&p;
 assert(!wwan_gnss_open(&g));assert(!wwan_gnss_open(&g));assert(starts==1 && p.start_count==2);
 wwan_gnss_close(&g);assert(stops==0 && p.start_count==1);
 wwan_remove_port(&p);assert(stops==1 && p.start_count==0 && !p.ops && removed==1);
 assert(wwan_gnss_open(&g)==-ENODEV);printf("PASS open/remove/close balance and post-remove open rejection\n");
 p.ops=&ops;alloc_budget=-1;assert(wwan_gnss_write(&g,(void *)"123456789",9)==9 && !live);
 for(int n=0;n<3;n++){alloc_budget=n;assert(wwan_gnss_write(&g,(void *)"123456789",9)==-ENOMEM && !live);}
 alloc_budget=-1;tx_error=-EIO;assert(wwan_gnss_write(&g,(void *)"123456789",9)==-EIO && !live);
 wait_error=-ENODEV;assert(wwan_gnss_write(&g,(void *)"x",1)==-ENODEV && !live);wait_error=tx_error=0;
 printf("PASS fragmented writes, each allocation unwind and TX/wait failures\n");
 struct sk_buff *skb=alloc_skb(3,0);skb->len=3;wwan_port_rx(&p,skb);assert(rxbytes==3 && consumed==1 && !live);
 p.type=WWAN_PORT_AT;skb=alloc_skb(3,0);wwan_port_rx(&p,skb);assert(regular==1 && !live);p.type=WWAN_PORT_NMEA;
 printf("PASS GNSS RX consumes once and regular RX retains its queue route\n");
 gnss_puts=0;alloc_gnss_error=1;assert(wwan_port_register_gnss(&p)==-ENOMEM && !gnss_puts);
 alloc_gnss_error=0;register_error=-EIO;assert(wwan_port_register_gnss(&p)==-EIO && gnss_puts==1);
 register_error=0;assert(!wwan_port_register_gnss(&p));wwan_port_unregister_gnss(&p);assert(gnss_puts==2);
 printf("PASS GNSS allocation/registration failure and successful unregister ownership\n");
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    p=pathlib.Path(temp);(p/'io.c').write_text('#define IS_ENABLED(x) 1\n'+prefix+functions+suffix)
    subprocess.run(['gcc','-Werror',str(p/'io.c'),'-o',str(p/'io')],check=True)
    subprocess.run([str(p/'io')],check=True)
