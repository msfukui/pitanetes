# ゆとシートⅡの移行と復元

Python 3.9 以上と age（age-keygen を含む）を使う。テストはこのディレクトリで
`python3 -m unittest -v` を実行する。実データ・秘密鍵・設定は Git 管理外で扱う。
移行用の鍵は復元担当者の管理下で用意し、復号用の秘密鍵はバックアップと別に保管する。
移行元には公開鍵だけを渡す。

## 取得

書き込みを停止し、処理中のリクエストが完了してから取得する。移行元では
SOURCE に ytsheet2 の絶対パス、RECIPIENT に確認済みの age 公開鍵を設定する。
出力先は毎回新しいファイル名とする。

```sh
python3 transfer.py backup "$SOURCE" /secure/rehearsal.age --layout legacy --recipient "$RECIPIENT"
```

共通の _core/data と dx3rd、gs、sw2.0、sw2.5、myth の data をまとめて取得する。
既存のログイン状態、一時トークン、ロック、.tmp、Zone.Identifier は移行しない。
各システムの設定と認証情報は別途用意する。空の系統でも data が必要。
6つのルートディレクトリを復元し、配下の空ディレクトリは保存しない。
ファイル合計64 MiBまでの小規模な移行用で、平文はメモリ上で処理する。
取得時のファイル件数とバイト数を記録し、暗号化ファイルをノード外へ転送する。

## 隔離した領域への復元

復元先は既存 PV と異なる未作成のパスを指定する。親ディレクトリを復元担当者だけが書ける状態にし、同時に他の処理を走らせない。

```sh
python3 transfer.py restore /secure/rehearsal.age /secure/new-volume --identity "$IDENTITY"
```

表示された件数・バイト数を取得時の記録と照合する。復元先の直下は
_core、dx3rd、gs、sw2.0、sw2.5、myth。各ディレクトリが Pod 内の各 data に対応する。
所有者を新規復元領域内だけ UID/GID 33 に合わせる。別の PV/PVC に紐付け、
5系統の設定を用意し、アクセス制限された環境で起動する。
匿名の検証 Pod に個人データを置かない。既存のアカウント、画像、本人による
再編集と他ユーザーのアクセス制限を確認する。リハーサルの所要時間を記録する。

## 本番切り替え・再バックアップ

最終同期前に旧環境の更新を停止し、別名で再取得・新規領域への復元と確認を繰り返す。
書き込み先は常に一つにする。新環境で書き込みが始まる前なら旧環境へ戻す。
開始後は両方の更新を止め、新環境の差分を保全・照合してから切り戻す。

移行後のバックアップでは、書き込み停止と Pod の終了を確認し、PV のルートを指定する。

```sh
python3 transfer.py backup "$PV_ROOT" /secure/after.age --layout pv --recipient "$RECIPIENT"
```

再起動後に動作を確認する。日次の自動実行、保管期間、外部保管先、失敗通知は別途設定する。

## Windows 担当者向けの取得手順

1. 作業前に運用担当者と書き込みを止める時間を決める。PowerShell で
   `py -3 --version` または `python --version` と `age --version` を確認する。
   Mac 側で作成した age 公開鍵を別経路でも照合する。秘密鍵は受け取らない。
2. 旧環境の更新を止め、実行中の保存処理が終わったら、次の例のパスを変更して
   このフォルダで実行する。出力先には Web 公開ディレクトリと Git 管理外の
   既存フォルダを指定する。システムごとの data は空でも必要。
3. 成功時の領域別集計と SHA256 を記録し、暗号化ファイルだけを合意した非公開経路で渡す。
   リハーサルでは取得直後に旧環境の更新を再開する。失敗時も状況を確認して再開し、
   未完成ファイルを渡さない。本番切り替え時は最終確認まで更新を停止したままにする。

```powershell
$recipient = Read-Host 'Mac age public key'
.\backup-windows.ps1 -Root 'C:\web\ytsheet2' -Recipient $recipient -Archive 'D:\Transfer\rehearsal-01.age'
```

リンク、ジャンクション、再解析ポイントがある場合は取得を中断する。
認証情報やシステム設定はこのアーカイブには追加しない。

[Windows 担当者向け手順](WINDOWS.md) と [Mac からの認証・移行リハーサル](REHEARSAL.md) を参照。
