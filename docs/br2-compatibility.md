# BR2 互換性：実測値と `src/` の前提

2026-11-03〜07 の全過程記録は **TAB-A03-BR2** で取得した。本節はその実測値と、
`src/tools/k178.c` が前提にしている固定値を対比する。2026-11-10 以降の検証で使った
BS（TAB-A03-BS）の値も併記する。APK 実装はリポジトリから削除済みなので扱わない。

## 実測した端末の値

```sh
# BR2（本文では ADB-SERIAL）
getprop ro.product.model     TAB-A03-BR2
getprop ro.build.display.id  02.04.000 release-keys
getprop ro.build.type        user
getprop ro.hardware          pxa1928
getprop ro.board.platform    mrvl
getprop ro.serialno          ADB-SERIAL
getprop ro.secure            1
getprop ro.debuggable        0
getprop ro.adb.secure        1
getenforce                   Enforcing（root 取得前）
/proc/version                Linux version 3.10.33 (builduser@BuildPC)
                             (gcc 4.9.x-google 20140827) #2 SMP PREEMPT
                             Mon Nov 25 22:24:06 JST 2019
/proc/cpuinfo                part 0xd03（Cortex-A53、ARMv8.0）
/proc/meminfo                MemTotal 1,973,852 kB
/proc/iomem                  System RAM 01000000-7fffffff
                             01080000-01ab7c63 Kernel code
                             01b4a000-01ce212f Kernel data
/sys/devices/system/cpu/online   0
/sys/devices/system/cpu/present  0-3
```

BS（TAB-A03-BS）の対応値は次のとおり。

| 項目 | BS | BR2 |
| --- | --- | --- |
| ビルド番号 | `01.14.000 release-keys` | `02.04.000 release-keys` |
| ビルド日時 | 2019-05-31 11:27:22 JST | 2019-11-25 21:32:55 JST |
| カーネルビルド日時 | 2019-05-31 12:17:57 JST | 2019-11-25 22:24:06 JST |
| `MemTotal` | 1,973,648 kB | 1,973,852 kB |
| フラッシュ | `mmcblk0` 15,388,672 ブロック | 15,267,840 ブロック |
| `System RAM` | `0x01000000`–`0x7fffffff` | 同左 |
| `System` 初期マウント | `ro` | `ro` |
| CPU online / present | `0` / `0-3` | `0` / `0-3` |

両機種で USB ID `0bb4:4e16`、Android 5.1（API 22）、カーネル `3.10.33 #2`、
`user` / `release-keys`、`ro.secure=1`、`ro.debuggable=0`、`ro.adb.secure=1` が一致する。
BS の `/init.rc` と `/init.pxa1928.rc` には `calibinit` の定義が無い。BR2 の
`/init.pxa1928.rc` には `service calibinit /system/bin/calibinit.sh`（`class main`、
`oneshot`）がある。

## `k178.c` が固定している値

`src/tools/k178.c` は実行時に `/proc/iomem` を読まない。`MEMSTART` は `0x01000000` 固定、
走査範囲は引数（既定 `0x4e000000`–`0x50000000`）と phase A の固定範囲
`0x02000000`–`0x7f000000` で決まる。

| 定数・式 | 値 | BR2 での結果 |
| --- | --- | --- |
| `PAGE_OFFSET_V` | `0xffffffc000000000` | 線形マップの計算が一致した |
| `MEMSTART` | `0x01000000` | 固定値のまま cred と AVC ノードを発見 |
| `PGSZ` | 4096 | ページ走査が一致 |
| `OBJSZ` | 192 | 192 バイト周期で cred 候補を検出 |
| `NSLOT` | 21（1 ページあたり） | 候補収集に使用 |
| `BASE_FD` / `NALPHA` | 2000 / 17 | fd 2000〜2016 に dma-buf を配置 |
| `ION_SLOT` | 3000 | `/dev/ion` を 3000 に退避 |
| `CLASS_FD` | 4 | fd 4 の dma-buf でゲートを絞る |
| gate 参照オフセット | `+4`（uid）と `+52`（cap_effective 下位 32 ビットへ書く） | cred 候補の確定に使用 |

## 実測した k178 の結果（BR2）

2026-11-03〜07 の記録で、BR2 の当たりは 9 件、外れが 1 件だった（17.2 節）。

| プログラム | phys | ストア数 | 結果 |
| --- | --- | --- | --- |
| k172 | `0x4efb3000` | 938 | root、6 秒後にパニック |
| k174 | `0x4eac0000` | 45 | root、`/system/bin` 破損 |
| k175 | — | 664 | 外れ |
| k178 | `0x4ef84000` | 139 | root、`/system/bin` 破損 |
| k178 | `0x4f68e000` | 419 | root |
| k178 | `0x4f3c2000` | 363 | root |
| k178 | `0x4f3aa000` | 1325 | root |
| k178 | `0x51cc2000` | 1247 | root |
| k178 | `0x5ddf4000` | 1770 | root |
| k178 | `0x4e47e000` | 6 | root（最良） |

最小は 6 ストア。当たり位置は起動ごとに変わる。
永続化は `calibinit.sh` を差し替え、再起動 2 回で `myroot` 常駐・`enforce=0`・
`uid=0` を実測した。BS の当たり実測はこの表に含まれない。

## モジュールが要求するシンボル

`src/prebuilt/myroot.ko` が実行時に必要とするシンボルは 7 件。

```
commit_creds  prepare_kernel_cred  selinux_enforcing
kallsyms_lookup_name  printk  proc_create_data  remove_proc_entry
```

このうち ELF の `UND` シンボルとしてカーネルモジュールローダが解決するのは
`kallsyms_lookup_name`・`printk`・`proc_create_data`・`remove_proc_entry` の 4 件。
残る `commit_creds`・`prepare_kernel_cred`・`selinux_enforcing` の 3 件は、
`myroot_init()` が `kallsyms_lookup_name()` で動的に解決する。

`become_root()` は `k_commit_creds` か `k_prepare_kernel_cred` が `NULL` なら
`-ENOENT` を返し、`myroot_init()` は失敗する。一方 `k_selinux_enforcing` は
`NULL` でも `if (k_selinux_enforcing)` を通って `myroot_init()` は 0 を返す。
したがって `init_module rc=0` は ELF 4 件と動的 2 件の解決を裏づけるが、
`selinux_enforcing` の解決成否までは判定できない。

## vermagic

```
vermagic=3.10.33 SMP preempt mod_unload aarch64
```

ビルド日時を含まない。BR2 のカーネルは 2019-11-25 ビルドだが、版・SMP・preempt・
アンロード可否・アーキが同じなので一致した。`__versions` セクションを使っていないので
CRC 照合も不要。

## 端末側で固定されているパスと値

| 対象 | 値 | 備考 |
| --- | --- | --- |
| system ブロックデバイス | `/dev/block/platform/soc.1/by-name/system` | `hook5.c`・`install_hook.c`・`rw3.c` が固定で開く |
| module 配置 | `/system/lib/modules/myroot.ko` | `hook5.c` が `/data/local/tmp/myroot.ko` からコピーする |
| loader 配置 | `/system/lib/modules/rootload` | `hook5.c` が `/data/local/tmp/modload` からコピーする |
| 起動フック | `/system/bin/calibinit.sh` | BR2 の `/init.pxa1928.rc` の `service calibinit` が起動する |
| k178 のモジュール読み込み元 | `/data/local/tmp/myroot.ko` | 成功時に `finish()` が開く |

## 未検証のまま残るもの

- `avc_node` の位置 —— 起動ごとに動く。再起動のたびに窓走査が必要
- 日本語版 BR2（型番・ビルド番号が違う個体）—— 未接続
- BS での `calibinit.sh` 経路 —— BS に `service calibinit` の定義が無いため未使用
- アプリ削除後の再 root —— 対象のアプリ実装は削除済み

## 結論

**BR2 で k178 により root を取り、`calibinit.sh` で再起動 2 回の永続化を実測した。**
BS はカーネル版・USB ID・`System RAM` 範囲が同じだが、`k178` の当たりアドレスは
このリポジトリに記録が無い。永続化のフック先は機種で異なる。
