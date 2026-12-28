// SPDX-License-Identifier: BSD-2-Clause-Patent
// One serialized owner of the privileged queue. Clients supply only matrix
// bytes. Enabling is volatile and succeeds only after a known-answer test.
#define ELDEN_NPU_RELEASE 1
#include "Transport.h"
#include "System.h"
#include "Wave.h"
#include "Dma.h"
#include <sys/poll.h>
#include <sys/file.h>
#include <sys/mount.h>
#include <csignal>
#include <algorithm>
#include <array>

namespace {
using namespace elden;
using Clock = std::chrono::steady_clock;
constexpr char control[] = "/var/run/elden-npu-control-v1.sock";
constexpr char marker[] = "/System/Library/Extensions/TurnipMetal.bundle/Contents/Resources/elden-npu-queue-v1";
constexpr unsigned method = ELDEN_PANEL_1024;
volatile sig_atomic_t stopping;
void stop(int) { stopping=1; }

bool authorized(int fd) {
    struct stat st{};
    uid_t uid;
    gid_t gid;
    return !getpeereid(fd,&uid,&gid) && !stat("/dev/console",&st) &&
           (uid==0 || (uid>=501 && uid==st.st_uid));
}

bool supported() {
    struct stat st{};
    // Rootless assembly can leave the builder UID on the read-only Project
    // volume. Never accept a marker from a writable volume.
    struct statfs fs{};
    if (lstat(marker,&st) || !S_ISREG(st.st_mode) || st.st_size!=2 || (st.st_mode&022) ||
        statfs(marker,&fs) || !(fs.f_flags&MNT_RDONLY)) return false;
    auto service=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("Sm8750Sensors"));
    if (!service) return false;
    bool ok=property(service,CFSTR(ELDEN_NPU_ABI),kCFBooleanTrue) && ready(service);
    IOObjectRelease(service);
    return ok;
}

int listenAt(const char *path) {
    auto addr=address();
    if (strlcpy(addr.sun_path,path,sizeof addr.sun_path)>=sizeof addr.sun_path) return -1;
    int fd=socket(AF_UNIX,SOCK_STREAM,0);
    if (fd<0) return -1;
    if (fcntl(fd,F_SETFL,O_NONBLOCK) || bind(fd,reinterpret_cast<sockaddr *>(&addr),sizeof addr) ||
        listen(fd,8) || chmod(path,0666)) {
        close(fd);
        unlink(path);
        return -1;
    }
    return fd;
}

int acceptPeer(int listener) {
    int fd=accept(listener,nullptr,nullptr);
    if (fd<0) return -1;
    if (!authorized(fd) || fcntl(fd,F_SETFL,0) || !setup(fd,0,125000)) {
        close(fd);
        return -1;
    }
    return fd;
}

struct Service {
    Dma dma;
    Retained retained{};
    struct Mapping {int peer=-1; Arena arena;};
    std::array<Mapping,8> mappings{};
    void forget(int fd) {
        if (retained.peer==fd) retained={};
        for (auto &m:mappings) if (m.peer==fd) {
            m.peer=-1;
            m.arena.clear();
        }
    }
    int listener=-1;
    // Persistent connections, one bounded operation per poll iteration.
    std::array<pollfd,10> sockets{};
    unsigned completed=0;
    bool failed=false;
    Clock::time_point idle{};
    Service() { for (auto &p:sockets) p={-1,POLLIN,0}; }
    bool execute() {
        uint64_t stats[ELDEN_QFIELDS]{};
        idle=Clock::now()+std::chrono::seconds(2);
        return dma.push(0) && dma.pop(stats) && stats[4];
    }
    bool test() {
        if (!dma.open(true)) return false;
        // A single nonzero dot product (2 * 3). Verify every output,
        // including the padded rows. Never count probes as client work.
        auto *p=reinterpret_cast<uint16_t *>(dma.payload());
        memset(p,0,ELDEN_DMA_INPUT);
        memset(dma.payload()+ELDEN_DMA_INPUT,0xff,ELDEN_DMA_BYTES-ELDEN_DMA_INPUT);
        p[0]=0x4000;
        p[512*1024]=0x4200;
        if (!execute()) return false;
        p+=ELDEN_DMA_INPUT/2;
        return *p==0x4600 && std::all_of(p+1,p+512*1024,[](uint16_t x){return !(x&0x7fff);});
    }
    void release() {
        retained={};
        if (dma.address && !dma.drain()) failed=true;
        // IOServiceClose idles the resident PD, zeroes the DMA arena and
        // drops the lease. DMA_STOP would consume the once-per-boot session.
        dma.close();
    }
    void disable() {
        if (listener>=0) unlink(socketPath);
        for (size_t i=1;i<sockets.size();++i) {
            if (sockets[i].fd>=0) {forget(sockets[i].fd);close(sockets[i].fd);}
            sockets[i]={-1,POLLIN,0};
        }
        listener=-1;
        release();
    }
    void command() {
        int fd=acceptPeer(sockets[0].fd);
        if (fd<0) return;
        char op=0;
        if (recv(fd,&op,1,0)==1 && (op=='?' || op=='0' || op=='1')) {
            if (op=='0') disable();
            bool available=supported();
            if (!available && listener>=0) disable();
            if (op=='1' && available && listener<0) {
                failed=false;
                if (test()) listener=listenAt(socketPath);
                if (listener<0) { failed=true; disable(); }
                sockets[1]={listener,POLLIN,0};
            }
            char reply[40];
            int n=snprintf(reply,sizeof reply,"%c %u\n",
                           listener>=0 ? '1' : !available ? 'X' : failed ? 'E' : '0', completed);
            (void)send(fd,reply,n,0);
        }
        close(fd);
    }
    bool calculate(int fd) {
        Request req{};
        if (!authorized(fd) || !transfer(fd,&req,sizeof req,false) ||
            (req.magic!=arenaMagic && req.magic!=waveMagic && (req.magic!=signature || req.method!=method))) return false;
        uint8_t *shared=nullptr;
        for (auto &m:mappings) if (m.peer==fd) shared=m.arena.bytes;
        if (req.magic==arenaMagic) {
            uid_t uid;
            gid_t gid;
            if (shared || req.method || getpeereid(fd,&uid,&gid)) return false;
            for (auto &m:mappings) if (m.peer<0) {
                if (!m.arena.receive(fd,uid)) return false;
                m.peer=fd;
                return transfer(fd,&req.magic,sizeof req.magic,true);
            }
            return false;
        }
        if (!dma.address && !dma.open(true)) { failed=true; return false; }
        idle=Clock::now()+std::chrono::seconds(2);
        if (req.magic==waveMagic) {
            bool ok=receiveWave(fd,req.method,dma,retained,completed,shared);
            // A disconnect after the first tile must not strand the other
            // slots, even if it happens during an OFF transition.
            if (!ok && dma.pending && !dma.drain()) failed=true;
            return ok;
        }
        retained={};
        if (!transfer(fd,dma.payload(),ELDEN_DMA_INPUT,false)) return false;
        const auto start=Clock::now();
        if (!execute()) { failed=true; return false; }
        unsigned us=unsigned(std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-start).count());
        Reply reply{signature,method,us,++completed};
        return transfer(fd,&reply,sizeof reply,true) &&
               transfer(fd,dma.payload()+ELDEN_DMA_INPUT,ELDEN_DMA_BYTES-ELDEN_DMA_INPUT,true);
    }
    int serve() {
        unlink(socketPath);
        unlink(control);
        sockets[0].fd=listenAt(control);
        if (sockets[0].fd<0) return 1;
        while (!stopping) {
            int n=poll(sockets.data(),sockets.size(),dma.address ? 500 : 1000);
            if (n<0 && errno!=EINTR) break;
            if (stopping || n<0) continue;
            if (dma.address && Clock::now()>=idle) release();
            if (failed && listener>=0) disable();
            if (sockets[0].revents&POLLIN) { command(); continue; }
            if (listener<0) continue;
            if (sockets[1].revents&POLLIN) {
                int fd=acceptPeer(listener);
                if (fd>=0) {
                    auto slot=std::find_if(sockets.begin()+2,sockets.end(),[](pollfd p){return p.fd<0;});
                    if (slot==sockets.end()) close(fd);
                    else *slot={fd,POLLIN,0};
                }
            }
            for (size_t i=2;i<sockets.size();++i) {
                auto &p=sockets[i];
                if (p.fd<0 || !p.revents) continue;
                if (!(p.revents&POLLIN) || !calculate(p.fd)) {
                    forget(p.fd);
                    close(p.fd);
                    p={-1,POLLIN,0};
                }
                if (failed) disable();
                // Rotate busy clients and check for OFF before every packet.
                std::rotate(sockets.begin()+i,sockets.begin()+i+1,sockets.end());
                break;
            }
        }
        disable();
        close(sockets[0].fd);
        unlink(control);
        return 0;
    }
};
}

int main(int argc,char **) {
    if (argc!=1 || geteuid()!=0) return 64;
    umask(0077);
    int lock=open("/var/run/elden-npud.lock",O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);
    if (lock<0 || flock(lock,LOCK_EX|LOCK_NB)) return 1;
    signal(SIGTERM,stop);
    signal(SIGINT,stop);
    Service service;
    return service.serve();
}
