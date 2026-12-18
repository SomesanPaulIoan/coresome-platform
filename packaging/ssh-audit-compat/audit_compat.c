#define _GNU_SOURCE

#include <errno.h>

/*
 * Ubuntu's OpenSSH is compiled with Linux audit support. audit_session_open()
 * aborts an otherwise valid login when audit_open()/audit_log_acct_message()
 * cannot write because the container intentionally lacks CAP_AUDIT_WRITE.
 *
 * OpenSSH treats EPROTONOSUPPORT from audit_open() as "kernel audit support
 * unavailable" and allows the session to continue. This shim changes no
 * capability, LSM, seccomp, or namespace boundary. It only eliminates the
 * unusable audit-open attempt inside the trusted-internal container.
 */
int audit_open(void)
{
    errno = EPROTONOSUPPORT;
    return -1;
}
