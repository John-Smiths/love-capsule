# 戀愛時光膠囊

[简体中文](../README.md) · [English](README.en.md) · [日本語](README.ja.md) · [Español](README.es.md) · [Français](README.fr.md)

給伴侶一起使用的自架私密日記。可以用 Markdown 寫信、附上照片，並設定對方何時可以開信。伴侶開信後可以送愛心或留言。

## 快速開始

1. 安裝 Python 3.11 或更新版本，並複製或下載這個儲存庫。
2. Windows 雙擊 `start.cmd`。macOS 或 Linux 執行 `sh start.sh`。
3. 選擇安裝語言、IPv4 或 IPv6 或雙協定、存取範圍及連接埠。預設連接埠是 520，新安裝預設僅允許本機存取。
4. 分別設定共用密碼與創作者密碼，再開啟終端機顯示的網址。預設 IPv4 網址為 <http://127.0.0.1:520>。

可選立即公開、僅用金鑰、到時自動開啟、金鑰或時間擇一滿足，或到時且驗證金鑰。最後一種必須等到指定時間，才可輸入金鑰開信。

## 管理指令

安裝依賴套件後可使用以下指令。Windows 可將 `python -m capsule` 替換為 `.\start.cmd`，macOS 或 Linux 可替換為 `sh start.sh`。

```sh
python -m capsule manage setup
python -m capsule manage doctor
python -m capsule manage password reset admin
python -m capsule manage backup diary.capsule-backup
python -m capsule --data recovered manage restore diary.capsule-backup
python -m capsule manage upgrade
```

網頁和安裝精靈支援十五種語言。閱讀端與創作者工作區可分別設定佈景主題。升級前請備份整個資料目錄。公開部署時請使用 HTTPS 反向代理，並妥善保管包含金鑰的備份。

[部署指南（简体中文）](DEPLOYMENT.md) · [翻譯指南（简体中文）](TRANSLATIONS.md)

