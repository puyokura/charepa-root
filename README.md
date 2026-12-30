# charepa-root

チャレンジタッチ / チャレンジパッド2 **TAB-A03-BR2**（Android 5.1、kernel 3.10.33、
Marvell PXA1928、SELinux Enforcing、`user` ビルド）を、UART なしのソフトウェアだけで
永続 root にした記録と、そのときに使ったコード。

```
uid 2000 (shell, CapEff=0)  ->  uid 0, CapEff=0000001fffffffff, enforce=0
                               再起動を跨いで自動復帰（2 回連続で実測）
```

期間は 2026-11-03 10:23 〜 2026-11-07 02:41 (JST)、122 ターン、4,507 ツール呼び出し。
物理アクセスは USB のみで、シリアルコンソール / JTAG / テストポイントは使えない。

初期記録（全過程記録）の対象は **TAB-A03-BR2**（`02.04.000`、カーネル 2019-11-25 ビルド）である。
TAB-A03-BS（`01.14.000`、カーネル 2019-05-31 ビルド）は後続の検証で使用した。

## 中身

```
docs/charepa-root-full-story.md     全過程記録（20 章、3,562 行）
docs/charepa-root-source-code.md    src/ のソース全文（SHA-256 付き）
docs/br2-compatibility.md           BR2 の実測値と BS の対応値、未検証で残る項目
docs/README.md                      章立てと読み方
src/tools/                          C ソース 16 本 + hunt2.sh（計 17 ファイル、ビルド成果物 16 本）
src/module/                         root 化モジュールのソースと Makefile
src/prebuilt/myroot.ko              実際に動かしたモジュール（156,576 バイト）
Makefile                            make tools / make module KDIR=...
```

## 端末

測定した 2 台の実機と、それぞれから取得した値である。右端の列は、その値を読んだ
機種を示す。「BS・BR2」は両方で確認済み、「BR2」は BR2 のみで確認し BS 側は
このリポジトリに記録が無い項目である。

| 項目 | 値 | 読んだ機種 |
| --- | --- | --- |
| 型番 (`ro.product.model`) | `TAB-A03-BS` / `TAB-A03-BR2` | BS・BR2 |
| ブランド (`ro.product.brand`) | `benesse` | BS・BR2 |
| USB ID | `0bb4:4e16`（HTC 割当、SoC は Marvell） | BS・BR2 |
| OS | Android 5.1（API 22） | BS・BR2 |
| カーネル | `3.10.33 #2 SMP PREEMPT`、`builduser@BuildPC`、gcc 4.9.x-google | BS・BR2 |
| カーネルのビルド日時 | BS 2019-05-31 / BR2 2019-11-25 22:24:06 JST | BS・BR2 |
| 物理 RAM (`/proc/iomem`) | `0x01000000`–`0x7fffffff` | BS・BR2 |
| 初期権限 | uid 2000 (`shell`)、`CapEff=0` | BS・BR2 |
| 起動直後の SELinux | `Enforcing` | BS・BR2 |
| ビルド種別 | `user` / `release-keys` | BS・BR2 |
| ビルド番号 (`ro.build.display.id`) | BS `01.14.000` / BR2 `02.04.000 release-keys` | BS・BR2 |
| ビルド日時 (`ro.build.date`) | BS 2019-05-31 11:27:22 JST / BR2 2019-11-25 21:32:55 JST | BS・BR2 |
| fingerprint | `benesse/TAB-A03-BR2/TAB-A03-BR2:5.1/02.04.000/02.04.000.20191125.213021:user/release-keys` | BR2 |
| セキュリティパッチ | `2018-03-05` | BR2 |
| `ro.secure` / `ro.debuggable` / `ro.adb.secure` | `1` / `0` / `1` | BS・BR2 |
| SoC (`ro.hardware` / `ro.board.platform`) | `pxa1928` / `mrvl`、PXA1928、Cortex-A53、part `0xd03` | BR2 |
| `MemTotal` | BS 1,973,648 kB / BR2 1,973,852 kB | BS・BR2 |
| カーネルイメージ | code `0x01080000`–`0x01ab7c63`、data `0x01b4a000`–`0x01ce212f`、crash kernel `0x08140000` | BR2 |
| フラッシュ | `mmcblk0` 15,267,840 ブロック（約 14.5 GiB）、18 パーティション（`system` p16 / `boot` p15 / `recovery` p7） | BR2 |
| オンライン CPU | `0`（cpu0 のみ） | BS・BR2 |
| 存在する CPU | `0-3`（4 コア） | BS・BR2 |
| マウント（初期状態） | `/system` は `ro`、`/data` `/cache` は `rw`、いずれも ext4 | BS・BR2 |

`k178` が依存する固定値と `struct cred` の配置は、上の「BS・BR2」の一致と、
両機種が同じカーネル版であることに由来する（`docs/br2-compatibility.md`）。
BS での当たりアドレスは未記録である。

シリアルは本文では `ADB-SERIAL` と伏せる。スクリプトは `ADB_SERIAL` 環境変数で
受け取る。

永続化のフック先は機種で異なる。BR2 の `/init.pxa1928.rc` には
`service calibinit /system/bin/calibinit.sh`（`class main`、`oneshot`）があり、
初期記録はこの `calibinit.sh` を差し替えて 2 回連続の再起動復帰を実測した。
BS の `/init.rc` と `/init.pxa1928.rc` に `calibinit` の定義は無い。

## 到達に必要だった 4 つの条件

| 条件 | 機序 | 根拠 |
| --- | --- | --- |
| カーネル書き込み | `ION_IOC_PHYS` が `arg` を検証せずカーネルポインタとして参照し、`data->addr = meta->iova` で書く | `src/tools/k178.c`、本文 8.8.5 節 |
| ケーパビリティ付与 | ストア値 `0x80000000 \| (k<<12)` の `k=16` で `CAP_SYS_MODULE` | `k126`、`k145` |
| SELinux capability 全拒否 | `avc_entry+8` が `tclass=4` なのでゲートで厳密に判定でき、ストアが `avd.allowed` に落ちる | `k178` |
| 永続化 | `file_contexts` にエントリの無い `calibinit.sh` が init ドメインのまま root で走る | `hook5.c` |

書き込める値は `0x80000000` 以上に限られ、ゼロも 1 も書けない。
それが有利に働いたのは `avd.allowed` と `cred->cap_effective` の 2 か所だけだった。
理由は本文の第 14 章にある。

## ビルド

クロスコンパイラだけが必要。ホストは Linux x86_64。

```bash
make tools            # ./build/ に 16 本を aarch64 静的バイナリで出力
file build/k178       # ELF 64-bit LSB executable, ARM aarch64, statically linked
```

モジュールはベンダー GPL ツリー（3.10.33、`.config` / `Module.symvers` を含む）が要る。

```bash
make -C "$KDIR" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make -C "$KDIR" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- modules_prepare
make module KDIR="$KDIR"
strings -a src/module/myroot.ko | grep vermagic
# vermagic=3.10.33 SMP preempt mod_unload aarch64
```

`src/prebuilt/myroot.ko` は本セッションのビルドそのもの。
SHA-256 `507ebb47b1517389f676524fffa0cb1cb1c22d976176b590153c8966e37307aa`。

## 使い方

```bash
export ADB_SERIAL="$(adb devices | awk 'NR>1 && $2=="device" {print $1; exit}')"

# 1. root を取る（myroot.ko を先に置く。k178 が成功時に読み込む）
adb -s "$ADB_SERIAL" push src/prebuilt/myroot.ko /data/local/tmp/myroot.ko
adb -s "$ADB_SERIAL" push build/k178 /data/local/tmp/k178
adb -s "$ADB_SERIAL" shell "chmod 755 /data/local/tmp/k178"
adb -s "$ADB_SERIAL" shell "/data/local/tmp/k178 4e000000 50000000"
adb -s "$ADB_SERIAL" shell "echo 1 > /proc/myroot; id"

# 2. 永続化（myroot.ko は手順 1 で配置済み。hook5 が /system/lib/modules へコピーし、起動フックを書く）
adb -s "$ADB_SERIAL" push build/modload          /data/local/tmp/modload
adb -s "$ADB_SERIAL" push build/hook5            /data/local/tmp/hook5
adb -s "$ADB_SERIAL" shell "chmod 755 /data/local/tmp/hook5"
adb -s "$ADB_SERIAL" shell "/data/local/tmp/hook5"

# 3. 再起動して、モジュール常駐と /proc/myroot 経由の root を確認
adb -s "$ADB_SERIAL" reboot && sleep 60
adb -s "$ADB_SERIAL" shell "cat /proc/modules | grep myroot; cat /sys/fs/selinux/enforce"
adb -s "$ADB_SERIAL" shell "echo 1 > /proc/myroot; id"
```

`k178` の当たりは `0x4e47e000`〜`0x5ddf4000` に分布する（実測 9 件、最小 6 ストア）。
9 件のうち 4 件が `0x4e000000`〜`0x4effffff`、5 件が `0x4f000000` 以上である。
`src/tools/hunt2.sh` は窓を順に回すハンターで、`ADB_SERIAL` と `ADB_SUDO=1` で
sudo の有無を切り替える。

## 注意

- **`k138` を実行しないこと。** ゲートが「テスト兼書き込み」であることを
  意図的に壊しながら証明する計器で、端末がパニックする前提。読むだけにする。
- **`broot3` は QEMU 専用。** 実機では `readv` の再確保が安定せず、
  `BINDER_THREAD_EXIT` の番号を直した版でも 5/6 止まり。実機の経路は ION（`k178`）。
- **`k178` は生きたカーネル構造体を壊しうる。** 偽陽性のストア数がそのまま危険度になる。
  938 ストアで 6 秒後にパニック、45 ストアで `/system/bin/toolbox` が後から壊れ、
  6 ストアで無傷だった。
- `recov.c` は `misc` パーティションの読み書きが可能なことだけを確認した。
  `boot-recovery` を書いて再起動してもブートローダは読まず、Android が起動する。
  `misc` 経由の recovery 遷移は使えない。

## 環境

対象は実機 2 台で、シリアルは本文でも伏せてある。
ホストは SSH 越しの Linux（adb は `sudo -n adb`）、クロスコンパイルは
`aarch64-linux-gnu-gcc 14.2.0 -static -O2 -Wall -Wextra -Werror`。QEMU には同じベンダーカーネルを
起動して検証した（本文 4.9 節）。
