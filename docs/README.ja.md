# ふたりのタイムカプセル

[简体中文](../README.md) · [繁體中文](README.zh-TW.md) · [English](README.en.md) · [Español](README.es.md) · [Français](README.fr.md)

パートナーと使うセルフホスト型の日記です。Markdown で手紙を書き、写真を添え、相手が開封できる条件を決められます。相手は開いた手紙にハートやメッセージを送れます。

## 起動する

1. Python 3.11 以降をインストールし、リポジトリを取得します。
2. Windows は `start.cmd` を実行します。macOS / Linux は `sh start.sh` を実行します。
3. 設定言語、IPv4 / IPv6 / 両方、アクセス範囲、ポートを選択します。初期ポートは 520、新規インストールの初期設定はローカル接続です。
4. 共通パスワードと書き手のパスワードを別々に設定し、端末に表示されたアドレスを開きます。初期 IPv4 アドレスは <http://127.0.0.1:520> です。

開封条件は、即時公開、キーのみ、指定時刻、自動開封またはキー、指定時刻になってからキーで開封、の 5 種類です。「指定時刻になってからキーで開封」では、時刻と正しいキーの両方が必要です。

## 管理する

依存関係をインストールした環境で実行してください。Windows では `python -m capsule` の代わりに `.\start.cmd` を、macOS / Linux では `sh start.sh` を使えます。

```sh
python -m capsule manage setup
python -m capsule manage doctor
python -m capsule manage password reset admin
python -m capsule manage backup diary.capsule-backup
python -m capsule --data recovered manage restore diary.capsule-backup
python -m capsule manage upgrade
```

画面と設定ウィザードは 15 言語に対応しています。読む画面と書き手の部屋では個別にテーマを設定できます。更新前にデータフォルダー全体をバックアップしてください。インターネットに公開する場合は HTTPS リバースプロキシを使用し、内容のキーを含むバックアップを安全に保管してください。

[詳しい配置手順（中国語）](DEPLOYMENT.md) · [翻訳ガイド（中国語）](TRANSLATIONS.md)

