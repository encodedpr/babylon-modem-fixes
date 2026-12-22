"""Captured WWAN parent-removal contract; models devices, not kernel races."""
import pathlib, re, subprocess, sys, tempfile

source = pathlib.Path(sys.argv[1]).read_text()
start = source.index('static void wwan_remove_dev(')
end = source.index('\n/* ------- WWAN port management', start)
function = source[start:end]
prefix = r'''
#include <stdbool.h>
#include <stdio.h>
struct device { int x; };
struct wwan_device { struct device dev; int refcount; void *ops; void *debugfs_dir; };
static int wwan_register_lock, regular_children, all_children, unregisters, put_count;
static struct device child;
#define CONFIG_WWAN_DEBUGFS 1
#define WARN_ON(v) (v)
static void mutex_lock(int *p) { (void)p; }
static void mutex_unlock(int *p) { (void)p; }
static int is_wwan_child(struct device *p, void *d) { (void)p; (void)d; return 1; }
static int device_for_each_child(struct device *p, void *d, int (*f)(struct device *,void *)) { (void)p; (void)d; (void)f; return regular_children; }
static struct device *device_find_any_child(struct device *p) { (void)p; return all_children ? &child : 0; }
static void put_device(struct device *p) { if (p) put_count++; }
static void device_unregister(struct device *p) { (void)p; unregisters++; }
static void debugfs_remove_recursive(void *p) { (void)p; }
'''
suffix = r'''
static int check(const char *name, int owners, int regular, int other, int expected) {
 struct wwan_device d={.refcount=owners}; regular_children=regular; all_children=regular+other; unregisters=put_count=0;
 wwan_remove_dev(&d); int bad=unregisters!=expected;
 printf("%s %s\n",bad?"FAIL":"PASS",name); return bad;
}
int main(void) {
 int bad=0;
 bad+=check("GNSS child retains shared parent",2,0,1,0);
 bad+=check("last owner unregisters empty parent",1,0,0,1);
 bad+=check("regular child retains shared parent",2,1,0,0);
 return bad?1:0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    p=pathlib.Path(temp); (p/'parent.c').write_text(prefix+function+suffix)
    subprocess.run(['gcc','-Werror',str(p/'parent.c'),'-o',str(p/'parent')],check=True)
    result=subprocess.run([str(p/'parent')])
    raise SystemExit(result.returncode)
