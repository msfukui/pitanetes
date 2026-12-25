# Mac からの移行リハーサル

以下は tools/ytsheet ディレクトリを起点に実行する。公開中のサービスと匿名検証用 Deployment は変更しない。
Google の同じウェブクライアントに移行用シークレットを追加する。旧環境で有効な値は維持し、失効済みで不要な値だけを整理する。
登録済みの新旧リダイレクト URI は切り戻し期間の終了まで保持する。

## 1. Windows へ渡すもの

Git 管理外に所有者専用の作業ディレクトリを用意する。初回のみ age 1.4 以上で鍵を作成する。
既に鍵を作成済みの Mac では再生成しない。

```sh
umask 077
work="$HOME/Library/Application Support/pitanetes/ytsheet-rehearsal"
mkdir -p "$work"
export PATH="$work:$PATH"
age-keygen -o "$work/identity.txt"
age-keygen -y -o "$work/recipient.txt" "$work/identity.txt"
```

配布するのは WINDOWS.md、backup-windows.ps1、transfer.py、recipient.txt だけ。
復号鍵 identity.txt は Mac から出さない。Windows 側の手順は [WINDOWS.md](WINDOWS.md) にまとめた。

## 2. Secret の登録

pitanetes-web の Secret と Pod 作成権限、etcd の保存時暗号化、監査ログに Secret 本文を記録しない設定を管理者と確認する。
テスト対象は SSH 接続先の framy だけ。Mac の既定 kubeconfig は使わない。SSH のホスト鍵は事前に照合する。
初回は下記を実行し、同じクライアントの ID と移行先専用の新しいシークレットを端末の非表示プロンプトで入力する。

```sh
python3 rehearsal.py register
```

既存の Secret を更新する場合だけ、一時 Pod の削除後に `python3 rehearsal.py rotate` を使う。
登録済み ID が異なる場合や途中で Secret が更新された場合は失敗する。旧クライアントの値を上書きしない。
アプリの読取先は /etc/ytsheet/google-client-id と /etc/ytsheet/google-client-secret。
設定は5系統の検証用 config.cgi と同じ場所に読み取り専用で投影する。Google OAuth は全系統で共通。
本番用システム設定の差分確認は別途必要。

### 誤登録したクライアント ID の訂正

一時 Pod の終了後に `python3 rehearsal.py correct-client` を実行する。
正しいウェブクライアント ID を入力し、その ID に対して発行した移行先用シークレットを入力する。
保存済みのシークレットが正しい ID 用だと確認できている場合だけ、2番目の入力を空にして Enter で維持できる。
Client ID MATCH は保存後の ID の読み戻し結果。実認証は login_check.py で確認する。

### 登録した ID の照合

Google Auth Platform で現在有効なウェブクライアント ID を確認し、
`python3 rehearsal.py compare-client` の非表示プロンプトにその ID だけを入力する。
MATCH は入力値との一致を示す。Google 側で有効かどうかとシークレットの正否は別途確認する。
MISMATCH の場合は担当者と対象プロジェクトとクライアントを照合する。
rotate はクライアント ID を変更しない。Google の deleted_client エラー時は
[削除済みクライアントの復元手順](https://support.google.com/cloud/answer/15549257?hl=en)を確認する。

### コピー取得前のログイン確認

Mac の専用ディレクトリには、確認済みのイメージ参照を digest 付きで image ファイルに保存し、
tools サブディレクトリに login_check.py、rehearsal.py、transfer.py を置く。実データの移行前に
単独で実施できる。次のコマンドは空の一時 Pod で5系統の HTTPS と認証開始時の転送先を確認する。
ブラウザは開かず、Google への転送も追跡しない。Google 側のクライアントの有効性やシークレットの正否は未確認となる。

```sh
python3 "$HOME/Library/Application Support/pitanetes/ytsheet-rehearsal/tools/login_check.py"
```

実ログインは端末とアカウントの利用が許可されている場合に限り、上記コマンドの末尾に --interactive を追加する。
専用の Chrome が開いたら DX3rd で Google ログインを実行し、一覧に戻ったらログアウト前に端末で Enter を押す。
Google login OK の表示後に同じ画面からログアウトし、再度 Enter を押す。
Logout OK と Rehearsal stopped を確認する。操作中に Ctrl+C で中断した場合も終了処理が走る。
強制終了等で一時 Pod が残った場合は rehearsal.py stop で削除する。
この確認では一時ユーザーを作成する。移行元アカウントとの一致はコピー復元後に別途検証する。

### Android の Wi-Fi から空データでログインする場合

信頼できる同一 LAN で、プロキシなしの Android 端末が Wi-Fi のプロキシ自動設定に対応し、
一時的な変更が許可されている場合のみ使用する。追加で tools に phone_proxy.py を置く。
framy には python3 と timeout が必要。Mac で次を実行し、Android の Wi-Fi の IPv4 アドレスを入力する。

```sh
python3 "$HOME/Library/Application Support/pitanetes/ytsheet-rehearsal/tools/login_check.py" --android
```

1. Android の接続中の Wi-Fi を編集し、プロキシ自動設定に表示された PAC URL を入力して保存する。
2. Android のシークレットタブで表示された DX3rd の HTTPS URL を開く。Mac に接続確認が出て、
   空の一覧が表示された場合だけログインする。エラーや証明書警告が出たら中止する。
3. ログイン後とログアウト後にそれぞれ Mac で Enter を押す。途中でやめる場合は Ctrl+C を押す。
4. 成否にかかわらずシークレットタブを閉じ、Wi-Fi のプロキシを「なし」に戻して保存する。

framy は最長15分間、指定した送信元 IPv4 アドレスからの PAC 取得と msfukui.page:443 宛ての
CONNECT だけを受け付ける。PAC は平文 HTTP で取得する。IP 制限は端末の本人確認を保証しない。
設定中は同じホストの他のパスも一時 Pod に向かうため、他の閲覧は避ける。
Google への通信は直接行い、証明書の追加や公開 DNS の変更は行わない。

## 3. 暗号化コピーを一時 Pod に復元

Windows から別経路で受け取った SHA256 と、確認済みのイメージ参照を指定する。
イメージは検証済み Deployment と同じ digest に限る。Mac 上で復号し SSH の標準入力から転送する。
平文を保存先ファイルに書き出さない。転送先で全ファイルの内容を照合した後にだけ CGI を起動する。

### Android で既存アカウントを確認する場合

上記の Wi-Fi 利用条件を満たす場合、以下の1コマンドで復元から撤去まで行える。
手動の start・tunnel や空データ用のコマンドとは併用しない。Mac の専用ディレクトリには
復号鍵 identity.txt、age、確認済みの image と tools を用意する。

```sh
python3 "$HOME/Library/Application Support/pitanetes/ytsheet-rehearsal/tools/login_check.py" --android --archive "$HOME/rehearsal-01.age"
```

1. Android の Wi-Fi IPv4 アドレスと、Windows 側から別経路で受け取った SHA256 を入力する。
2. 6領域の集計を取得時と照合し、異なれば Ctrl+C で中断する。Android のプロキシ自動設定を行い、
   シークレットタブで DX3rd を開く。接続確認が出てから移行元の既存シート所有者がログインする。
3. Enter を押し、既存 ID のセッションとユーザー台帳の一致を確認する。本人のシートと画像を確認し、
   コピーで再編集を試す。権限確認後にログアウトし、再度 Enter を押す。ユーザー台帳の変化や
   セッションの残存はエラーとして扱う。5系統の転送確認と各系統の実ログインは区別して記録する。
4. シークレットタブを閉じ Wi-Fi プロキシを戻す。Rehearsal stopped を確認する。
   強制終了時に Pod が残っていた場合は rehearsal.py stop で削除する。

### 手動で復元する場合

```sh
work="$HOME/Library/Application Support/pitanetes/ytsheet-rehearsal"
export PATH="$work:$PATH"
python3 rehearsal.py start --image "$IMAGE" --identity "$work/identity.txt" \
  --archive "$work/rehearsal-01.age" --sha256 "$SHA256"
python3 rehearsal.py tunnel
```

手動の tunnel は Mac 側の 127.0.0.1:18443 を使用する。framy 側は kubectl が空きポートを選ぶ。
login_check.py は Mac 側も空きポートを使う。中断時は Ctrl+C で転送を終了する。

初回起動に失敗したら Secret の存在とキー名、イメージ取得、ノード容量を確認する。
一時 Pod は Service と Ingress を持たず、Apache と TLS 用 Traefik は Pod のループバックでだけ待ち受ける。
既存の TLS 証明書は Traefik コンテナのみがマウントする。6つのデータ領域はメモリ上に置く。
Pod の実行時間は最長1時間。失敗後や時間切れの場合も最後に stop で削除する。

## 4. 検証と終了

トンネルの端末を開いたまま、別の Mac 端末で TLS 証明書と経路を確認する。証明書エラーは無視しない。

```sh
curl --noproxy '*' --connect-to msfukui.page:443:127.0.0.1:18443 -fsS https://msfukui.page/ytsheet2/ -o /dev/null
profile=$(mktemp -d)
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --user-data-dir="$profile" --no-first-run --disable-quic \
  --host-resolver-rules="MAP msfukui.page:443 127.0.0.1:18443" \
  https://msfukui.page/ytsheet2/
```

許可された端末とアカウントを使用し、専用ブラウザで接続先が 127.0.0.1:18443 と確認できる場合だけログインする。
既存シート所有者が操作し、ブラウザの同期やパスワード保存を有効にしない。
5系統での Google ログイン後、ログアウトする前に別の端末で `python3 rehearsal.py verify` を実行する。
既存アカウントのセッションがあり、ユーザー台帳が移行時から変化していないことを確認する。
本人のシートと画像を開き、コピーだけを再編集する。ログアウト後は権限がなくなること、
他ユーザーの非公開シートにアクセスできないこと、旧環境でもログインできることを確認する。
差異があれば自動でユーザーを統合せず中断する。所要時間と結果のみを記録する。

ブラウザを閉じ、専用の一時プロファイルを削除してからトンネルを Ctrl+C で止める。

```sh
python3 rehearsal.py stop
```

stop はリハーサル専用 Pod を削除する。Google 用 Secret と旧環境は維持する。
本番切り替えは別作業とし、最終コピー取得後は旧環境への書き込みを止めたまま確認する。
切り替え後の更新がある場合は両系の差分を保全してから戻す。切り戻し期間終了後にだけ
Windows 側のシークレットと旧 URI を無効化・整理し、移行先でのログインを再確認する。
