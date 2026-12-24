# Windows 担当者向け　リハーサル用コピーの作成

## 日程調整前

- 運用担当者と作業日時、更新停止の案内、暗号化ファイルを渡す非公開経路を決めてください。
- 受け取った ZIP の SHA256 を別経路で照合してから展開してください。Google の認証情報は不要です。
- PowerShell で `py -3 --version` または `python --version` が 3.9 以上、`age --version` が 1.4.0 以上であることを確認してください。公開鍵は age 1.4 の形式です。
- 展開先で次を実行し、公開鍵ファイルの SHA256 を運用担当者と照合してください。

```powershell
Get-FileHash .\recipient.txt -Algorithm SHA256
```

## 当日

1. 現行環境での書き込みを止め、保存中のリクエストが終わるまで待ってください。
2. 以下の例で、入力元を実際の ytsheet2 フォルダに、保存先を Web 公開範囲と Git 管理外の既存フォルダに変更してください。共通の _core と5系統の data は空でも必要です。
3. 展開先の PowerShell で実行してください。既存ファイルには上書きできません。

```powershell
$recipient = (Get-Content -LiteralPath .\recipient.txt -Raw).Trim()
.\backup-windows.ps1 -Root 'C:\web\ytsheet2' -Recipient $recipient -Archive 'D:\Transfer\rehearsal-01.age'
```

4. 6領域の件数・容量と末尾の SHA256 を記録してください。リハーサルでは取得が終わったら旧環境で更新を再開し、動作確認してください。
5. 担当者に渡すのは暗号化された .age ファイルと集計結果だけです。SHA256 は別経路で照合してください。シート、設定ファイル、シークレットを Issue やチャットに貼らないでください。

失敗時は旧環境の状態を確認して利用を再開し、未完成のファイルは渡さずに連絡してください。
