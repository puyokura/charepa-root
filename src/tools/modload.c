/* insmod is a toolbox symlink and toolbox is broken on this build, so the boot hook
 * cannot rely on it. This is a static loader: it calls init_module directly. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/syscall.h>
#include <sys/stat.h>
int main(int argc, char **argv){
    const char *path = argc > 1 ? argv[1] : "/system/lib/modules/myroot.ko";
    FILE *o = fopen("/data/local/tmp/modload.txt","w");
    if (!o) o = stdout;
    fprintf(o,"uid=%d euid=%d\n", getuid(), geteuid());
    fprintf(o,"loading %s\n", path);
    int f = open(path, O_RDONLY);
    if (f < 0){ fprintf(o,"open: %s\n", strerror(errno)); fclose(o); return 1; }
    struct stat st;
    if (fstat(f, &st) != 0){ fprintf(o,"fstat: %s\n", strerror(errno)); close(f); fclose(o); return 1; }
    if (st.st_size <= 0){ fprintf(o,"invalid size: %lld\n", (long long)st.st_size); close(f); fclose(o); return 1; }
    char *buf = malloc((size_t)st.st_size);
    if (!buf){ fprintf(o,"malloc failed (%lld)\n", (long long)st.st_size); close(f); fclose(o); return 1; }
    ssize_t n = 0;
    while (n < st.st_size){
        ssize_t r = read(f, buf + n, (size_t)(st.st_size - n));
        if (r < 0){
            if (errno == EINTR) continue;
            fprintf(o,"read: %s\n", strerror(errno));
            free(buf); close(f); fclose(o); return 1;
        }
        if (r == 0) break;
        n += r;
    }
    close(f);
    fprintf(o,"read %zd/%lld bytes\n", n, (long long)st.st_size);
    if (n != st.st_size){ fprintf(o,"short read\n"); free(buf); fclose(o); return 1; }
    errno = 0;
    long rc = syscall(105, buf, (unsigned long)n, "");
    fprintf(o,"init_module rc=%ld errno=%d (%s)\n", rc, errno, strerror(errno));
    if (rc == 0){
        int p = open("/proc/myroot", O_WRONLY);
        if (p >= 0){ if (write(p,"1",1)==1) fprintf(o,"/proc/myroot ok, uid=%d\n", getuid()); close(p); }
        else fprintf(o,"/proc/myroot: %s\n", strerror(errno));
    }
    free(buf);
    fclose(o);
    return rc == 0 ? 0 : 1;
}
