"""Compile and execute the captured GNSS-disabled registration stub."""
import pathlib, subprocess, sys, tempfile
s=pathlib.Path(sys.argv[1]).read_text()
start=s.index('#else',s.index('static struct gnss_operations wwan_gnss_ops'))
end=s.index('#endif',start)
c='#include <assert.h>\n#include <errno.h>\nstruct wwan_port { int unused; };\n#define WARN_ON(x) ((void)(x))\n'
c+=s[start+len('#else'):end]
c+='int main(void) { struct wwan_port p={0}; assert(wwan_port_register_gnss(&p)==-EOPNOTSUPP); return 0; }\n'
with tempfile.TemporaryDirectory() as tmp:
    p=pathlib.Path(tmp);(p/'off.c').write_text(c)
    subprocess.run(['gcc','-Werror',str(p/'off.c'),'-o',str(p/'off')],check=True)
    subprocess.run([str(p/'off')],check=True)
print('PASS GNSS-disabled registration rejects without GNSS backend calls')
