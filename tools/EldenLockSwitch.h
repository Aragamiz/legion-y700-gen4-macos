// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

// EldenStatus and the power-key bridge's ctl run as the same Aqua user.
// Resolve the directory by uid, not TMPDIR (launchctl asuser + sudo can differ).
// Keep the descriptor until the *session* changes. SAC returning is too early.
// Never unlink the file: two contenders must always lock the same inode.
static inline int eldenTryLockSwitch(void) {
    char dir[PATH_MAX], path[PATH_MAX];
    size_t n = confstr(_CS_DARWIN_USER_TEMP_DIR, dir, sizeof(dir));
    if (n < 2 || n > sizeof(dir)) return -1;
    int len = snprintf(path, sizeof(path), "%s/org.elden.login-switch.lock", dir);
    if (len < 0 || (size_t)len >= sizeof(path)) return -1;
    int fd = open(path, O_CREAT | O_RDWR | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, 0600);
    if (fd < 0) return -1;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_uid != geteuid() ||
        st.st_nlink != 1 || (st.st_mode & 0077)) {
        close(fd);
        errno = EPERM;
        return -1;
    }
    if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
        int error = errno;
        close(fd);
        errno = error;
        return -1;
    }
    return fd;
}
