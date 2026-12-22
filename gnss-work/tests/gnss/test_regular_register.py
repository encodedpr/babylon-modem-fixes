"""Capture regular registration, create/remove and destructor error unwinds."""
import pathlib,re,subprocess,sys,tempfile
s=pathlib.Path(sys.argv[1]).read_text()
def fn(name):
    m=re.search(r'^(?:static )?(?:int|void|struct wwan_port\s*\*)\s*'+name+r'\([^;]*?\)\n\{',s,re.M);assert m,name
    pos=m.end();depth=1
    while depth:depth+=(s[pos]=='{')-(s[pos]=='}');pos+=1
    return s[m.start():pos]+'\n'
prefix=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <errno.h>
struct device_type;
struct device {struct device *parent;const void *class;const struct device_type *type;int devt;void *priv;};
struct device_type {void (*release)(struct device *);};
struct wwan_port;struct wwan_port_ops {void (*stop)(struct wwan_port *);};
enum wwan_port_type {WWAN_PORT_AT,WWAN_PORT_NMEA,WWAN_PORT_MAX=WWAN_PORT_NMEA};
struct wwan_port {enum wwan_port_type type;const struct wwan_port_ops *ops;size_t frag_len,headroom_len;int ops_lock,data_lock,rxq,waitqueue,start_count;struct device dev;};
struct wwan_port_caps {size_t frag_len,headroom_len;};struct wwan_device {struct device dev;int id;};
static struct wwan_device parent;
static int wwan_class,wwan_register_lock,minors,wwan_major;
static struct {const char *devsuf;} wwan_port_types[]={{"at"},{"nmea"}};
static int parent_error,port_error,minor_error,name_error,add_error,owners,allocations,minor_live,minor_frees,add_calls,del_calls,mutexes;
#define GFP_KERNEL 0
#define WWAN_MAX_MINORS 32
#define MKDEV(a,b) (b)
#define MINOR(d) (d)
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define ERR_CAST(p) ((void *)(p))
#define to_wwan_dev(p) (&parent)
#define to_wwan_port(d) ((struct wwan_port *)((char *)(d)-offsetof(struct wwan_port,dev)))
#define dev_info(...) ((void)0)
#define dev_name(...) "test"
static void wwan_port_destroy(struct device *d);
static const struct device_type wwan_port_dev_type={wwan_port_destroy};
static void mutex_init(int *p){*p=1;mutexes++;}
static void mutex_destroy(int *p){assert(*p==1);*p=0;mutexes--;}
static void mutex_lock(int *p){(void)p;}
static void mutex_unlock(int *p){(void)p;}
static void *kzalloc(size_t n,int f){if(port_error)return NULL;allocations++;return calloc(1,n);}
static void kfree(void *p){assert(allocations>0);allocations--;free(p);}
static struct wwan_device *wwan_create_dev(struct device *p){if(parent_error)return ERR_PTR(parent_error);owners++;return &parent;}
static void wwan_remove_dev(struct wwan_device *p){assert(owners>0);owners--;}
static int ida_alloc_range(int *p,int a,int b,int f){if(minor_error)return minor_error;assert(!minor_live);minor_live=1;return 3;}
static void ida_free(int *p,int id){assert(id==3&&minor_live);minor_live=0;minor_frees++;}
static int __wwan_port_dev_assign_name(struct wwan_port *p,const char *fmt){return name_error;}
static int device_add(struct device *d){assert(d->class==&wwan_class);add_calls++;return add_error;}
static void device_del(struct device *d){del_calls++;}
static void device_initialize(struct device *d){assert(d->type==&wwan_port_dev_type);}
static void dev_set_drvdata(struct device *d,void *p){d->priv=p;}
static void put_device(struct device *d){d->type->release(d);}
static void skb_queue_head_init(int *p){*p=0;}
static void init_waitqueue_head(int *p){*p=0;}
static void skb_queue_purge(int *p){(void)p;}
static void wake_up_interruptible(int *p){(void)p;}
static int wwan_port_register_gnss(struct wwan_port *p){return -EOPNOTSUPP;}
static void wwan_port_unregister_gnss(struct wwan_port *p){assert(0);}
static void stop(struct wwan_port *p){assert(0);}
static const struct wwan_port_ops ops={stop};
'''
code=''.join(fn(n) for n in ['wwan_port_destroy','wwan_port_register_wwan','wwan_port_unregister_wwan','wwan_create_port','wwan_remove_port'])
suffix=r'''
static void clean(void){assert(!owners&&!allocations&&!minor_live&&!mutexes);}
static void reset(void){clean();parent_error=port_error=minor_error=name_error=add_error=minor_frees=add_calls=del_calls=0;}
static void failcase(const char *name,int expected,int frees,int adds){
 struct wwan_port *p=wwan_create_port(&parent.dev,WWAN_PORT_AT,&ops,NULL,NULL);
 assert(IS_ERR(p)&&PTR_ERR(p)==expected);clean();assert(minor_frees==frees&&add_calls==adds);printf("PASS %s\n",name);
}
int main(void){
 reset();parent_error=-ENODEV;failcase("parent allocation failure",-ENODEV,0,0);
 reset();port_error=1;failcase("port allocation failure releases parent",-ENOMEM,0,0);
 reset();minor_error=-ENOSPC;failcase("minor exhaustion releases port and parent",-ENOSPC,0,0);
 reset();name_error=-ENOMEM;failcase("name allocation failure frees minor once and skips add",-ENOMEM,1,0);
 reset();name_error=-ENFILE;failcase("name collision frees minor once and skips add",-ENFILE,1,0);
 reset();add_error=-EIO;failcase("device_add failure frees minor once and releases parent",-EIO,1,1);
 reset();struct wwan_port *p=wwan_create_port(&parent.dev,WWAN_PORT_AT,&ops,NULL,NULL);
 assert(!IS_ERR(p)&&owners==1&&allocations==1&&minor_live&&mutexes==2);wwan_remove_port(p);
 clean();assert(minor_frees==1&&add_calls==1&&del_calls==1);puts("PASS success/removal balances minor, device and parent");
 reset();p=wwan_create_port(&parent.dev,WWAN_PORT_AT,NULL,NULL,NULL);assert(IS_ERR(p)&&PTR_ERR(p)==-EINVAL);clean();
 puts("PASS invalid ops rejected before parent acquisition");return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    p=pathlib.Path(tmp);(p/'reg.c').write_text(prefix+code+suffix)
    subprocess.run(['gcc','-Werror',str(p/'reg.c'),'-o',str(p/'reg')],check=True)
    subprocess.run([str(p/'reg')],check=True)
