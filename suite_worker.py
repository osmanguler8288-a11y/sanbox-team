"""Linux x86_64 read-only test worker. No untrusted imports before confinement."""
import ctypes as c, os, sys, resource, platform
from pathlib import Path
if platform.machine()!='x86_64': raise SystemExit(90)
lib=c.CDLL(None,use_errno=True)
sec=c.CDLL('libseccomp.so.2')
ptr=c.c_void_p
sec.seccomp_init.restype=ptr
def check(n):
    if n<0: raise OSError(n,c.get_errno())
    return n
root=Path.cwd()
deps=Path(sys.argv[1]).resolve()
check(lib.prctl(38,1,0,0,0))
if lib.syscall(444,0,0,1)<4: raise SystemExit(91)
mask=c.c_uint64((1<<15)-1)
fd=check(lib.syscall(444,c.byref(mask),8,0))
class Rule(c.Structure):
    _pack_=1
    _fields_=[('rights',c.c_uint64),('parent',c.c_int)]
tmp=root/'.scratch';tmp.mkdir(exist_ok=True)
for path in [tmp,root,deps,Path('/usr/share/zoneinfo'),Path('/usr/lib/python3.12'),Path('/usr/lib/x86_64-linux-gnu'),Path('/dev/null')]:
    h=os.open(path,os.O_PATH)
    check(lib.syscall(445,fd,1,c.byref(Rule((2|4|8|16|32|128|256|16384) if path==tmp else (12 if path.is_dir() else 6),h)),0))
    os.close(h)
check(lib.syscall(446,fd,0))
os.close(fd)
for key,value in [(resource.RLIMIT_CPU,18),(resource.RLIMIT_AS,1000<<20),(resource.RLIMIT_NOFILE,64),(resource.RLIMIT_CORE,0),(resource.RLIMIT_FSIZE,524288)]:
    resource.setrlimit(key,(value,value))
ctx=ptr(sec.seccomp_init(0x50001))
if not ctx: raise SystemExit(92)
for call in """mkdir mkdirat unlink rmdir unlinkat socketpair epoll_create1 epoll_ctl epoll_wait epoll_pwait getsockname getsockopt setsockopt recvfrom sendto poll select pselect6 read write close openat newfstatat fstat statx lstat access faccessat faccessat2 getcwd chdir readlink readlinkat lseek getdents64 pread64 fcntl dup dup2 dup3 ioctl mmap munmap mprotect mremap madvise brk rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack clock_gettime clock_nanosleep gettimeofday time getrandom uname getpid getppid gettid getuid geteuid getgid getegid getgroups sched_getaffinity futex getrusage times sysinfo exit exit_group""".split():
    check(sec.seccomp_rule_add(ctx,0x7fff0000,check(sec.seccomp_syscall_resolve_name(call.encode())),0))
check(sec.seccomp_load(ctx))
import socket
for op in [lambda:open('/etc/passwd'),lambda:open('probe','w'),socket.socket,os.fork]:
    try: op()
    except PermissionError: continue
    raise RuntimeError('isolation failed')
if '--probe' in sys.argv:
    print('denied: external read, write, socket, fork')
    sys.exit()
import json
manifest=json.loads(sys.stdin.readline())
sys.path[:0]=[str(root/'src'),str(root/'lib'),str(root),str(deps/"extra"),str(deps)]
import pytest
class Reporter:
    def pytest_runtest_logreport(self,report):
        if report.when=="call" or report.failed:
            print(chr(10)+"NODE "+json.dumps([report.nodeid,report.outcome]),flush=True)
args=["-p","no:cacheprovider","-p","no:logging","-s","-q","--tb=short","--disable-warnings","-o","addopts=","--rootdir=.","--"]+manifest
sys.exit(pytest.main(args,plugins=[Reporter()]))
