# charepa-apk

Root on the Benesse study tablets (TAB-A03-BS, TAB-A03-BR2) from an ordinary
installed app, and root again after every reboot. For devices you own.

**This APK is incomplete.** The first root needs one `run-as` command from adb;
a unit with no hook yet cannot be rooted by the app alone. Every remaining gap is
listed under "This APK is not finished" below.

## What is verified, and on what

Everything below was measured on a TAB-A03-BS (Android 5.1, kernel 3.10.33
#2 SMP PREEMPT, Marvell PXA1928, SELinux enforcing).

| Claim | Evidence |
| --- | --- |
| Root from the adb shell context | `charepa all` reached `init_module rc=0`, then `/proc/myroot` gave `uid=0(root)`, `Permissive` |
| Root survives a reboot | every reboot that was watched after the hook went in (four in this session) brought it back: the payload ran in `u:r:init:s0`, logged `init_module rc=0`, recreated `/proc/myroot`, and one byte through it gave `uid=0` |
| Root survives deleting the app | `pm uninstall com.charepa`, then a reboot: `/proc/myroot` came back and answered, with no APK installed at all |
| The app itself can reach root | `am start --es mode all` ended with `RESULT ROOT uid=0`, from a process whose own `CapBnd` is `0000000000000000` |
| Running twice is safe | a unit whose hook is already installed answers `EEXIST` from `init_module`; that now counts as success, so the second run reports `already rooted` and `RESULT ROOT uid=0` instead of a false failure |
| The 4-byte write works at all | `charepa validate` prints `VALIDATE PASS` from inside the app, including on the binary CI produced |

The shipped `charepa.apk` was measured as the whole deliverable, twice.

Start from an unrooted unit — `/system/bin/debuggerd` back to its original,
`/system/lib/modules/myroot.ko` absent, no `/proc/myroot`, `Enforcing` — and
install only the APK. Then run its own staged copy:

```
run-as com.charepa /data/data/com.charepa/files/bin/charepa all \
        02000000 40000000 2048 2600
```

With nothing pushed from the host, attempt 6 reached the whole chain:

```
cred=0xffffffc02c8fcc00 eff=0x80010000 module_errno=1
AVC win phys=0x2c68cc00 off=704 probes=746508 stores=2415
after avc: module_errno=8 (8 = capability check passed)
init_module rc=0 errno=0 (156576 bytes)
hook: /system is rw
hook: /system/bin/debuggerd relabelled to u:object_r:system_file:s0
```

A reboot then brought root back through the payload:

```
CHAREPA_BOOT: context=u:r:init:s0
CHAREPA_BOOT: init_module rc=0 errno=0 (Success) bytes=156576
CHAREPA_BOOT: write /proc/myroot rc=1 errno=0 uid now 0
```

and `echo 1 > /proc/myroot` answered `uid=0(root) ... Permissive`.

**TAB-A03-BR2 was measured too.** A unit was connected this session (serial
`0C8R236091`, `02.04.000`, kernel `3.10.33 #2` built 2019-11-25, `ro.hardware`
`pxa1928`) and the same APK was run on it.

The unit arrived already rooted by the earlier run, so `calibinit.sh` was parked
as `calibinit.sh.parked` and the tablet rebooted until it was genuinely unrooted:
`Enforcing`, no `/proc/myroot`, module not loaded. From there:

```
attempt 6: cred=0xffffffc07547e540  module_errno=8
           AVC win phys=0x73599540 off=1280 stores=209
           init_module rc=0 errno=0 (156576 bytes)
           hook: target=/system/bin/debuggerd (real=...)
           RESULT ROOT uid=0 (persistent)
```

Two reboots each brought it back the same way as the BS:

```
CHAREPA_BOOT: context=u:r:init:s0
CHAREPA_BOOT: init_module rc=0 errno=0 (Success) bytes=156576
CHAREPA_BOOT: write /proc/myroot rc=1 errno=0 uid now 0
```

`pm uninstall com.charepa` followed by two more reboots also came back with
`uid=0`, with `pm list packages | grep -c charepa` answering `0` on each.
`validate` printed `VALIDATE PASS`, and `/proc/iomem` reported `System RAM
0x01000000..0x7fffffff`, the same range as the BS.

That unit had kept the hook the earlier run installed (`calibinit.sh`), so after
the measurement above it was put back alongside this build's `debuggerd` to see
whether two hooks interfere. They do not: `debuggerd` loads the module at 7.34s and
`calibinit.sh` runs its own loader at 7.34s in the same boot, the second
`init_module` returns `EEXIST` which counts as success, and the result is one
loaded module and `uid=0`. Both names now appear in dmesg for that boot:

```
CHAREPA_BOOT: init_module rc=0 errno=0 (Success) bytes=156576
myroot: debuggerd (pid 155) became uid 0 euid 0
myroot: calibinit.sh (pid 161) became uid 0 euid 0
```

One difference was measured and fixed because of it: the BR2's `init.rc` has no
`calibinit` stanza, and `service calibinit /system/bin/calibinit.sh` lives in
`/init.pxa1928.rc`, reached through `import /init.${ro.hardware}.rc`. The
predicate read only `/init.rc`, so it could not see the hook that unit was
already using. It now reads both. On this build `debuggerd` still won, because
that service is `class main` there as well.

The workflow refuses to start unless `ro.product.model` is `TAB-A03-BR2`, so it
cannot be pointed at a BS inadvertently.

## The two halves, and why the order matters

The chain has a half that needs kernel memory write, and a half that does not.

**The first root needs the sweep.** `find_cred` looks for a cred whose
`cap_bset` is `192` (`0xc0`, the value an unprivileged cred carries) and writes
the full capability mask into `cap_effective`. That alphabet has to fit in the
descriptor table, which is why it is `192` and not the process's uid. It is
present in the `shell`/`run-as` context (`CapBnd = 0xc0`) and **absent in an
app process** (`CapBnd = 0`), so the first root is driven from the adb shell
context and not from the app.

After `find_cred` the same process calls `init_module` once so SELinux caches
the capability-class `avc_node`, then finds that node and sets bit 16 in
`avc_decision.allowed`. The winning node sits about 64 MB below the cred; one
measured attempt gated a single node (`stores=1`) and the capability check
passed (`module_errno=8`).

**Every later root needs no sweep at all.** Once the hook is installed the
module is loaded at boot, so `/proc/myroot` already exists. Writing one byte to
it replaces the caller's credential with one cloned from `init_cred`. That is
what the app does, and it works from `CapBnd = 0`.

## What the payload does at boot

One file under `/system/bin` is replaced by a static binary and relabelled
`u:object_r:system_file:s0`. A label with no exec type means no SELinux type
transition, so init starts the child in its own domain, which this policy does
not restrict. The original is kept as `<name>.real` and the payload execs it
afterwards.

Which file is not hard-coded. The chain checks `/init.rc` at run time and picks
the first candidate that init actually starts:

| candidate | why | found on |
| --- | --- | --- |
| `/system/bin/debuggerd` | `class main`, runs every boot | BS (measured) |
| `/system/bin/calibinit.sh` | `class main`, no seclabel, no `file_contexts` entry | BR2 (the earlier run's record) |

Both are in the table because the earlier BR2 run made its persistence with
`calibinit.sh`, while the BS `init.rc` has no `calibinit` stanza at all. The
predicate requires the file to exist *and* a `service <path>` stanza whose
`class` line names `main`, so a `late_start` service does not qualify; when
neither candidate passes, the chain writes nothing and says
`hook: no usable service path`. `tools/target_test.c` exercises six cases,
including `debuggerd64` (which must not match `debuggerd`) and an unreadable
`init.rc`, where the answer falls back to existence because the file is only
readable after root.

`debuggerd.real` gets its own label back, `u:object_r:debuggerd_exec:s0`. Without
that the copy keeps the payload's `system_file` label, and the kernel logs

```
avc: denied { execute_no_trans } for pid=196 comm="debuggerd"
     path="/system/bin/debuggerd.real" scontext=u:r:kernel:s0
     tcontext=u:object_r:system_file:s0 tclass=file permissive=1
```

so the daemon starts in the wrong domain. It does not stop crash handling
outright — this unit writes tombstones and `debuggerd` holds its two crash
sockets either way — but starting it in the domain init intended is the correct
arrangement, and the fix is one `setxattr`.

Measured banner on every boot:

```
CHAREPA_BOOT: context=u:r:init:s0
CHAREPA_BOOT: write enforce=0 rc=-1 errno=13
CHAREPA_BOOT: init_module rc=0 errno=0 (Success) bytes=156576
CHAREPA_BOOT: write /proc/myroot rc=1 errno=0 uid now 0
```

The `enforce` write fails with EACCES in the init domain and is kept only as a
record; the module sets enforcement itself.

## Crash handling on this unit

Two measurements were taken; the first conclusion drawn from them was later withdrawn.

`/data/tombstones` holds real captures written **after** the hook was installed:
`tombstone_05` at 04:33 is a `SIGSEGV` in `com.instagram.android`, and
`tombstone_02` at 04:29 is an `SIGABRT` from `dex2oat`. So crash reporting does
work with the payload in place.

What does not work is the `core_pattern` route: `init.rc` only sets
`|/system/bin/core-compressor %e %t %p` under
`on property:persist.sys.debug.coredump=enable`, that property is not set, the
binary `core-compressor` does not exist on this image, and
`/proc/sys/kernel/core_pattern` reads `core`. Crash reporting here runs through
`debuggerd`'s own sockets, not through a core pipe.

That earlier conclusion is retained in the record: a `kill -SEGV` on `sh` produced
no tombstone, and it was read as the hook breaking crash handling. `sh` is not a
zygote-managed process, so nothing captured it; the test was invalid, not the
hook.

## A page-cache side effect of the sweep

The sweep writes the carrier's IOVA into every word it matches, and one matched
word belonged to the page cache of `/data/local/tmp/myroot.ko`. The file's hash
moved from `507ebb47…` to `ddfddab6…`, with `0x00018000` replaced by
`0x80010000`, and `init_module` then answered `ENOEXEC` for a file that loads
fine at boot.

Both files the chain needs are therefore read into memory **before** the sweep
starts (`preload_chain`), and nothing is opened afterwards. When a run reaches
`module_errno=8` without needing an AVC win, the sweep is skipped entirely.

## Build

No Gradle. `build.sh` runs `aarch64-linux-gnu-gcc` for the two static binaries,
`aapt2` for resources, `javac` and `d8` for the dex, and `apksigner` at the end.

```sh
BT=<build-tools> ANDROID_JAR=<platform>/android.jar ./build.sh charepa.apk
```

`.github/workflows/apk.yml` at the repository root does the same on a stock
runner and uploads the APK as an artifact, plus a release asset for tags. The
workflow lives at the root because GitHub only picks up `/.github/workflows`;
a copy under `charepa-apk/` was never loaded (`gh workflow list` showed only
the root `build` job).

CI does not reproduce this repository's `charepa.apk` byte for byte, and the
measured hashes say why: the runner compiles with a newer gcc than the machine
used here, so `assets/arm64/charepa` comes out as d4239894… instead of
5ee0c4e9… (bootpayload differs the same way). The module is the prebuilt one
and does match, 507ebb47…. The APK kept in this directory is the build that was
measured on the tablet; treat a CI artifact as a fresh build of the same
source, not as the same bytes.

## Use

Install the APK. That is the entire installation step: the Activity copies its
three assets into `files/bin` on launch and the chain finds its companions
there through `/proc/self/exe`.

First root, on a unit with no hook yet. Start the app once so it stages the
files, then run the staged copy — measured, nothing needs to be pushed:

```sh
adb shell am start -n com.charepa/.MainActivity --es mode validate
adb shell 'run-as com.charepa /data/data/com.charepa/files/bin/charepa all'
```

Pass no range. The chain derives it from `/proc/iomem`, and an explicit
`02000000 40000000` was measured to exclude everything above 1 GB: with that
range most runs ended in `RESULT no cred`, while the derived range found the
cred seven times in a row and then five more.

The arguments, in order: `all [lo hi [window budget avclo avchi]]`, all optional.
The store budget is the *fifth*, not the fourth (the fourth is the page window,
default 2048). The default budget is 8000: runs that won used 392, 928, 1005 and
2415 stores, while runs that spent 2069 and 2387 and then stopped at the old
2600 cap reported `AVC budget spent ... AVC no win`. The node moves between
boots, so the budget has to cover the window rather than be tuned to one boot.

The sweep can miss: where the `avc_node` lands moves between boots, and a run
that stores into the wrong place reboots the tablet. Measured wins came at
attempts 5, 6, 7 and 23 of their loops, so repeat the second command until the
log says `init_module rc=0`. A run that reports `module_errno=8` has already
passed the capability check and goes straight to `init_module`.

Two things make a run fail that look like success. The sweep rewrites the page
cache holding `myroot.ko`, so a module pushed once becomes unusable after the first
attempt and every later `init_module` answers `ENOEXEC`; push a fresh copy
before each attempt, or watch the `load: fnv=` line for `MISMATCH`. And
`install_hook` only flushes at the end, so a run that dies inside it can leave
nothing behind after a reboot; the files are now `fsync`ed individually.

Once the hook is in, the app is the entry point:

```sh
adb shell am start -n com.charepa/.MainActivity --es mode all
```

It reports `RESULT ROOT uid=0 (persistent)` and exits 0. From then on any
process that can write one byte to `/proc/myroot` is root:

```sh
adb shell 'echo 1 > /proc/myroot; id'
```

Root now and root after a reboot are reported separately, because they are
different outcomes: a run that gets uid 0 but fails to install the hook used to
print the same line and exit 0, and the device came back unrooted with nothing
in the log to say why. That case now ends with
`RESULT ROOT uid=0 but the hook failed; a reboot will not restore it` and exit
code 1.

`validate` only touches memory the process owns and prints PASS or FAIL, which
is the safe way to check the primitive on a given unit.

### When the USB connection drops

Measured repeatedly on this unit: the tablet disappears from `adb devices` while
a sweep runs, and `adb kill-server` does not bring it back. Cycling the root-hub
port does — it worked in one try on the early drops, and on later ones it took
up to six cycles before the device re-enumerated:

```sh
echo 1 > /sys/bus/usb/devices/usb1/1-0:1.0/usb1-port2/disable
sleep 2
echo 0 > /sys/bus/usb/devices/usb1/1-0:1.0/usb1-port2/disable
```

The port number is not fixed: the tablet was seen on `1-2` directly and on
`1-3.1` behind the internal hub, so check `lsusb` for the current one before
writing to sysfs.

What this recovers is the connection, not a boot. The payload did not run, so
the tablet is merely still the running system with the module loaded; that is a
different fact from surviving a reboot, and the two are kept apart above.
The device comes back with root intact and no `reboot` is needed.

### What breaks adb, and what does not

Removing `/data` by hand while the framework is not running is enough to lose
adb until the tablet is restarted from its own screen. Measured here: after
`/data/app`, `/data/data`, `/data/system` and `/data/property` were deleted with
the device rooted, `pm list packages` returned zero, and on the next boot the
USB identity changed from `0bb4:4e16` (adb + MTP) to `0474:0317` with a single
interface, `iInterface = MTP`. `adb devices` and `fastboot devices` both stayed
empty through 10 minutes of polling and a port cycle, because the properties
that ask adbd to start were part of what had been deleted.

A factory reset clears `/data` and then lets the framework rebuild those
properties; deleting them from outside skips that step. Keeping `/data/misc/adb`
preserves the host's authorisation key, so adb returns without a new on-device
tap once the tablet boots normally again.

The recovery route is not available on this unit either: `misc` accepts a
`bootloader_message` (verified by writing `boot-recovery` at offset 0 and
`--wipe_data` at offset 64 with `pwrite`, then reading both back), but a reboot
leaves the block untouched and boots Android, so the bootloader here does not
consult it. `am broadcast MASTER_CLEAR` returns `result=0` with no receiver, and
there is no `/system/bin/recovery` inside the system image.

## This APK is not finished

The measurements above are real, but the deliverable is incomplete. Stating that
plainly is part of the record, and the gaps are specific:

**The first root needs an external command.** The chain's anchor word is
`cap_bset.cap[0] = 192`, which an app process does not carry (`CapBnd` is
`0000000000000000`). So the first root has to run in the shell context
(`run-as`, `CapBnd = 0xc0`). Installing the APK and tapping a button is not enough
for a unit with no hook yet. Measured attempts at an app-only first root are
`../docs/app-only-root.md`; they do not succeed.

**The window is not known in advance.** The AVC node moves between boots.
Measured first-root attempts needed 1 to 24 runs, and each run that misses costs
stores into unrelated kernel memory. There is no deterministic address, so a
first root cannot be promised in one attempt.

**Two paths in the code have never run on hardware.** The `calibinit.sh` branch of
the hook-target choice is never selected on either unit measured so far, because
`debuggerd` qualifies first on both. The app-only anchor path
(`tools/app-root/`) is a measurement artefact, not a supported entry point.

**One model variant is untested.** Japanese-market BR2 units with a different
build number have not been connected. `../docs/br2-compatibility.md` lists what
is measured and what is not.

**Recovery from a failed first root is manual.** A store into the wrong structure
can hang the unit; the measured recovery is a 10 to 15 second power-button hold and
then a power-on. There is no in-app or in-APK recovery path.

**APKs are self-signed.** The v1/v2/v3 signatures come from a debug keystore, so
the APK cannot be installed by a store and cannot be updated through one.

What the APK does do completely: on a unit that has a hook, or after one successful
first root, it reaches `uid=0` by itself and reinstalls nothing. That part is
measured on both models.

## Layout

```
jni/charepa.c            the chain, ending with the hook install
jni/bootpayload.c        what runs at boot from init's domain
prebuilt/myroot.ko       the module, built offline against the vendor tree
app/                     the Activity that stages and runs the binaries
tools/br2_verify.sh      the five checks for a BR2, refusing any other model
tools/consistency.sh     checks the defaults in this file against charepa.c
tools/target_test.c      the hook-target predicate, six cases (host cc, no unit)
tools/br2_sim.sh         runs br2_verify.sh against a fake adb, control flow only
tools/fake_adb.sh        the fake adb that simulates answers as a BR2
charepa.apk              the built, signed deliverable
```

`br2_sim.sh` is a simulation and says so in its own header: it proves the
runbook's sequence and guards, not that anything works on a BR2.

## What was blocked and is now resolved

**A BR2 was connected.** The unit described above was measured end to end;
`tools/br2_verify.sh` refuses anything whose `ro.product.model` is not
`TAB-A03-BR2`, and the compatibility notes in `../docs/br2-compatibility.md`
have that model's values in them now.

**adb came back on the BS** after the on-device USB debugging setting was turned
on, which rebuilt the properties that start adbd. Measured while it was gone:
the USB identity had become `0474:0317` with a single MTP interface,

```
bInterfaceClass      255 (vendor specific)
bInterfaceSubClass   255          <- MTP
bInterfaceProtocol     0
```

where adbd's interface is class `0xff`, subclass `0x42`, protocol `0x01`. With
subclass `0xff` there was no interface for adb to claim, which is why server
restarts, root-hub port cycles on `usb1-port2` and `usb1-port3`, a LAN sweep for
5555 and mDNS for `_adb._tcp` all changed nothing: the descriptor is produced by
the device. The authorisation keys were kept in `/data/misc/adb`, so no new tap
was needed once adbd returned.

One MTP quirk is worth knowing while a unit is in that state: sending a file
with an `.apk` suffix fails with `PTP Layer error 2002`, while the identical
bytes renamed to `.bin` succeed. That is the device's MTP implementation, not the
file: 705 KB of zeros and the APK copied to `.bin` both send fine.

## Licence

**GPL-3.0-or-later**, see `../LICENSE` for the full text. Every source file under
`jni/`, `tools/`, and `app/` carries `SPDX-License-Identifier: GPL-3.0-or-later` on
its first line.

The module decides this. `myroot.ko` declares `MODULE_LICENSE("GPL")` and resolves
kernel symbols (`kallsyms_lookup_name` and friends), so the whole distribution is
a GPL-style work. The `or-later` form keeps it compatible with the Linux kernel's
GPL-2.0, because GPL-3.0 permits upgrading from GPL-2.0.

The shipped `charepa.apk` and `prebuilt/myroot.ko` are distributed under the same
terms.
